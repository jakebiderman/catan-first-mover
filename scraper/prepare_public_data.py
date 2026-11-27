"""Produce the publishable dataset from the raw merged crawl.

- Usernames (players and source_player) are replaced by salted SHA-256 hashes. The salt is
  generated at random and never stored, so hashes cannot be reversed by hashing candidate names.
- Platform user IDs and crawl-time ratings are dropped; each player's season leaderboard rating
  is attached instead (p1_rating..p4_rating).
- The leaderboard is reduced to ratings and games played, without usernames.

  python scraper/prepare_public_data.py merged.csv colonist_leaderboard.csv data/
"""
import hashlib, secrets, sys
from pathlib import Path
import pandas as pd

src, lbf, outdir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
m = pd.read_csv(src, dtype={"game_id": str}, low_memory=False)
lb = pd.read_csv(lbf)
ucol = "username" if "username" in lb else lb.columns[0]
rcol = "skill_rating" if "skill_rating" in lb else "skillRating"
gcol = "games_played" if "games_played" in lb else "gamesPlayed"
SALT = secrets.token_hex(16)
cache = {}

def pseudo(u):
    if pd.isna(u): return u
    k = str(u).lower()
    if k == "deleted user": return "deleted_user"
    return cache.setdefault(k, hashlib.sha256((SALT + k).encode()).hexdigest()[:12])

lbr = dict(zip(lb[ucol].str.lower(), lb[rcol]))
keep = ["game_id", "start_time", "duration_s", "turns", "dice_setting", "finished", "completed",
        "any_quit", "winner_seat", "crawl_part", "crawl_phase", "crawl_depth"]
out = m[keep].copy()
out["source_player"] = m.source_player.map(pseudo)
for i in range(1, 5):
    out[f"p{i}_user"] = m[f"p{i}_user"].map(pseudo)
    out[f"p{i}_rating"] = m[f"p{i}_user"].astype(str).str.lower().map(lbr)
    for col in ("vp", "rank", "quit", "human", "device", "color", "finished"):
        if f"p{i}_{col}" in m: out[f"p{i}_{col}"] = m[f"p{i}_{col}"]
outdir.mkdir(parents=True, exist_ok=True)
out.to_csv(outdir / "games.csv.gz", index=False, compression="gzip")
pd.DataFrame({"skill_rating": lb[rcol], "games_played": lb[gcol]}).to_csv(
    outdir / "leaderboard_ratings.csv.gz", index=False, compression="gzip")
print(f"{len(out):,} games -> {outdir/'games.csv.gz'}; {len(lb):,} ratings -> {outdir/'leaderboard_ratings.csv.gz'}")
