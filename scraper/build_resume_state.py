"""Build a resume-state file for crawler.js from a merged CSV, so a new browser session skips
games and players already collected.

  python scraper/build_resume_state.py merged.csv resume_state.json
  # in the browser console:  CC.loadState(<contents of resume_state.json>)
"""
import json, sys
import pandas as pd

src, out = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, dtype={"game_id": str}, low_memory=False)
ratings, depth = {}, {}
for i in range(1, 5):
    u = df[f"p{i}_user"].astype(str)
    if f"p{i}_rating_now" in df:
        r = df[f"p{i}_rating_now"]
        ratings.update({a.lower(): float(b) for a, b in zip(u[r.notna()], r[r.notna()])})
    human = df[f"p{i}_human"].astype(str).str.lower() == "true"
    for a, d in zip(u[human], df["crawl_depth"][human]):
        if a != "Deleted User":
            depth[a] = min(depth.get(a, 99), int(d) + 1)
visited = set(df.source_player.astype(str).str.lower()) | {"deleted user"}
state = dict(game_ids=df.game_id.tolist(), visited=sorted(visited),
             queue=[[u, d] for u, d in depth.items() if u.lower() not in visited], ratings=ratings)
json.dump(state, open(out, "w"))
print(f"{len(df):,} games, {len(visited):,} visited, {len(state['queue']):,} queued -> {out}")
