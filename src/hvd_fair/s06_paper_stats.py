import config

try:
    display
except NameError:
    display = print
import traceback
def safe(f, *a):
    try:
        return f(*a)
    except Exception:
        traceback.print_exc()

# Statistics and extra figures quoted in the paper (Section IV-C, Figs. 4-5)
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr


def paper_stats():

    cov = pd.read_csv(config.OUT_DIR / "station_coverage.csv")
    rows = []
    for pol in ["mean_NO2_ugm3", "mean_PM10_ugm3", "mean_PM25_ugm3"]:
        for var in ["departures_400m", "departures_800m", "served_stops_800m", "residents_800m"]:
            if pol in cov and var in cov:
                x = cov[[pol, var]].dropna()
                if len(x) >= 5:
                    rho, p = spearmanr(x[pol], x[var])
                    rows.append({"pollutant": pol, "transit_variable": var, "n": len(x),
                                 "spearman_rho": round(rho, 2), "p_value": round(p, 3)})
    sp = pd.DataFrame(rows)
    sp.to_csv(config.OUT_DIR / "spearman.csv", index=False)
    display(sp)

    # 2030 annual limit values, Directive (EU) 2024/2881
    LIMITS_2030 = {"mean_NO2_ugm3": 20, "mean_PM10_ugm3": 20, "mean_PM25_ugm3": 10}
    for pol, lim in LIMITS_2030.items():
        if pol in cov:
            v = cov[pol].dropna()
            print(f"{pol}: {len(v)} stations, range {v.min()}-{v.max()}, above 2030 limit ({lim}): {(v > lim).sum()}")

    # Fig. 4: pollution against departures within 800 m
    fig, axs = plt.subplots(1, 2, figsize=(3.45, 1.7), sharex=True)
    for ax, pol, lab, lims in [(axs[0], "mean_NO2_ugm3", "NO$_2$", [(40, "--", "current limit"), (20, ":", "2030 limit")]),
                               (axs[1], "mean_PM25_ugm3", "PM$_{2.5}$", [(10, ":", "2030 limit")])]:
        x = cov[[pol, "departures_800m"]].dropna()
        ax.scatter(x["departures_800m"], x[pol], s=10, c="#2b6cb0", edgecolor="k", lw=0.3)
        ax.set_xscale("log"); ax.set_xlabel("Departures within 800 m (Wed)", fontsize=6)
        ax.set_ylabel(lab + r" 2024 mean ($\mu$g/m$^3$)", fontsize=6); ax.tick_params(labelsize=6)
        for y, ls, txt in lims:
            ax.axhline(y, ls=ls, color="#c8553d", lw=0.7)
            ax.text(130, y - 0.5, txt, fontsize=5.5, color="#c8553d", va="top")
        ax.grid(alpha=0.3, lw=0.4)
    fig.tight_layout(pad=0.3); fig.savefig(config.OUT_DIR / "fig_scatter.png", dpi=300); plt.close(fig)

    # Fig. 5: rubric groups against the MQA dataset-level score
    fs = pd.read_csv(config.OUT_DIR / "fair_scores.csv")
    groups = {"F_total": "F", "A_total": "A", "I_total": "I", "R_total": "R", "HVD_total": "HVD"}
    fig, ax = plt.subplots(figsize=(3.45, 1.75))
    y = np.arange(len(fs)); left = np.zeros(len(fs))
    for col, lab in groups.items():
        v = fs[col].to_numpy() / 30 * 100
        ax.barh(y, v, left=left, label=lab, height=0.6, edgecolor="white", lw=0.4); left += v
    ax.scatter(fs["mqa_pct"], y, marker="D", color="k", s=12, zorder=3, label="MQA")
    ax.set_yticks(y); ax.set_yticklabels(fs["key"], fontsize=6); ax.invert_yaxis()
    ax.set_xlim(0, 100); ax.set_xlabel("Score (%)", fontsize=6); ax.tick_params(labelsize=6)
    ax.legend(ncol=6, fontsize=5.5, loc="lower center", bbox_to_anchor=(0.45, 1.0), frameon=False)
    fig.tight_layout(pad=0.3); fig.savefig(config.OUT_DIR / "fig_compare.png", dpi=300); plt.close(fig)
    print("wrote spearman.csv, fig_scatter.png, fig_compare.png")



safe(paper_stats)
