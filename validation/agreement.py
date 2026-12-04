#!/usr/bin/env python3
"""Agreement between ColonyCounter and blinded manual counts.

Inputs
  results      folder containing per_well_metrics.csv from a ColonyCounter run
  --sheets     one or two filled scoring workbooks from make_scoring_sheets.py
               (or CSV files with columns plate, well, count)
  --key        scoring_key.csv written by make_scoring_sheets.py (needed for workbooks)
  --out        output folder

Outputs
  agreement_per_well.csv     software estimate, each rater's count, manual mean, differences
  agreement_summary.md       statistics and a paragraph ready for the README
  fig_software_vs_manual.png scatter with identity line
  fig_bland_altman_software.png   software minus manual mean against their mean
  fig_bland_altman_raters.png     rater 1 minus rater 2 (two sheets only)

Statistics: Lin's concordance correlation coefficient (CCC) with 95% CI (Fisher z),
Pearson r, mean difference with 95% limits of agreement on the raw scale and on the
log scale (ratio limits), proportion of wells within 10% and 20% of the manual mean,
and ICC(2,1) for the two raters.

Usage:
    python validation/agreement.py Results --sheets scoring_AB.xlsx scoring_CD.xlsx --key scoring_key.csv --out validation
"""
import argparse, os, sys
import numpy as np, pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def ccc(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float); n = len(x)
    mx, my = x.mean(), y.mean(); vx, vy = x.var(ddof=1), y.var(ddof=1); sxy = np.cov(x, y, ddof=1)[0, 1]
    rho = 2 * sxy / (vx + vy + (mx - my) ** 2)
    # Fisher z interval (Lin 1989)
    r = sxy / np.sqrt(vx * vy); u = (mx - my) / (vx * vy) ** 0.25
    z = np.arctanh(rho)
    se = np.sqrt(((1 - r ** 2) * rho ** 2 / ((1 - rho ** 2) * r ** 2) + 2 * rho ** 3 * (1 - rho) * u ** 2 / (r * (1 - rho ** 2) ** 2)
                  - rho ** 4 * u ** 4 / (2 * r ** 2 * (1 - rho ** 2) ** 2)) / (n - 2))
    lo, hi = np.tanh(z - 1.96 * se), np.tanh(z + 1.96 * se)
    return rho, lo, hi, r


def bland_altman(a, b, log=False):
    a = np.asarray(a, float); b = np.asarray(b, float)
    if log:
        m = (a > 0) & (b > 0); a, b = np.log(a[m]), np.log(b[m])
    d = a - b; mean = d.mean(); sd = d.std(ddof=1); n = len(d)
    se = sd / np.sqrt(n); t = stats.t.ppf(0.975, n - 1)
    return dict(n=n, bias=mean, bias_ci=(mean - t * se, mean + t * se), loa=(mean - 1.96 * sd, mean + 1.96 * sd), sd=sd)


def icc21(a, b):
    """ICC(2,1), two-way random, absolute agreement, single measurement."""
    Y = np.column_stack([a, b]).astype(float); n, k = Y.shape
    gm = Y.mean(); rm = Y.mean(1); cm = Y.mean(0)
    ssr = k * ((rm - gm) ** 2).sum(); ssc = n * ((cm - gm) ** 2).sum()
    sse = ((Y - rm[:, None] - cm[None, :] + gm) ** 2).sum()
    msr = ssr / (n - 1); msc = ssc / (k - 1); mse = sse / ((n - 1) * (k - 1))
    return (msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n)


def read_sheet(path, key):
    if path.lower().endswith(".csv"):
        d = pd.read_csv(path); d.columns = [c.strip().lower() for c in d.columns]
        d = d.rename(columns={"image file": "plate", "file": "plate"})
        d["plate"] = d.plate.astype(str).str.replace(r"\.[^.]+$", "", regex=True)
        return d[["plate", "well", "count"]]
    s = pd.read_excel(path, sheet_name=0, header=1)
    s.columns = [str(c).strip().lower() for c in s.columns]
    if key is None: sys.exit("--key is required for scoring workbooks")
    m = s[["item", "count"]].merge(key[["item", "plate", "well"]], on="item", how="left")
    if m.plate.isna().any(): sys.exit(f"{path}: items not found in the key")
    return m[["plate", "well", "count"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results"); ap.add_argument("--sheets", nargs="+", required=True)
    ap.add_argument("--key"); ap.add_argument("--out", required=True)
    ap.add_argument("--column", default="whole_well_equiv", help="software column to compare (default whole_well_equiv)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    P = pd.read_csv(os.path.join(a.results, "per_well_metrics.csv"))
    P["plate"] = P.plate.astype(str)
    key = pd.read_csv(a.key) if a.key else None
    if key is not None: key["plate"] = key.plate.astype(str)
    raters = []
    for i, sh in enumerate(a.sheets, start=1):
        d = read_sheet(sh, key).rename(columns={"count": f"rater{i}"}); d["plate"] = d.plate.astype(str)
        d[f"rater{i}"] = pd.to_numeric(d[f"rater{i}"], errors="coerce"); raters.append(d)
    M = P[["plate", "well", "line", "condition", "n_colonies", a.column]].rename(columns={a.column: "software"})
    for d in raters: M = M.merge(d, on=["plate", "well"], how="inner")
    rcols = [f"rater{i}" for i in range(1, len(raters) + 1)]
    M = M.dropna(subset=rcols + ["software"]).copy()
    if len(M) < 5: sys.exit(f"only {len(M)} wells with both software and manual counts")
    M["manual_mean"] = M[rcols].mean(axis=1); M["diff"] = M.software - M.manual_mean
    M["pct_diff"] = 100 * M["diff"] / M.manual_mean.replace(0, np.nan)
    M.to_csv(os.path.join(a.out, "agreement_per_well.csv"), index=False)

    rho, lo, hi, r = ccc(M.software, M.manual_mean)
    ba = bland_altman(M.software, M.manual_mean); bal = bland_altman(M.software, M.manual_mean, log=True)
    within10 = (M.pct_diff.abs() <= 10).mean(); within20 = (M.pct_diff.abs() <= 20).mean()
    lines = ["# Agreement between ColonyCounter and manual counts", "",
             f"Wells: {len(M)} ({M.plate.nunique()} plates; manual mean range {M.manual_mean.min():.0f} to {M.manual_mean.max():.0f} colonies).",
             f"Software column: `{a.column}`.", "",
             "## Software versus manual mean", "",
             f"- Lin's CCC {rho:.3f} (95% CI {lo:.3f} to {hi:.3f}); Pearson r {r:.3f}",
             f"- Bias (software minus manual) {ba['bias']:+.2f} colonies (95% CI {ba['bias_ci'][0]:+.2f} to {ba['bias_ci'][1]:+.2f}); "
             f"95% limits of agreement {ba['loa'][0]:+.1f} to {ba['loa'][1]:+.1f}",
             f"- Ratio scale: software/manual = {np.exp(bal['bias']):.3f} (95% limits {np.exp(bal['loa'][0]):.3f} to {np.exp(bal['loa'][1]):.3f})",
             f"- Wells within 10% of the manual mean: {100 * within10:.0f}%; within 20%: {100 * within20:.0f}%", ""]
    if len(raters) >= 2:
        rr, rlo, rhi, rp = ccc(M.rater1, M.rater2); bar = bland_altman(M.rater1, M.rater2); icc = icc21(M.rater1, M.rater2)
        lines += ["## Rater 1 versus rater 2", "",
                  f"- Lin's CCC {rr:.3f} (95% CI {rlo:.3f} to {rhi:.3f}); ICC(2,1) {icc:.3f}; Pearson r {rp:.3f}",
                  f"- Bias (rater 1 minus rater 2) {bar['bias']:+.2f} colonies; 95% limits of agreement {bar['loa'][0]:+.1f} to {bar['loa'][1]:+.1f}", ""]
    worst = M.reindex(M.pct_diff.abs().sort_values(ascending=False).index)
    worst = worst[worst.pct_diff.abs() > 20]
    if len(worst):
        lines += ["## Wells differing by more than 20%", "", "| plate | well | software | manual mean | difference (%) |", "|---|---|---|---|---|"]
        lines += [f"| {w.plate} | {w.well} | {w.software:.1f} | {w.manual_mean:.1f} | {w.pct_diff:+.0f} |" for w in worst.itertuples()]
        lines += ["", "Check the QC overlay of each and record the cause (merged colonies, wall artefact, faint colonies, debris).", ""]
    para = (f"Validation against manual counting. On {len(M)} wells from {M.plate.nunique()} plates, colony numbers from ColonyCounter "
            f"agreed with the mean of two blinded manual counts with a concordance correlation coefficient of {rho:.2f} "
            f"(95% CI {lo:.2f} to {hi:.2f}), a bias of {ba['bias']:+.1f} colonies and 95% limits of agreement of {ba['loa'][0]:+.1f} to "
            f"{ba['loa'][1]:+.1f}; {100 * within20:.0f}% of wells were within 20% of the manual mean.")
    if len(raters) >= 2:
        para += f" The two manual counts agreed with each other with a concordance of {rr:.2f} and limits of agreement of {bar['loa'][0]:+.1f} to {bar['loa'][1]:+.1f}."
    lines += ["## Paragraph for the README and the record", "", para, ""]
    with open(os.path.join(a.out, "agreement_summary.md"), "w") as f: f.write("\n".join(lines))
    print("\n".join(lines))

    # figures
    fig, ax = plt.subplots(figsize=(5, 5)); lim = [0, max(M.software.max(), M.manual_mean.max()) * 1.05]
    ax.plot(lim, lim, "k--", lw=1); ax.scatter(M.manual_mean, M.software, s=22, alpha=.8)
    ax.set_xlabel("Manual count (mean of raters)"); ax.set_ylabel(f"ColonyCounter ({a.column})"); ax.set_xlim(lim); ax.set_ylim(lim)
    ax.set_title(f"CCC {rho:.3f}, n = {len(M)}"); fig.tight_layout(); fig.savefig(os.path.join(a.out, "fig_software_vs_manual.png"), dpi=200); plt.close(fig)

    def ba_plot(x, y, xlabel, ylabel, path, b):
        fig, ax = plt.subplots(figsize=(6, 4)); mean = (np.asarray(x) + np.asarray(y)) / 2; d = np.asarray(x) - np.asarray(y)
        ax.scatter(mean, d, s=22, alpha=.8); ax.axhline(b["bias"], color="k"); [ax.axhline(v, color="k", ls="--") for v in b["loa"]]
        ax.set_xlabel(xlabel); ax.set_ylabel(ylabel); ax.set_title(f"bias {b['bias']:+.2f}, LoA {b['loa'][0]:+.1f} to {b['loa'][1]:+.1f}")
        fig.tight_layout(); fig.savefig(path, dpi=200); plt.close(fig)
    ba_plot(M.software, M.manual_mean, "Mean of software and manual", "Software minus manual", os.path.join(a.out, "fig_bland_altman_software.png"), ba)
    if len(raters) >= 2:
        ba_plot(M.rater1, M.rater2, "Mean of the two raters", "Rater 1 minus rater 2", os.path.join(a.out, "fig_bland_altman_raters.png"), bar)
    print("figures and tables written to", a.out)


if __name__ == "__main__":
    main()
