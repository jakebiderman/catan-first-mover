# First-Mover Advantage in *Catan*

**Does going first in Catan help you win?** Yes. In 182,905 ranked four-player games on [colonist.io](https://colonist.io), the first-position player wins **26.1%** of games and the last-position player **23.8%**, against a hypothetically balanced share of 25%. First-position play translates to winning about **10% more often** than fourth-position. The advantage is consistent across skill levels.

![Win rate by turn position](paper/figures/fig_seat.png)

| Seat | Win rate | Gap vs. seat 1 |
|---|---|---|
| 1st | **26.14%** | — |
| 2nd | 25.45% | −0.68 pp (± 0.17) |
| 3rd | 24.60% | −1.54 pp (± 0.17) |
| 4th | **23.81%** | −2.33 pp (± 0.17) |

χ²(3) = 225, p < 10⁻⁴⁰. Full write-up: **[paper/catan_turn_order.pdf](paper/catan_turn_order.pdf)**.

## Method overview

Colonist.io assigns turn order at random in ranked matchmaking, making seat mechanistically independent of player skill. A simple comparison of win rates by seat therefore identifies the causal effect of turn order, even though the sample of players may not be representative. As a check, the average rating of the player in each seat is the same to within 0.3 points (1463.5 to 1463.8; ANOVA p = 0.93).

## Data

- **268,438 ranked 4-player base games** (July 2024 to November 2026) involving **119,174 players**, collected from the site's public profile pages.
- **Main sample: 182,905 games** that finished with a winner and had four humans throughout. Games with a quitter or bot replacement are excluded, since bots play differently from humans. Including them gives the same gap (+2.45 pp).
- **Ratings** for all 23,114 rated players come from the season leaderboard and are attached to every player in the data, including opponents.

### Data collection

1. **Link-tracing crawl.** Starting from 11 seed players (mid-rated players and leaderboard players), the crawler records each player's recent ranked games and queues every co-player. We scraped first in order (breadth-first), then switched to drawing the next player at random from the queue to spread away from the seeds.
2. **Leaderboard draws.** To fix the sample's tilt toward heavy, well-connected players, 2,067 players were drawn uniformly at random from the full season leaderboard of 23,114 rated players.

Requests were rate-limited to one every 1.5 to 3 seconds and made from a normal logged-in browser session.

## Robustness

| Check | Seat 1 − seat 4 gap |
|---|---|
| Main sample | +2.33 pp (± 0.17) |
| Including games with quits/bots | +2.45 pp (± 0.14) |
| Sequential crawl only | +2.69 pp (± 0.41) |
| Random-queue crawl only | +2.33 pp (± 0.27) |
| **Leaderboard draws only** (independent of the seeds) | **+2.19 pp (± 0.25)** |
| Within-player (each player vs. themselves, 2,375 players) | +1.98 pp (± 0.29) |

![Gap by rating quintile](paper/figures/fig_quintile.png)

**Skill has no effect on win gap.** Across population rating quintiles (22,813 rated players), the gap ranges only from 2.0 to 2.4 pp (heterogeneity p = 0.93).

**Starting seat impacts final ranking beyond win likelihood.** Seat 1 finishes last in 24.0% of games against 25.8% for seat 4. Even in games won by seat 2 or 3, seat 1 outscores seat 4 by 0.15 VP on average.

## Insights gained during research

- **Turn count describes winner.** The game ends on the winner's turn, so `turns mod 4` identifies the winning seat exactly. Game length is therefore a post-outcome variable and cannot be used as a control.
- **Early data showed an incorrect artifact.** An early data subset showed the approximately correct win gap for high- and low-rated players, but almost no seat effect for mid-rated players (p = 0.02 before correcting for multiple comparisons). With leaderboard ratings and about 25 times more rated observations, that dip disappeared. Small, skewed samples produce convincing noise.
- **The sampling method biases towards heavy players.** Crawling the co-play network finds players roughly in proportion to how much they play. The median sampled player had 82 ranked games, against 2 for the dataset population. Seat randomization keeps the main estimate unbiased, but player-level statements require random leaderboard draws.
- **Games are biased towards recent months.** Each profile shows only recent games, concentrating the sample in recent months. Colonist.io game IDs are sequential, so the slope of ID against time gives a sampling-independent estimate of platform activity. The Colonist.io platform appears to have hosted about 120,000 games a day in 2024, rising to about 235,000 by late 2026.
- **Game mechanisms partially correct for seat effects.** If seat mattered only through moving earlier in each round, seat 1 would lead seat 4 by about 5 pp, twice the effect we observe. Catan's game mechanics partially correct that bias, most likely the "snake" draft that gives seat 4 back-to-back placements.

## Reproduce

```bash
pip install -r requirements.txt
make            # data/ -> analysis/results.json + paper/figures/ -> paper/catan_turn_order.pdf
```

`make paper` needs a LaTeX install (`latexmk`). `make analysis` runs without one.

Open any colonist.io page while logged in, paste `scraper/crawler.js` into the DevTools console, then:

```js
CC.seed(['someUsername']);
CC.run();                     // network mode; CSV saved every 10 minutes and on CC.stop()
// or: await CC.loadLeaderboard(); CC.run({ mode: 'leaderboard' });
```

The endpoints are undocumented and may change. Please keep the default request rate.

## Repository layout

```
paper/        the paper (PDF + LaTeX source) and figures
analysis/     analysis.py (all numbers and figures -> results.json), make_tex.py (builds the paper)
data/         pseudonymized games (games.csv.gz) and leaderboard ratings; see DATA_DICTIONARY.md
scraper/      crawler.js (browser crawler used for the data), merge/resume/pseudonymization scripts,
              colonist_crawler.py (standalone Python alternative)
```


## Limitations

- The sample is not a probability sample of players, and directly sampled players are more active and somewhat stronger than average. The game-level estimate is unaffected because seat is randomized.
- Ratings are current-season values taken at the end of collection, not at game time.
- Board layouts, placements and dice rolls are in colonist.io's replays, which require a paid membership and were not used.

## Data and privacy

Usernames are replaced with salted one-way hashes (the salt was discarded), platform user IDs are removed, and the leaderboard file contains ratings only. Game IDs are kept because the activity estimate depends on them.

## License

Code: MIT (see `LICENSE`). Data are derived from public colonist.io profile pages; check colonist.io's terms before reusing them.
