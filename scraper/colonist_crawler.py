#!/usr/bin/env python3
# NOTE: standalone Python alternative to crawler.js (network mode only). The published dataset was
# collected with crawler.js running in a logged-in browser session.
"""
colonist_crawler.py — Breadth-first crawl of colonist.io game histories to study
turn-order (seat) advantage in standard 4-player Catan.

Design (per methods spec):
  * Seeds: purposive list of mid- and high-rated usernames (seeds.txt, one per line).
  * For each queued player: fetch their N most recent games; add EVERY co-participant
    to the queue (breadth-first). Players already processed are skipped.
  * Games deduplicated on game ID. Unit of observation = game.
  * Each game records seat order, player, rating-at-game, final VP, bot/quit flags,
    end reason, and crawl metadata (depth from seed, source player).
  * Winner = player with VP >= target (not == target: a player can jump 9 -> 11).
    Games with no such player are flagged completed=False rather than dropped.
  * Raw JSON is saved verbatim so the dataset can be re-parsed without re-scraping.
  * Crawl state is checkpointed, so a stopped run can be resumed with --resume.

!!! colonist.io has no public, documented API. Endpoint and fields below were read from
!!! the site's own profile page (Nov 2026) and may change. Pass session cookies with
!!! --cookies if requests fail when logged out. Keep the request rate low.

Usage:
  python colonist_crawler.py --seeds seeds.txt --out data/ --max-games 80000
  python colonist_crawler.py --seeds seeds.txt --out data/ --resume
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import random
import time
from collections import deque
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

import requests

log = logging.getLogger("crawler")

# ----------------------------------------------------------------------------- config
BASE_URL = "https://colonist.io"
# Verified Nov 2026: returns {"profileUserId", "gameDatas": [...]} with ~100 games (not sorted).
HISTORY_URL = BASE_URL + "/api/profile/{username}/history"
GAMES_PER_PLAYER = 10
MIN_DELAY_S, MAX_DELAY_S = 1.5, 3.0  # polite jittered delay between requests
MAX_RETRIES = 5
CHECKPOINT_EVERY = 25                 # players processed between checkpoints

# What counts as a "standard" game for the analysis sample. Non-standard games are
# still saved raw (so you can change your mind) but not written to the clean CSVs.
# gameType 6 + eloType 4 = ranked 4-player base game; mapSetting 0 = base map.
STANDARD = dict(n_players=4, vp_target=10, map_name="0", ranked=True)


# ----------------------------------------------------------------------------- model
@dataclass
class PlayerResult:
    seat: int                 # 1 = first to place/play, 4 = last
    username: str
    rating: Optional[float]   # rating at time of game, if the API provides it
    vp: int
    is_bot: bool = False
    quit: bool = False        # left / disconnected / replaced by bot


@dataclass
class Game:
    game_id: str
    timestamp: Optional[str]
    n_players: int
    map_name: Optional[str]
    dice_mode: Optional[str]  # e.g. "random" vs "balanced"
    vp_target: int
    ranked: Optional[bool]
    end_reason: Optional[str]
    n_turns: Optional[int]
    players: list[PlayerResult] = field(default_factory=list)
    # crawl metadata
    crawl_depth: int = 0
    source_player: str = ""

    @property
    def winner_seat(self) -> Optional[int]:
        winners = [p.seat for p in self.players if p.vp >= self.vp_target]
        return winners[0] if len(winners) == 1 else None

    @property
    def completed(self) -> bool:
        return self.winner_seat is not None

    @property
    def any_quit(self) -> bool:
        return any(p.quit or p.is_bot for p in self.players)

    def is_standard(self) -> bool:
        return (
            self.n_players == STANDARD["n_players"]
            and self.vp_target == STANDARD["vp_target"]
            and (self.map_name or "").lower() == STANDARD["map_name"]
            and self.ranked is STANDARD["ranked"]
            and sorted(p.seat for p in self.players) == list(range(1, self.n_players + 1))
        )


# ----------------------------------------------------------------------------- http
class Client:
    def __init__(self, cookies: Optional[dict] = None):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "catan-turn-order-research (personal, low-rate)"
        if cookies:
            self.s.cookies.update(cookies)

    def get_json(self, url: str):
        for attempt in range(MAX_RETRIES):
            time.sleep(random.uniform(MIN_DELAY_S, MAX_DELAY_S))
            try:
                r = self.s.get(url, timeout=30)
            except requests.RequestException as e:
                log.warning("network error %s (%s), retrying", url, e)
                time.sleep(2 ** attempt * 5)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                wait = int(r.headers.get("Retry-After", 2 ** attempt * 10))
                log.warning("HTTP %s on %s, sleeping %ss", r.status_code, url, wait)
                time.sleep(wait)
                continue
            log.error("HTTP %s on %s, skipping", r.status_code, url)
            return None
        log.error("gave up on %s", url)
        return None

    # ADAPTER ------------------------------------------------------------------
    def fetch_history(self, username: str) -> list[dict]:
        """Return the player's GAMES_PER_PLAYER most recent *standard* games, newest first.
        (playOrder is only recorded for games since ~2025, so older games can't be used.)"""
        data = self.get_json(HISTORY_URL.format(username=username))
        if not data:
            return []
        games = [g for g in data.get("gameDatas", []) if is_standard_raw(g)]
        games.sort(key=lambda g: int(g["startTime"]), reverse=True)
        return games[:GAMES_PER_PLAYER]


def is_standard_raw(g: dict) -> bool:
    st = g.get("setting", {})
    ps = g.get("players", [])
    return (st.get("gameType") == 6 and st.get("eloType") == 4 and st.get("mapSetting") == 0
            and st.get("victoryPointsToWin") == 10 and not st.get("privateGame")
            and not st.get("playOrderSelectionActive") and len(ps) == 4
            and sorted(p.get("playOrder") or 0 for p in ps) == [1, 2, 3, 4])


def parse_game(raw: dict) -> Optional[Game]:
    """Map one raw colonist.io game object to a Game (field names verified Nov 2026)."""
    try:
        st = raw["setting"]
        players = [
            PlayerResult(
                seat=int(p["playOrder"]),            # 1-based turn order
                username=str(p["username"]),
                rating=None,                         # history has no rating; see /ranked/{season}
                vp=int(p["points"]),
                is_bot=not p.get("isHuman", True),
                quit=bool(p.get("quitWithPenalty", False)),
            )
            for p in raw["players"]
        ]
        return Game(
            game_id=str(raw["id"]),
            timestamp=raw.get("startTime"),
            n_players=len(players),
            map_name=str(st.get("mapSetting")),
            dice_mode=str(st.get("diceSetting")),
            vp_target=int(st.get("victoryPointsToWin", 10)),
            ranked=st.get("gameType") == 6 and st.get("eloType") == 4,
            end_reason="finished" if raw.get("finished") else "unfinished",
            n_turns=raw.get("turnCount"),
            players=players,
        )
    except (KeyError, TypeError, ValueError) as e:
        log.debug("unparseable game (%s): %s", e, str(raw)[:200])
        return None


# ----------------------------------------------------------------------------- crawl
class Crawler:
    def __init__(self, client: Client, out: Path, hash_names: bool):
        self.client = client
        self.out = out
        self.hash_names = hash_names
        out.mkdir(parents=True, exist_ok=True)
        self.raw_path = out / "raw_games.jsonl"
        self.state_path = out / "crawl_state.json"

        self.queue: deque[tuple[str, int]] = deque()   # (username, depth)
        self.enqueued: set[str] = set()                # ever added to queue
        self.visited: set[str] = set()                 # history actually fetched
        self.games: dict[str, Game] = {}               # game_id -> Game (dedup)

    # -- state ---------------------------------------------------------------
    def seed(self, usernames: list[str]):
        for u in usernames:
            self._enqueue(u, 0)

    def _enqueue(self, username: str, depth: int):
        key = username.lower()
        if key not in self.enqueued:
            self.enqueued.add(key)
            self.queue.append((username, depth))

    def save_state(self):
        state = dict(
            queue=list(self.queue),
            enqueued=sorted(self.enqueued),
            visited=sorted(self.visited),
            games={gid: asdict(g) for gid, g in self.games.items()},
        )
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(self.state_path)

    def load_state(self):
        state = json.loads(self.state_path.read_text())
        self.queue = deque(tuple(x) for x in state["queue"])
        self.enqueued = set(state["enqueued"])
        self.visited = set(state["visited"])
        for gid, g in state["games"].items():
            g["players"] = [PlayerResult(**p) for p in g["players"]]
            self.games[gid] = Game(**g)
        log.info("resumed: %d games, %d visited, %d queued",
                 len(self.games), len(self.visited), len(self.queue))

    # -- main loop -------------------------------------------------------------
    def run(self, max_games: int, max_players: Optional[int], max_depth: Optional[int]):
        processed = 0
        with self.raw_path.open("a") as raw_f:
            while self.queue and len(self.games) < max_games:
                if max_players and len(self.visited) >= max_players:
                    break
                username, depth = self.queue.popleft()
                if username.lower() in self.visited:
                    continue
                self.visited.add(username.lower())

                history = self.client.fetch_history(username)
                new = 0
                for raw in history:
                    g = parse_game(raw)
                    if g is None or g.game_id in self.games:
                        continue
                    g.crawl_depth, g.source_player = depth, username
                    self.games[g.game_id] = g
                    raw_f.write(json.dumps({"game_id": g.game_id, "raw": raw}) + "\n")
                    new += 1
                    if max_depth is None or depth < max_depth:
                        for p in g.players:
                            if not p.is_bot and p.username != "Deleted User":
                                self._enqueue(p.username, depth + 1)

                processed += 1
                log.info("[d=%d] %-20s +%d games | total %d | queue %d",
                         depth, username, new, len(self.games), len(self.queue))
                if processed % CHECKPOINT_EVERY == 0:
                    raw_f.flush()
                    self.save_state()
        self.save_state()

    # -- output ----------------------------------------------------------------
    def _name(self, u: str) -> str:
        return hashlib.sha256(u.lower().encode()).hexdigest()[:12] if self.hash_names else u

    def write_csvs(self, max_seats: int = 4):
        standard = [g for g in self.games.values() if g.is_standard()]
        log.info("%d games total, %d standard", len(self.games), len(standard))

        # Wide: one row per game (the original layout).
        meta = ["game_id", "timestamp", "n_players", "map_name", "dice_mode", "vp_target",
                "ranked", "end_reason", "n_turns", "crawl_depth", "source_player",
                "completed", "any_quit", "winner_seat"]
        seat_cols = [f"p{i}_{c}" for i in range(1, max_seats + 1)
                     for c in ("user", "rating", "vp", "is_bot", "quit")]
        with (self.out / "games_wide.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(meta + seat_cols)
            for g in standard:
                by_seat = {p.seat: p for p in g.players}
                row = [g.game_id, g.timestamp, g.n_players, g.map_name, g.dice_mode,
                       g.vp_target, g.ranked, g.end_reason, g.n_turns, g.crawl_depth,
                       self._name(g.source_player), g.completed, g.any_quit, g.winner_seat]
                for i in range(1, max_seats + 1):
                    p = by_seat.get(i)
                    row += ([self._name(p.username), p.rating, p.vp, p.is_bot, p.quit]
                            if p else [None] * 5)
                w.writerow(row)

        # Long: one row per player-game (for rating controls / player FE; cluster on game_id).
        with (self.out / "player_games_long.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["game_id", "timestamp", "seat", "user", "rating", "vp", "win",
                        "is_bot", "quit", "completed", "any_quit", "dice_mode",
                        "n_turns", "crawl_depth"])
            for g in standard:
                ws = g.winner_seat
                for p in sorted(g.players, key=lambda p: p.seat):
                    w.writerow([g.game_id, g.timestamp, p.seat, self._name(p.username),
                                p.rating, p.vp, int(ws == p.seat) if ws else None,
                                p.is_bot, p.quit, g.completed, g.any_quit, g.dice_mode,
                                g.n_turns, g.crawl_depth])


# ----------------------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=Path, required=True, help="file with one username per line")
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--max-games", type=int, default=80_000)
    ap.add_argument("--max-players", type=int, default=None)
    ap.add_argument("--max-depth", type=int, default=None, help="stop expanding beyond this hop count")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--hash-names", action="store_true", help="pseudonymize usernames in CSVs")
    ap.add_argument("--cookies", type=Path, help="optional JSON file of session cookies")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cookies = json.loads(a.cookies.read_text()) if a.cookies else None
    crawler = Crawler(Client(cookies), a.out, a.hash_names)

    if a.resume and crawler.state_path.exists():
        crawler.load_state()
    else:
        seeds = [s.strip() for s in a.seeds.read_text().splitlines()
                 if s.strip() and not s.startswith("#")]
        crawler.seed(seeds)
        log.info("seeded %d players", len(seeds))

    try:
        crawler.run(a.max_games, a.max_players, a.max_depth)
    except KeyboardInterrupt:
        log.info("interrupted; saving state")
        crawler.save_state()
    crawler.write_csvs()


if __name__ == "__main__":
    main()
