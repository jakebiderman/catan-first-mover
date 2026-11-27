"""Merge crawler CSV exports into one deduplicated file.

Each crawl part is passed as LABEL=PATH; label becomes the crawl_phase column. Games are
deduplicated on game_id, keeping the first occurrence (so list parts in collection order).

  python scraper/merge_parts.py sequential=part1.csv random=part2.csv leaderboard=part4.csv -o merged.csv
"""
import argparse
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("parts", nargs="+", help="LABEL=PATH, in collection order")
ap.add_argument("-o", "--out", default="merged.csv")
a = ap.parse_args()
frames = []
for k, spec in enumerate(a.parts, 1):
    label, path = spec.split("=", 1)
    f = pd.read_csv(path, dtype={"game_id": str}, low_memory=False)
    f["crawl_part"], f["crawl_phase"] = k, label
    frames.append(f); print(f"{label}: {len(f):,} games from {path}")
m = pd.concat(frames, ignore_index=True).drop_duplicates("game_id", keep="first")
m.to_csv(a.out, index=False)
print(f"merged: {len(m):,} unique games -> {a.out}")
