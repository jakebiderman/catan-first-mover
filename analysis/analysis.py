"""Analysis for the Catan turn-order paper.

Reads data/games.csv.gz and data/leaderboard_ratings.csv.gz, writes analysis/results.json
and the figures in paper/figures/. Run from the repository root: python analysis/analysis.py
"""
import json, numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "games.csv.gz"
LBF = ROOT / "data" / "leaderboard_ratings.csv.gz"
FIG = ROOT / "paper" / "figures"
OUT = ROOT / "analysis" / "results.json"
df = pd.read_csv(SRC, dtype={"game_id": str}, low_memory=False)
B = lambda s: s.astype(str).str.lower() == "true"
df["completed"] = B(df.completed); df["any_quit"] = B(df.any_quit)
df["start"] = pd.to_datetime(df.start_time)
R = {}

# ---------------- descriptives ----------------
users = pd.concat([df[f"p{i}_user"] for i in range(1, 5)]).astype(str)
users = users[users != "deleted_user"]
# v3: ratings come from the full season leaderboard (all 23k rated players)
lbdf = pd.read_csv(LBF)                      # ratings of all rated players (no usernames)
pop = lbdf.skill_rating.astype(float)
ratings = {}                                # pseudonymized user -> leaderboard rating
for i in range(1, 5):
    s_ = df[[f"p{i}_user", f"p{i}_rating"]].dropna()
    ratings.update(zip(s_.iloc[:, 0].astype(str), s_.iloc[:, 1].astype(float)))
visited = set(df.source_player.astype(str).str.lower())
rat = pd.Series({u: ratings[u] for u in visited if u in ratings})   # sampled players with a rating
R["desc"] = dict(
    games=len(df), completed=int(df.completed.sum()), incomplete=int((~df.completed).sum()),
    any_quit_pct=100 * df.any_quit.mean(), unique_players=int(users.str.lower().nunique()),
    visited=len(visited), rated=len(rat), rating_mean=rat.mean(), rating_median=rat.median(),
    rating_sd=rat.std(), rating_min=rat.min(), rating_max=rat.max(), rating_1700=int((rat >= 1700).sum()),
    date_min=str(df.start.min().date()), date_max=str(df.start.max().date()), date_median=str(df.start.median().date()),
    median_turns=float(df.turns.median()), median_minutes=float(df.duration_s.median() / 60),
    depth=df.crawl_depth.value_counts().sort_index().to_dict(),
    phases={"sequential": int((df.crawl_phase == "sequential").sum()),
            "random_part1": int(((df.crawl_phase == "random") & (df.crawl_part == 1)).sum()),
            "random_part2": int((df.crawl_part == 2).sum()), "random_part3": int((df.crawl_part == 3).sum()),
            "leaderboard": int((df.crawl_part == 4).sum())},
    lb_n=len(pop), lb_mean=pop.mean(), lb_median=pop.median(), lb_sd=pop.std(), lb_min=pop.min(), lb_max=pop.max(),
    lb_1700=int((pop >= 1700).sum()), lb_pcts=np.quantile(pop, [.1, .5, .9]).tolist(),
    samp_pcts=np.quantile(rat.values, [.1, .5, .9]).tolist(), lb_sampled=int((df.crawl_part == 4).groupby(df.source_player.str.lower()).any().sum()))

c_all = df[df.completed].copy(); c_all["winner_seat"] = c_all.winner_seat.astype(int)
# MAIN SAMPLE (v2): completed games with no quits or bot replacements
c = c_all[~c_all.any_quit].copy()
R["desc"]["main_n"] = len(c); R["desc"]["quitbot_n"] = int(c_all.any_quit.sum())

def seat_stats(d):
    n = len(d); w = np.array([(d.winner_seat == s).sum() for s in (1, 2, 3, 4)]); p = w / n
    chi2 = float(((w - n / 4) ** 2 / (n / 4)).sum())
    out = dict(n=n, wins=w.tolist(), pct=(100 * p).tolist(), se=(100 * np.sqrt(p * (1 - p) / n)).tolist(),
               chi2=chi2, chi2_p=float(stats.chi2.sf(chi2, 3)), gaps=[])
    for k in (1, 2, 3):
        g = p[0] - p[k]; se = np.sqrt((p[0] * (1 - p[0]) + p[k] * (1 - p[k]) + 2 * p[0] * p[k]) / n)
        pv = 2 * stats.norm.sf(abs(g / se))
        out["gaps"].append(dict(seat=k + 1, gap=100 * g, se=100 * se, p=float(pv), p_bonf=float(min(1, 3 * pv))))
    # linear trend: seat coded 1..4, slope of win prob (OLS on 4 points weighted equally)
    out["rel_1v4"] = float(p[0] / p[3])
    return out

R["all"] = seat_stats(c)
R["withquit"] = seat_stats(c_all)
R["phase"] = {
    "Sequential draws": seat_stats(c[c.crawl_phase == "sequential"]),
    "Random draws": seat_stats(c[(c.crawl_phase == "random") & (c.crawl_part <= 3)]),
    "Leaderboard draws": seat_stats(c[c.crawl_part == 4]),
}
# turn count mechanically identifies the winner's seat (game ends on the winner's turn)
R["turnmod"] = pd.crosstab(c.turns % 4, c.winner_seat).values.tolist()
# Tempo-only benchmark: each player i has a latent round T_i at which they would reach 10 VP,
# iid across players; the winner is the first to reach it in turn order. Then
# P(winning round >= r) = S(r)^4, so S is identified from the observed winning-round distribution.
c["round"] = (c.turns + 3) // 4
rs = np.arange(c["round"].min(), c["round"].max() + 2)
S = np.array([(c["round"] >= r).mean() for r in rs]) ** 0.25; pr = S[:-1] - S[1:]
tempo = [float(sum(pr[i] * S[i + 1] ** (s - 1) * S[i] ** (4 - s) for i in range(len(pr)))) for s in (1, 2, 3, 4)]
R["tempo"] = dict(pred=[100 * x for x in tempo], gap=100 * (tempo[0] - tempo[3]),
                  median_round=float(c["round"].median()))
# by game date
c["period"] = np.where(c.start < "2026-07-01", "Before Jul 2026", np.where(c.start < "2026-10-01", "Jul--Sep 2026", "Oct--Nov 2026"))
R["period"] = {k: seat_stats(c[c.period == k]) for k in ["Before Jul 2026", "Jul--Sep 2026", "Oct--Nov 2026"]}

# ---------------- skill quintiles (player-game obs, clustered by player) ----------------
rows = []
for i in range(1, 5):
    t = c[["game_id", "winner_seat", f"p{i}_user"]].copy(); t.columns = ["game_id", "winner_seat", "user"]
    t["user"] = t.user.astype(str).str.lower(); t["seat"] = i; t["win"] = (t.winner_seat == i).astype(int)
    t["rating"] = t.user.map(ratings); rows.append(t)
L = pd.concat(rows).dropna(subset=["rating"])
pr = L.groupby("user").rating.first()
cuts = np.quantile(pop.values, [.2, .4, .6, .8])   # population (leaderboard) quintiles
L["q"] = np.searchsorted(cuts, L.rating.values, side="right") + 1
pq = pd.Series(np.searchsorted(cuts, pr.values, side="right") + 1, index=pr.index)
Q = []
for q in range(1, 6):
    d = L[L.q == q]; G = d.user.nunique()
    g = d.groupby(["user", "seat"]).win.agg(["sum", "count"]).unstack(fill_value=0)
    N = g["count"].sum(); W = g["sum"].sum(); p = W / N
    se = {s: float(np.sqrt(G / (G - 1) * (((g["sum"][s] - p[s] * g["count"][s]) / N[s]) ** 2).sum())) for s in (1, 2, 3, 4)}
    infl = (g["sum"][1] - p[1] * g["count"][1]) / N[1] - (g["sum"][4] - p[4] * g["count"][4]) / N[4]
    gse = float(np.sqrt(G / (G - 1) * (infl ** 2).sum())); gap = float(p[1] - p[4])
    Q.append(dict(q=q, lo=int(pr[pq == q].min()), hi=int(pr[pq == q].max()), players=int(G), obs=int(len(d)),
                  pct=[100 * float(p[s]) for s in (1, 2, 3, 4)], se=[100 * se[s] for s in (1, 2, 3, 4)],
                  gap=100 * gap, gap_se=100 * gse, gap_p=float(2 * stats.norm.sf(abs(gap / gse)))))
w = np.array([1 / x["gap_se"] ** 2 for x in Q]); gv = np.array([x["gap"] for x in Q])
pooled = float((gv * w).sum() / w.sum()); het = float(((gv - pooled) ** 2 * w).sum())
R["quint"] = dict(rows=Q, pooled=pooled, pooled_se=float(np.sqrt(1 / w.sum())), het=het,
                  het_p=float(stats.chi2.sf(het, 4)), rated_players=len(pr), obs=len(L))

# ---------------- seat independence check: seat vs rating ----------------
seat_means = L.groupby("seat").rating.mean()
R["balance"] = dict(mean_rating_by_seat=seat_means.round(1).tolist(),
                    anova_p=float(stats.f_oneway(*[L.rating[L.seat == s] for s in (1, 2, 3, 4)]).pvalue))

json.dump(R, open(OUT, "w"), indent=1, default=float)

# ---------------- figures ----------------
plt.rcParams.update({"font.family": "serif", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
FIG.mkdir(parents=True, exist_ok=True)
# Fig 1: win rate by seat
a = R["all"]; fig, ax = plt.subplots(figsize=(4.6, 3.0))
x = np.arange(1, 5); ax.bar(x, a["pct"], color="#3b6ea5", width=0.6)
ax.errorbar(x, a["pct"], yerr=1.96 * np.array(a["se"]), fmt="none", ecolor="black", capsize=4, lw=1)
ax.axhline(25, ls="--", color="gray", lw=1); ax.text(4.45, 25.05, "25%", color="gray", fontsize=8, va="bottom", ha="right")
for xi, v in zip(x, a["pct"]): ax.text(xi, v + 0.45, f"{v:.1f}%", ha="center", fontsize=9)
ax.set_ylim(22, 27.5); ax.set_xticks(x, ["1st", "2nd", "3rd", "4th"])
ax.set_xlabel("Turn position"); ax.set_ylabel("Win rate (%)")
fig.tight_layout(); fig.savefig(FIG / "fig_seat.pdf"); plt.close(fig)
# Fig 2: gap by quintile
fig, ax = plt.subplots(figsize=(4.6, 3.0))
ys = [x["gap"] for x in Q]; es = [1.96 * x["gap_se"] for x in Q]
ax.errorbar(range(1, 6), ys, yerr=es, fmt="o", color="#3b6ea5", capsize=4)
ax.axhline(0, color="gray", lw=1); ax.axhline(pooled, ls="--", color="#c0504d", lw=1)
ax.text(5.35, pooled, f"pooled\n{pooled:+.1f}", color="#c0504d", fontsize=8, va="center")
ax.set_xticks(range(1, 6), [f"Q{x['q']}\n{x['lo']}–{x['hi']}" for x in Q], fontsize=8)
ax.set_xlim(0.5, 6.0); ax.set_ylabel("Seat 1 − seat 4 win rate (pp)"); ax.set_xlabel("Player rating quintile")
fig.tight_layout(); fig.savefig(FIG / "fig_quintile.pdf"); plt.close(fig)
# Fig 3: rating histogram
fig, ax = plt.subplots(figsize=(4.6, 2.8))
bins = np.arange(800, 2050, 50)
ax.hist(pop.values, bins=bins, density=True, color="#b9c9de", edgecolor="white", label=f"All rated players (n={len(pop):,})")
ax.hist(rat.values, bins=bins, density=True, histtype="step", color="#3b6ea5", lw=1.6, label=f"Directly sampled (n={len(rat):,})")
ax.legend(fontsize=7, frameon=False); ax.set_yticks([])
ax.set_xlabel("Current-season rating"); ax.set_ylabel("Density")
fig.tight_layout(); fig.savefig(FIG / "fig_ratings.pdf"); plt.close(fig)
# Fig 4: gap robustness forest
labs, gs, ses = [], [], []
def add(lbl, s): labs.append(lbl); gs.append(s["gaps"][2]["gap"]); ses.append(s["gaps"][2]["se"])
add("Main sample", R["all"]); add("Incl. quits/bots", R["withquit"])
for k, v in R["phase"].items(): add(k, v)
for k, v in R["period"].items(): add(k.replace("--", "–"), v)
fig, ax = plt.subplots(figsize=(5.0, 2.8)); y = np.arange(len(labs))[::-1]
ax.errorbar(gs, y, xerr=1.96 * np.array(ses), fmt="o", color="#3b6ea5", capsize=3)
ax.axvline(0, color="gray", lw=1); ax.axvline(R["all"]["gaps"][2]["gap"], ls="--", color="#c0504d", lw=1)
ax.set_yticks(y, labs, fontsize=8); ax.set_xlabel("Seat 1 − seat 4 win rate (pp), 95% CI")
fig.tight_layout(); fig.savefig(FIG / "fig_robust.pdf"); plt.close(fig)
print(json.dumps({k: R[k] for k in ["desc", "balance"]}, indent=1, default=float))
print("all", [round(x, 2) for x in R["all"]["pct"]], R["all"]["chi2"], [(g["gap"], g["se"], g["p_bonf"]) for g in R["all"]["gaps"]])
print("quint pooled", pooled, R["quint"]["pooled_se"], het, R["quint"]["het_p"])
print("tempo", R["tempo"]); print(R["turnmod"])
for k, v in {**R["phase"], **R["period"]}.items(): print(k, v["n"], round(v["gaps"][2]["gap"], 2), round(v["gaps"][2]["se"], 2), [round(x, 1) for x in v["pct"]])

# ======================= EXTENSIONS =======================
# ---- within-player comparison (sampled players with >= 50 completed games) ----
visited_set = set(c.source_player.astype(str).str.lower())
LL = pd.concat([pd.DataFrame({"user": c[f"p{i}_user"].astype(str).str.lower(), "seat": i,
                              "win": (c.winner_seat == i).astype(float)}) for i in range(1, 5)])
LL = LL[LL.user.isin(visited_set) & (LL.user != "deleted_user")]
cnt = LL.groupby("user").size(); d = LL[LL.user.isin(cnt[cnt >= 50].index)].copy(); G = d.user.nunique()
X = np.column_stack([(d.seat == s).astype(float) for s in (2, 3, 4)])
Xd = X - pd.DataFrame(X).groupby(d.user.values).transform("mean").values
yd = d.win.values - d.groupby("user").win.transform("mean").values
XtX = np.linalg.inv(Xd.T @ Xd); b = XtX @ Xd.T @ yd; e = yd - Xd @ b
meat = np.zeros((3, 3))
for idx in d.groupby("user").indices.values():
    sc = Xd[idx].T @ e[idx]; meat += np.outer(sc, sc)
V = XtX @ meat @ XtX * G / (G - 1); se = np.sqrt(np.diag(V)); wald = float(b @ np.linalg.inv(V) @ b)
t = d.groupby(["user", "seat"]).win.agg(["mean", "count"]).unstack()
pgap = t["mean"][1] - t["mean"][4]
sev = t["mean"][1] * (1 - t["mean"][1]) / t["count"][1] + t["mean"][4] * (1 - t["mean"][4]) / t["count"][4]
own = d.groupby("user").win.mean(); lr = stats.linregress(own[pgap.index], pgap)
terc = pd.qcut(own, 3, labels=["Low", "Mid", "High"]); d["terc"] = d.user.map(terc)
R["within"] = dict(players=G, obs=len(d), per_player=len(d) / G,
    coef=[100 * float(x) for x in b], se=[100 * float(x) for x in se],
    p=[float(2 * stats.norm.sf(abs(x / y))) for x, y in zip(b, se)], wald=wald, wald_p=float(stats.chi2.sf(wald, 3)),
    gap_mean=100 * float(pgap.mean()), gap_median=100 * float(pgap.median()),
    share_pos=100 * float((pgap > 0).mean()), share_neg=100 * float((pgap < 0).mean()),
    var_gap=1e4 * float(pgap.var()), var_noise=1e4 * float(sev.mean()),
    het_sd=100 * float(np.sqrt(max(pgap.var() - sev.mean(), 0))),
    own_mean=100 * float(own.mean()), slope=float(lr.slope), slope_p=float(lr.pvalue), r=float(lr.rvalue),
    terciles=[dict(name=k, lo=100 * float(own[terc == k].min()), hi=100 * float(own[terc == k].max()),
                   pct=[100 * float(v.win[v.seat == s].mean()) for s in (1, 2, 3, 4)]) for k, v in d.groupby("terc", observed=True)])
for tt in R["within"]["terciles"]: tt["gap"] = tt["pct"][0] - tt["pct"][3]
fig, ax = plt.subplots(figsize=(4.6, 2.8))
ax.hist(100 * pgap.values, bins=np.arange(-50, 52.5, 5), color="#3b6ea5", edgecolor="white")
ax.axvline(0, color="gray", lw=1); ax.axvline(100 * pgap.mean(), color="#c0504d", ls="--", lw=1)
ax.set_xlabel("Player's own seat 1 − seat 4 win rate (pp)"); ax.set_ylabel("Players")
fig.tight_layout(); fig.savefig(FIG / "fig_within.pdf"); plt.close(fig)

# ---- beyond winning: finishing order by seat ----
vp = c[[f"p{i}_vp" for i in range(1, 5)]].values; rk = c[[f"p{i}_rank" for i in range(1, 5)]].values
qt = np.stack([B(c_all[f"p{i}_quit"]).values for i in range(1, 5)], 1)  # quit rates need the full completed sample
qtab = np.array([[qt[:, i].sum(), (~qt[:, i]).sum()] for i in range(4)])
srt = np.sort(vp, 1); margin = srt[:, -1] - srt[:, -2]; ws = c.winner_seat.values
mask23 = (ws == 2) | (ws == 3); dd = vp[mask23, 0] - vp[mask23, 3]
R["order"] = dict(
    rank=[float(rk[:, i].mean()) for i in range(4)], vp=[float(vp[:, i].mean()) for i in range(4)],
    second=[100 * float((rk[:, i] == 2).mean()) for i in range(4)], last=[100 * float((rk[:, i] == 4).mean()) for i in range(4)],
    quit=[100 * float(qt[:, i].mean()) for i in range(4)], quit_p=float(stats.chi2_contingency(qtab)[1]),
    vp14_23=float(dd.mean()), vp14_23_se=float(dd.std() / np.sqrt(len(dd))), n23=int(mask23.sum()),
    margin=[float(margin[ws == s].mean()) for s in (1, 2, 3, 4)], margin_all=float(margin.mean()),
    close=100 * float((srt[:, -2] == 9).mean()))

# ---- trends by quarter ----
c["qtr"] = c.start.dt.tz_localize(None).dt.to_period("Q").astype(str)
QT = []
for qn, v in c.groupby("qtr"):
    vv = v[[f"p{i}_vp" for i in range(1, 5)]].values; w_ = v.winner_seat.values
    nonw = vv[np.arange(4)[None, :] + 1 != w_[:, None]]
    n = len(v); p = [(w_ == s).mean() for s in (1, 2, 3, 4)]
    gse = np.sqrt((p[0] * (1 - p[0]) + p[3] * (1 - p[3]) + 2 * p[0] * p[3]) / n)
    QT.append(dict(q=qn, n=n, nonwin=float(nonw.mean()), turns=float(v.turns.median()), mins=float(v.duration_s.median() / 60),
                   over10=100 * float((vv.max(1) > 10).mean()), gap=100 * float(p[0] - p[3]), gap_se=100 * float(gse)))
lr2 = stats.linregress(np.arange(len(QT)), [x["nonwin"] for x in QT])
R["trend"] = dict(rows=QT, slope=float(lr2.slope), slope_p=float(lr2.pvalue))
json.dump(R, open(OUT, "w"), indent=1, default=float)
print("within", R["within"]["coef"], R["within"]["players"]); print("order", R["order"]["rank"]); print("trend slope", lr2.slope, lr2.pvalue)

# ---- Fig: platform-wide game creation rate from sequential game IDs ----
ids = df[["game_id", "start"]].copy(); ids["id"] = ids.game_id.astype(np.int64); ids["t"] = ids.start.dt.tz_localize(None)
ids = ids.sort_values("t")
R["desc"]["share_since_sep26"] = float((df.start >= "2026-09-01").mean())
R["desc"]["id_corr"] = float(np.corrcoef(ids.t.astype("int64"), ids.id)[0, 1])
R["desc"]["id_out_of_order"] = float((ids.id.diff() < 0).mean())
rate = {}
for per, d in ids.groupby(ids.t.dt.to_period("M")):
    if len(d) < 50: continue
    x = (d.t - d.t.min()).dt.total_seconds() / 86400
    rate[per] = float(np.polyfit(x, d.id, 1)[0])
rate = pd.Series(rate)
R["desc"]["id_rate"] = {str(k): v for k, v in rate.items()}
R["desc"]["id_rate_first"] = (str(rate.index[0]), rate.iloc[0]); R["desc"]["id_rate_last"] = (str(rate.index[-1]), rate.iloc[-1])
fig, ax = plt.subplots(figsize=(5.6, 2.8))
xs = np.arange(len(rate))
ax.bar(xs, rate.values / 1000, width=0.92, color="#3b6ea5", edgecolor="white", linewidth=0.5)
ax.set_xticks(xs[::3], [p.strftime("%b\n%Y") for p in rate.index[::3]], fontsize=7)
ax.set_ylabel("New games per day (thousands)"); ax.set_xlabel("Month")
ax.grid(axis="y", color="#e5e5e5", lw=0.6); ax.set_axisbelow(True)
fig.tight_layout(); fig.savefig(FIG / "fig_months.pdf"); plt.close(fig)
json.dump(R, open(OUT, "w"), indent=1, default=float)
print("id rate", {str(k): round(v) for k, v in rate.items()})
