# Data dictionary

## `games.csv.gz` — one row per game (268,438 rows)

Only ranked four-player base games are included: base map, 10 victory points to win, public matchmaking, platform-assigned turn order, with turn order recorded for all four players.

| Column | Description |
|---|---|
| `game_id` | Colonist.io game ID (sequential; used to estimate platform activity) |
| `start_time` | Game start, UTC (ISO 8601) |
| `duration_s` | Game length in seconds |
| `turns` | Total turns. The game ends on the winner's turn, so `turns % 4` identifies the winning seat; do not use as a control |
| `dice_setting` | Platform dice setting (0 = standard random dice in ranked play) |
| `finished` | Platform's finished flag |
| `completed` | Exactly one player reached 10+ VP (games without a winner are excluded from win-rate analyses) |
| `any_quit` | Any player quit with penalty or was replaced by a bot (excluded from the main sample) |
| `winner_seat` | Turn position (1–4) of the winner; blank if not completed |
| `crawl_part` | Collection run (1–4) |
| `crawl_phase` | `sequential` (breadth-first crawl), `random` (random draws from the crawl queue), `leaderboard` (players drawn at random from the season leaderboard) |
| `crawl_depth` | Hops from the nearest seed player; −1 for leaderboard draws |
| `source_player` | Pseudonymized player whose history the game was collected from |
| `pK_user` | Pseudonymized username of the player in seat K (1–4); `deleted_user` for deleted accounts |
| `pK_rating` | Season leaderboard rating of that player (blank if unrated this season) |
| `pK_vp` | Final victory points |
| `pK_rank` | Finishing rank (1 = winner) |
| `pK_quit` | Quit with penalty |
| `pK_human` | Human player (false = bot) |
| `pK_device` | Platform device-type code (unlabelled; only for games collected in later runs) |
| `pK_color` | Player color code (players may choose colors; not randomized) |
| `pK_finished` | Player was present at the end of the game (later runs only) |

**Main sample** in the paper: `completed == True` and `any_quit == False` (182,905 games).

## `leaderboard_ratings.csv.gz` — one row per rated player (23,114 rows)

The full season-19 base-game leaderboard at the end of collection, without usernames.

| Column | Description |
|---|---|
| `skill_rating` | Current-season matchmaking rating |
| `games_played` | Ranked games played this season (10+, since a rating appears after placement) |

## Pseudonymization

Usernames were lowercased and hashed as `sha256(salt + username)[:12]` with a random salt that was discarded after processing, so the same player has the same ID throughout the data but the mapping cannot be rebuilt. Platform user IDs were dropped.
