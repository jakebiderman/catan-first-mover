"""Builds paper/catan_turn_order.tex from analysis/results.json. Run from the repository root."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
R = json.load(open(ROOT / "analysis" / "results.json"))
D, A, WQ, Q, T = R["desc"], R["all"], R["withquit"], R["quint"], R["tempo"]
f1, f2 = (lambda x: f"{x:.1f}"), (lambda x: f"{x:.2f}")
c = lambda n: f"{n:,}".replace(",", "{,}")

def pfmt(p):
    if p < 1e-4:
        import math; e = math.floor(math.log10(p)); return f"$<10^{{{e+1}}}$"
    if p < 0.001: return "$<0.001$"
    return f"{p:.3f}" if p < 0.1 else f"{p:.2f}"

def pin(p):
    import math
    if p < 1e-4: return f"$p<10^{{{math.floor(math.log10(p))+1}}}$"
    if p < 0.001: return "$p<0.001$"
    return f"$p={p:.3f}$" if p < 0.1 else f"$p={p:.2f}$"

def seat_rows(s):
    out = [f"1st & {c(s['wins'][0])} & {f2(s['pct'][0])} ({f2(s['se'][0])}) & --- & --- \\\\"]
    for k, g in enumerate(s["gaps"]):
        out.append(f"{['2nd','3rd','4th'][k]} & {c(s['wins'][k+1])} & {f2(s['pct'][k+1])} ({f2(s['se'][k+1])}) & "
                   f"$-{f2(g['gap'])}$ ({f2(g['se'])}) & {pfmt(g['p_bonf'])} \\\\")
    return "\n".join(out)

qrows = "\n".join(
    f"Q{x['q']} & {x['lo']}--{x['hi']} & {x['players']} & {c(x['obs'])} & " +
    " & ".join(f2(v) if False else f1(v) for v in x["pct"]) +
    f" & ${x['gap']:+.2f}$ ({f2(x['gap_se'])}) \\\\" for x in Q["rows"])

def rob(label, s):
    g = s["gaps"][2]
    return f"{label} & {c(s['n'])} & " + " & ".join(f1(v) for v in s["pct"]) + f" & ${g['gap']:+.2f}$ ({f2(g['se'])}) \\\\"
robrows = "\n".join([rob("Main sample", A), rob("Including quits and bots", WQ)] +
                    ["\\midrule"] + [rob(k, v) for k, v in R["phase"].items()] +
                    ["\\midrule"] + [rob(k, v) for k, v in R["period"].items()])

g4 = A["gaps"][2]
WP, OR, TR = R["within"], R["order"], R["trend"]
wrows = "\n".join(f"{['2nd','3rd','4th'][k]} & ${WP['coef'][k]:+.2f}$ ({f2(WP['se'][k])}) & {pfmt(WP['p'][k])} \\\\" for k in range(3))
trows = "\n".join(f"{t['name']} & {t['lo']:.0f}--{t['hi']:.0f}\\% & " + " & ".join(f1(x) for x in t['pct']) + f" & ${t['gap']:+.2f}$ \\\\" for t in WP["terciles"])
orows = "\n".join(f"{s+1} & {OR['rank'][s]:.3f} & {OR['vp'][s]:.2f} & {f1(OR['second'][s])} & {f1(OR['last'][s])} & {f1(OR['quit'][s])} & {OR['margin'][s]:.2f} \\\\" for s in range(4))
qrows2 = "\n".join(f"{x['q'][:4]} Q{x['q'][-1]} & {c(x['n'])} & {x['nonwin']:.2f} & {x['turns']:.0f} & {x['mins']:.1f} & {f1(x['over10'])} & ${x['gap']:+.1f}$ ({f1(x['gap_se'])}) \\\\" for x in TR["rows"])
tex = rf"""\documentclass[11pt]{{article}}
\usepackage[margin=1in]{{geometry}}
\usepackage{{lmodern,microtype,xcolor,booktabs,graphicx,amsmath,amssymb,caption,hyperref}}
\usepackage[T1]{{fontenc}}
\captionsetup{{font=small,labelfont=bf}}
\hypersetup{{colorlinks=true,linkcolor=black,urlcolor=blue!50!black,citecolor=black}}
\title{{First-Mover Advantage in \textit{{Catan}}:\\ Evidence from {c(D['games'])} Online Games}}
\author{{Jacob Biderman}}
\date{{November 2026}}
\begin{{document}}
\maketitle

\begin{{abstract}}
\noindent In the competitive strategy game \textit{{Catan}}, players are randomly assigned initial turn order. The game's mechanics attempt to balance any first-mover advantage, but the efficacy of those mechanisms has never been empirically tested. Using {c(D['games'])} ranked four-player games from the online \textit{{Catan}} platform colonist.io, I test first-mover advantage by comparing win rates among randomly assigned players. In practice, the player in first position wins {f2(A['pct'][0])}\% of games. That win rate decreases monotonically for each successive player to the final player's win rate, {f2(A['pct'][3])}\%. The first-versus-last gap of {f2(g4['gap'])} percentage points results in the first-position player winning approximately {round(100*(A['rel_1v4']-1))}\% more often than the fourth-position player, consistent across skill levels. Within-player analysis confirms this trend.
\end{{abstract}}

\section{{Introduction}}
In \textit{{Catan}}, play order is set before the game begins: a first-position player is randomly assigned, usually by a dice roll, or, in online play, by a random number generator (RNG). Players then place their initial settlements in a ``snake'' order (1--2--3--4, then 4--3--2--1) and take turns in the same order. Therefore, the first-position player has a completely free choice of options; the second-position player has a free choice except one; the third-position player has a free choice except two; and so on. In theory, the snake order balances this inequality by allowing the fourth-place player to ``coordinate'' their locations. Whether these features truly balance out is a long-standing question among players, but credible answers are difficult to obtain from tabletop play because samples are small.

On colonist.io, turn order in ranked matchmaking is assigned by the platform, so seat is random by design. This paper uses a large sample of ranked four-player base games to estimate (i) the win rate by seat, (ii) whether the seat effect varies with player skill, and (iii) how much of the effect is attributable to the mechanical tempo advantage of moving earlier within each round.

\section{{Data}}
\subsection{{Source and unit of observation}}
Game records were obtained from colonist.io's public profile pages, which display each player's recent game history. For each game, the record includes the game settings, total turn count, duration, start time, and, for each participant, username, turn position, final victory points (VPs), finishing rank, a quit-with-penalty flag, and a human/bot flag. Games were scraped individually and deduplicated by game ID.

\subsection{{Sample restrictions}}
We retain ranked four-player base games (base map, 10 victory points to win, public matchmaking, platform-assigned order). Turn position is recorded only for more recent games (from July 31, 2024 onward), so older games are excluded. A game is \emph{{completed}} if exactly one player reached the victory-point target (10 or more victory points); {c(D['incomplete'])} games ({100*D['incomplete']/D['games']:.2f}\%) had no such player and are excluded from win-rate calculations. Games in which any player quit or was replaced by a bot ({c(D['quitbot_n'])} completed games, {f1(D['any_quit_pct'])}\% of all games) are excluded from the main sample, since bots play mechanistically differently from people; including them is a robustness check. The main sample therefore contains {c(D['main_n'])} completed games with four human players throughout.

\subsection{{Sampling design}}
The sample was assembled by breadth-first link-tracing on the co-play network. A starting set of eleven players was drawn from two strata: mid-rated players (the author and recent opponents) and high-rated players from the season leaderboard. For each sampled player, all qualifying games in their history were recorded and every human co-participant was added to a queue; players already processed were skipped. In the first phase ({c(D['phases']['sequential'])} games) players were drawn from the queue in first-in-first-out order; thereafter ({c(D['phases']['random_part1'] + D['phases']['random_part2'] + D['phases']['random_part3'])} games) the next player was drawn uniformly at random from the queue, which spreads the sample further from the seeds. Finally, to increase the number of players with known ratings, we drew {c(D['lb_sampled'])} players uniformly at random from the full season leaderboard of {c(D['lb_n'])} rated players and collected their histories ({c(D['phases']['leaderboard'])} additional games). Requests were rate-limited to one every 1.5 to 3 seconds.

The final dataset contains {c(D['games'])} games involving {c(D['unique_players'])} distinct players, of whom {c(D['visited'])} were sampled directly. Games span July 31, 2024 to November {int(D['date_max'][-2:])}, 2026, with the majority of games occurring after September 1, 2026. The median game lasts {int(D['median_turns'])} turns and {D['median_minutes']:.0f} minutes. Because each player's history covers only their most recent games, our sample is concentrated in recent months ({100*D['share_since_sep26']:.0f}\% of games were played after September 1, 2026) and cannot by itself describe activity over time. Colonist.io's game IDs, however, are assigned sequentially: in our data the ID rises almost perfectly with start time (correlation {D['id_corr']:.3f}; only {100*D['id_out_of_order']:.2f}\% of consecutive games out of order). The slope of game ID against time within each month therefore estimates the number of games created per day across the whole platform, independent of how our sample was drawn. Figure~\ref{{fig:months}} shows that the platform roughly doubled over the period, from about {D['id_rate_first'][1]/1000:.0f}{{,}}000 new games per day in mid-2024 to about {D['id_rate_last'][1]/1000:.0f}{{,}}000 in late 2026, with step increases in early 2025 and January 2026. This counter covers all games created on the platform (including casual, private, and bot games), not only ranked four-player games.

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.72\textwidth]{{figures/fig_months.pdf}}
\caption{{Games created per day on colonist.io, estimated from the slope of sequential game IDs against start time within each month (all game types). Months with fewer than 50 games in our data are omitted.}}\label{{fig:months}}
\end{{figure}}

\subsection{{Player ratings}}
\href{{http://colonist.io}}{{Colonist.io}} has a built-in matchmaker rating system, comparable to ELO rating. Game records do not include ratings, and ratings are not tracked historically. We retrieved the platform's full season leaderboard, which lists all {c(D['lb_n'])} players with a current base-game rating (mean {D['lb_mean']:.0f}, s.d.\ {D['lb_sd']:.0f}, range {D['lb_min']:.0f}--{D['lb_max']:.0f}), and attached these ratings to every player in our data, including opponents. {c(D['rated'])} of our {c(D['visited'])} directly sampled players are rated; they are somewhat stronger than the rated population (median {D['samp_pcts'][1]:.0f} versus {D['lb_pcts'][1]:.0f}; Figure~\ref{{fig:ratings}}). Players still in placement matches, or with low activity this season, have no rating. Ratings are measured at collection time rather than at game time. We treat ratings as a proxy for persistent skill and validate our findings on skill by within-player comparisons.

\section{{Identification and methods}}
Because seat is assigned by the platform, it is independent of player characteristics; the seat effect is therefore identified by simple comparisons of win rates, even though the sample of players is not representative. As a check, mean player rating is essentially identical across seats ({', '.join(f'{x:.1f}' for x in R['balance']['mean_rating_by_seat'])} for seats 1 to 4; ANOVA $p={f2(R['balance']['anova_p'])}$).

The primary outcome is an indicator for winning. Final victory points are not used as the main outcome because the winner's score is capped at the target and losers' scores largely reflect game length. Let $p_s$ denote the share of games won by seat $s$. We test the null hypothesis $H_0\!: p_1=p_2=p_3=p_4=\tfrac14$ with a $\chi^2_3$ goodness-of-fit test and report pairwise differences $p_1-p_s$.

For heterogeneity by skill, we construct player--game observations for rated players, assign players to rating quintiles, and estimate seat-specific win rates within each quintile. Because each sampled player contributes many games, standard errors are clustered by player. We test equality of the seat~1 minus seat~4 gap across quintiles with an inverse-variance-weighted $\chi^2_4$ statistic.

\section{{Results}}
\subsection{{Main estimates}}
First, we consider win rates by seat in Table~\ref{{tab:main}} and Figure~\ref{{fig:seat}}, comparing with the win rate of a theoretical, balanced game design of 25\%.

\begin{{table}}[htbp]\centering\small
\caption{{Win rate by turn position, main sample: completed games without quits or bots ($n={c(A['n'])}$)}}\label{{tab:main}}
\begin{{tabular}}{{lrccc}}\toprule
Seat & Wins & Win rate, \% (s.e.) & Gap vs.\ Seat 1, pp (s.e.) & Bonferroni $p$ \\ \midrule
{seat_rows(A)}
\bottomrule\end{{tabular}}
\end{{table}}

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.62\textwidth]{{figures/fig_seat.pdf}}
\caption{{Win rate by turn position with 95\% confidence intervals. Dashed line: 25\%.}}\label{{fig:seat}}
\end{{figure}}

On \href{{http://colonist.io}}{{colonist.io}}, win rates decline monotonically from {f2(A['pct'][0])}\% for the first player to {f2(A['pct'][3])}\% for the last. Equality is decisively rejected ($\chi^2_3={A['chi2']:.1f}$, $p<0.001$), and each successive seat wins significantly less often than the first. In 1{{,}}000 games, the first player would be expected to win about {round(10*A['pct'][0])}, the second player {round(10*A['pct'][1])}, the third player {round(10*A['pct'][2])}, and the last {round(10*A['pct'][3])}.

\subsection{{Robustness}}
Several elements of this study must be evaluated for robustness. First, we changed the order in which we analyzed new players in our database, switching from pulling the next player sequentially to pulling them randomly, partway through the research. This shift increased the results' rigor, since sequential users are closer-connected and therefore may form a non-random subset. By analyzing players from our list of known users randomly, we increase the scope of our research among the universe of \href{{http://colonist.io}}{{colonist.io}} players.

Second, the universe of \href{{http://colonist.io}}{{colonist.io}} players changes over time as new players enter and leave the system.

Third, the main sample excludes games in which a player quit or was replaced by a bot. Adding those games back ($n={c(WQ['n'])}$) gives a gap of ${WQ['gaps'][2]['gap']:+.2f}$~pp (s.e.\ {f2(WQ['gaps'][2]['se'])}), essentially the same as the main estimate.

Fourth, the leaderboard draws provide the check least dependent on our starting players: these {c(D['lb_sampled'])} players were drawn uniformly at random from all {c(D['lb_n'])} rated players rather than reached through the co-play network. Their games show a gap of ${R['phase']['Leaderboard draws']['gaps'][2]['gap']:+.2f}$~pp (s.e.\ {f2(R['phase']['Leaderboard draws']['gaps'][2]['se'])}), statistically indistinguishable from the main estimate, so the result does not depend on how the network crawl was seeded.

Table~\ref{{tab:robust}} and Figure~\ref{{fig:robust}} re-estimate the seat~1 minus seat~4 gap across these subsamples. The estimate is similar across collection phases ({f1(min(v['gaps'][2]['gap'] for v in R['phase'].values()))} to {f1(max(v['gaps'][2]['gap'] for v in R['phase'].values()))}~pp, each within sampling error of the main estimate), even though the later phases reach different populations, and across calendar periods.

\begin{{table}}[htbp]\centering\small
\caption{{Win rate (\%) by seat across subsamples}}\label{{tab:robust}}
\begin{{tabular}}{{lrccccc}}\toprule
Subsample & $n$ & Seat 1 & Seat 2 & Seat 3 & Seat 4 & Gap 1--4, pp (s.e.) \\ \midrule
{robrows}
\bottomrule\end{{tabular}}
\end{{table}}

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.7\textwidth]{{figures/fig_robust.pdf}}
\caption{{Seat 1 minus seat 4 win-rate gap across subsamples, 95\% CIs. Dashed line: main-sample estimate.}}\label{{fig:robust}}
\end{{figure}}

\subsection{{Heterogeneity by skill}}
Next, we ask whether seat-specific win rates differ by \textit{{Catan}} skill level. \textit{{Catan}} is a highly skill-based game, and higher-skill players may be better-positioned to capitalize on minor advantages presented by seat order. However, contrastingly, high-skill players may be able to balance the game more quickly or may take move order into account when making strategic decisions.

Using \href{{http://colonist.io}}{{colonist.io}}'s built-in matchmaker rating (MMR), we divide players into quintiles, with cutoffs taken from the full leaderboard so that each quintile holds one fifth of all rated players. Every rated player in the main sample contributes their games, whether they were sampled directly or appeared as an opponent, giving {c(Q['rated_players'])} players and {c(Q['obs'])} player-games. Overall win rates rise with skill, as stronger players face weaker opponents on average, so comparisons should be made within rows.

\begin{{table}}[htbp]\centering\small
\caption{{Win rate (\%) by seat within player rating quintiles; s.e.\ clustered by player}}\label{{tab:quint}}
\begin{{tabular}}{{lcrrccccc}}\toprule
 & Rating & Players & Obs. & Seat 1 & Seat 2 & Seat 3 & Seat 4 & Gap 1--4, pp (s.e.) \\ \midrule
{qrows}
\bottomrule\end{{tabular}}
\end{{table}}

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.62\textwidth]{{figures/fig_quintile.pdf}}
\caption{{Seat 1 minus seat 4 gap by rating quintile, 95\% CIs clustered by player. Dashed line: pooled estimate.}}\label{{fig:quint}}
\end{{figure}}

The first-versus-last gap is positive in every quintile and statistically indistinguishable across them (pooled ${Q['pooled']:+.2f}$~pp, s.e.\ {f2(Q['pooled_se'])}; $\chi^2_4={f2(Q['het'])}$, $p={f2(Q['het_p'])}$). The gap is nearly constant across the rating distribution, ranging only from {f1(min(x['gap'] for x in Q['rows']))} to {f1(max(x['gap'] for x in Q['rows']))}~pp. There is no evidence that skill eliminates, or meaningfully reduces, the first-player advantage over the observed rating range.

\subsection{{Within-player comparison}}
Because seat is randomized, between-player differences in skill cannot bias the pooled estimates, but they add noise and could in principle interact with the sampling design. A within-player design removes them entirely.

We compare each sampled player's win rate in seats 2 to 4 with their own win rate in seat 1. The sample is the {c(WP['players'])} directly sampled players with at least 50 completed games in the main sample (mean {WP['per_player']:.0f} games each; {c(WP['obs'])} player--games). We estimate a linear probability model of winning on seat indicators with player fixed effects, clustering standard errors by player.

\begin{{table}}[htbp]\centering\small
\caption{{Within-player seat effects: change in win probability relative to the player's own seat-1 games (pp); player fixed effects, s.e.\ clustered by player}}\label{{tab:within}}
\begin{{tabular}}{{lcc}}\toprule
Seat & Effect, pp (s.e.) & $p$ \\ \midrule
{wrows}
\bottomrule\end{{tabular}}\\[3pt]
{{\footnotesize Joint test: $\chi^2_3={WP['wald']:.1f}$, {pin(WP['wald_p'])}; {c(WP['players'])} players, {c(WP['obs'])} player--games.}}
\end{{table}}

The within-player estimates (Table~\ref{{tab:within}}) follow the pooled ones: the seat~4 penalty is {f2(-WP['coef'][2])}~pp and the seat~3 penalty {f2(-WP['coef'][1])}~pp, while the seat~2 penalty ({f2(-WP['coef'][0])}~pp) is smaller and not statistically significant within players. Figure~\ref{{fig:within}} shows the distribution of individual seat~1 minus seat~4 gaps (mean ${WP['gap_mean']:+.1f}$~pp, median ${WP['gap_median']:+.1f}$~pp). {f1(WP['share_pos'])}\% of players do better from seat~1 than seat~4 and {f1(WP['share_neg'])}\% do worse; with roughly {WP['per_player']/4:.0f} games per seat, individual gaps are dominated by sampling noise. Indeed, the variance of individual gaps ({WP['var_gap']:.0f}~pp$^2$) barely exceeds the average sampling variance ({WP['var_noise']:.0f}~pp$^2$), implying a standard deviation of true player-level gaps of only about {f1(WP['het_sd'])}~pp. The gap is unrelated to a player's overall win rate ($r={WP['r']:.3f}$, $p={f2(WP['slope_p'])}$; Table~\ref{{tab:terc}}), consistent with the rating-quintile results and now including unrated players.

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.6\textwidth]{{figures/fig_within.pdf}}
\caption{{Distribution of individual seat~1 minus seat~4 win-rate gaps among players with $\ge$50 games. Dashed line: mean.}}\label{{fig:within}}
\end{{figure}}

\begin{{table}}[htbp]\centering\small
\caption{{Win rate (\%) by seat within terciles of players' own overall win rate}}\label{{tab:terc}}
\begin{{tabular}}{{lcccccc}}\toprule
Tercile & Own win rate & Seat 1 & Seat 2 & Seat 3 & Seat 4 & Gap 1--4, pp \\ \midrule
{trows}
\bottomrule\end{{tabular}}
\end{{table}}

\subsection{{Beyond winning: the full finishing order}}
The seat effect is not confined to first place (Table~\ref{{tab:order}}). Earlier seats finish higher on average, score more points, finish second more often and last less often: seat~1 finishes last in {f1(OR['last'][0])}\% of games against {f1(OR['last'][3])}\% for seat~4. Even in the {c(OR['n23'])} games won by seat~2 or~3, seat~1 outscores seat~4 by {OR['vp14_23']:.2f}~VP (s.e.\ {OR['vp14_23_se']:.3f}), so the advantage reflects a generally stronger position rather than only a head start in the race to 10. Among all completed games, later seats also quit slightly more often ({f1(OR['quit'][0])}\% vs.\ {f1(OR['quit'][3])}\%; $\chi^2_3$ test {pin(OR['quit_p'])}), consistent with weaker starting positions. By contrast, the winner's margin over the runner-up ({OR['margin_all']:.2f}~VP on average; {f1(OR['close'])}\% of games have a runner-up on 9) does not depend on the winner's seat: seat affects how often a player wins, not how decisively.

\begin{{table}}[htbp]\centering\small
\caption{{Finishing outcomes by seat (main sample; quit rates from all completed games)}}\label{{tab:order}}
\begin{{tabular}}{{lcccccc}}\toprule
Seat & Mean rank & Mean VP & 2nd (\%) & Last (\%) & Quit (\%) & Margin if winner (VP) \\ \midrule
{orows}
\bottomrule\end{{tabular}}
\end{{table}}

\subsection{{Trends over time}}
Table~\ref{{tab:trend}} reports game characteristics by calendar quarter. The mean score of non-winners is essentially flat (trend {TR['slope']:+.4f}~VP per quarter, $p={f2(TR['slope_p'])}$), a change of under {abs(TR['slope'])*len(TR['rows']):.2f}~VP across the full period{" that is statistically detectable but substantively negligible" if TR['slope_p'] < 0.05 else ""}; median game length and median game length and the share of games in which the winner finishes above 10 points are flat. The seat~1 minus seat~4 gap is stable at roughly 2 to 3~pp in the well-populated recent quarters; earlier quarters contain few games and are correspondingly noisy.

\begin{{table}}[htbp]\centering\small
\caption{{Game characteristics by quarter (main sample)}}\label{{tab:trend}}
\begin{{tabular}}{{lrccccc}}\toprule
Quarter & Games & Non-winner VP & Turns & Minutes & Win $>$10 VP (\%) & Gap 1--4 (s.e.) \\ \midrule
{qrows2}
\bottomrule\end{{tabular}}
\end{{table}}

\subsection{{Tempo versus placement}}
The game ends on the winner's turn, so the total turn count identifies the winner's seat exactly. Game length is therefore a post-outcome variable and cannot be used as a control or for splitting the sample.

It can, however, discipline a benchmark. Suppose each player $i$ has a latent round $T_i$ at which they would reach 10 points, drawn independently from a common distribution with survival function $S(r)=\Pr(T_i\ge r)$, and the winner is the first to reach it in turn order. Then $\Pr(\text{{game reaches round }} r)=S(r)^4$, so $S$ is identified from the observed distribution of winning rounds (median {T['median_round']:.0f}). Seat $s$ wins in round $r$ if $T_s=r$, earlier seats have $T_j>r$, and later seats have $T_j\ge r$:
\[
\Pr(\text{{seat }} s \text{{ wins}})=\sum_r \bigl[S(r)-S(r+1)\bigr]\,S(r+1)^{{s-1}}\,S(r)^{{4-s}}.
\]
This pure-tempo model predicts win rates of {', '.join(f1(x) for x in T['pred'])}\% for seats 1--4, a first-versus-last gap of {f1(T['gap'])}~pp, roughly {T['gap']/g4['gap']:.1f} times the observed {f2(g4['gap'])}~pp. Taken at face value, the tempo head start alone would produce a larger advantage than we see, and something narrows it: the snake draft, which gives the last player two consecutive initial placements and first pick of second settlements, is the natural candidate, as is strategic targeting of the leader (for example, robber placement). The model's independence assumption is strong, so this decomposition should be read as suggestive.

\section{{Limitations}}
\begin{{itemize}}
\item \textbf{{Sampling.}} The link-tracing design is not a probability sample of colonist.io players. Seat randomization protects internal validity, but the population of games over-represents the seeds' networks and active players; the random-draw phases mitigate this.
\item \textbf{{Sample skill.}} Directly sampled players win {f1(WP['own_mean'])}\% of their games and have a median rating of {D['samp_pcts'][1]:.0f} against {D['lb_pcts'][1]:.0f} for all rated players, so the sample tilts toward somewhat stronger-than-average players.
\item \textbf{{Top players.}} Only {c(D['lb_1700'])} of {c(D['lb_n'])} rated players are at or above 1700, so elite play is thinly represented even in the top quintile.
\item \textbf{{Ratings.}} Ratings are current-season values taken from the leaderboard at the end of collection, not at game time, and are missing for players in placement matches or inactive this season.
\item \textbf{{Inference.}} Pooled game-level tests treat games as independent; players recur across games. The player-clustered quintile analysis, which yields a similar pooled gap, provides a conservative check.
\item \textbf{{Board layout.}} Each board itself is similarly randomized, leading to significant variation between games. Some boards may allow for a stronger second-position play, or even fourth-position play.
\end{{itemize}}

\section{{Conclusion}}
In ranked four-player \textit{{Catan}} on colonist.io, the first player wins {f2(A['pct'][0])}\% of games and the last {f2(A['pct'][3])}\%. The advantage declines steadily with seat, is robust across subsamples, and is similar for weaker and stronger players. It is modest in absolute terms, about one extra win per {100/g4['gap']:.0f} games relative to the last seat, but large enough that it is unlikely to be noise and large enough to matter for rating systems that treat seat as irrelevant.

\begin{{figure}}[htbp]\centering
\includegraphics[width=0.58\textwidth]{{figures/fig_ratings.pdf}}
\caption{{Distribution of current-season ratings: all rated players on the season leaderboard ($n={c(D['lb_n'])}$, shaded) and directly sampled players ($n={c(D['rated'])}$, outline).}}\label{{fig:ratings}}
\end{{figure}}

\appendix
\section{{Data collection details}}
{{\sloppy Games were retrieved from the JSON endpoint \texttt{{/api/profile/\{{username\}}/history}}, ratings from \texttt{{/api/profile/\{{username\}}/ranked/\{{season\}}}}, and the full season leaderboard from \texttt{{/api/leaderboards/Classic4P/}} (paged with \texttt{{start}} and \texttt{{end}} parameters). Qualifying games satisfy \texttt{{gameType}}$=6$, \texttt{{eloType}}$=4$ (ranked four-player base game), \texttt{{mapSetting}}$=0$, 10 victory points, not private, no manual order selection, and a complete set of \texttt{{playOrder}} values $\{{1,2,3,4\}}$. Crawl depth (hops from the nearest seed) ranges from 0 to {max(int(k) for k in D['depth'])}; leaderboard-sampled players are recorded with depth $-1$.\par}}

\end{{document}}
"""
open(ROOT / "paper" / "catan_turn_order.tex", "w").write(tex)
