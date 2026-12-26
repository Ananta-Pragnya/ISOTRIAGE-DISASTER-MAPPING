"""Sensitivity of the TTI ranking to the model's hand-set assumptions.

Varies the parameters that are *chosen*, not measured, and reports how much the ranking moves:
  - safe_elev   : what counts as "safe high ground" (10..14 m)
  - regional DEM bias : a single uniform vertical shift of the whole DEM (shared/systematic error)
  - rate        : vertical rise rate (included only to DEMONSTRATE rank-invariance)
  - DEM error (independent MC) : per-node Gaussian noise -> top-k inclusion frequency + rank spread

Outputs
  research/results/sensitivity.json
  research/results/fig_rank_stability.png   (rank interval per place across the DEM-error ensemble)

Important: top-k INCLUSION FREQUENCY across scenarios is a stability diagnostic, NOT a calibrated
probability of isolation. It says "how often this place is near the top under plausible parameter
choices", nothing about real-world likelihood.

Run:  python research/sensitivity.py
"""
from __future__ import annotations
import json, math, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from flood_seg import chennai_pipeline as P
from research.baseline import spearman, rankdata, topk_jaccard  # reuse hand-rolled stats

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
TAU = 6.0


def urgency_vec(tti, query):
    out = np.zeros(len(query))
    for i, q in enumerate(query):
        t = tti[q]
        out[i] = 0.0 if math.isinf(t) else 1.0 / (1.0 + t / TAU)
    return out


def run(k=20, mc=25, seed=0):
    os.makedirs(RESULTS, exist_ok=True)
    t0 = time.perf_counter()
    c = P.build_static()
    query = c.query
    names = {q: None for q in query}
    snap_name = {}
    for i, p in enumerate(c.places):
        snap_name.setdefault(c.snap[i], p["name"])
    qname = [snap_name.get(q, f"node{q}") for q in query]

    def solve_urg(elev, rate, safe_elev):
        tti, _ = P.solve(c, elev, rate, safe_elev)
        return urgency_vec(tti, query), tti

    base_urg, base_tti = solve_urg(c.elev0, 0.5, 12.0)
    base_rank = rankdata(-base_urg)
    base_top = set(np.argsort(-base_urg)[:k])

    out = {"k": k, "mc": mc, "seed": seed}

    # ---- safe_elev sweep (deterministic) ----
    safe_sweep = []
    track = ["Nandanam", "Jafferkhanpet", "Velachery", "Saidapet", "Kotturpuram"]
    name_to_i = {qname[i]: i for i in range(len(qname))}
    for se in [10.0, 11.0, 12.0, 13.0, 14.0]:
        u, tti = solve_urg(c.elev0, 0.5, se)
        rec = {"safe_elev": se,
               "spearman_vs_base": round(spearman(base_urg, u), 3),
               "topk_jaccard_vs_base": round(topk_jaccard(base_urg, u, k), 3),
               "n_isolated_within_48h": int(sum(1 for q in query if math.isfinite(tti[q]) and tti[q] <= 48))}
        for nm in track:
            if nm in name_to_i:
                q = query[name_to_i[nm]]
                rec[nm + "_tti"] = (None if math.isinf(tti[q]) else round(float(tti[q]), 1))
        safe_sweep.append(rec)
    out["safe_elev_sweep"] = safe_sweep

    # ---- regional (systematic) DEM bias: one uniform vertical shift ----
    reg = []
    for b in [-1.0, -0.5, 0.0, 0.5, 1.0]:
        u, tti = solve_urg(c.elev0 + b, 0.5, 12.0)
        reg.append({"bias_m": b, "spearman_vs_base": round(spearman(base_urg, u), 3),
                    "topk_jaccard_vs_base": round(topk_jaccard(base_urg, u, k), 3),
                    "n_isolated_within_48h": int(sum(1 for q in query if math.isfinite(tti[q]) and tti[q] <= 48))})
    out["regional_bias_sweep"] = reg

    # ---- rate: demonstrate rank-invariance ----
    rate_checks = []
    for r in [0.3, 0.5, 0.8]:
        u, _ = solve_urg(c.elev0, r, 12.0)
        rate_checks.append({"rate": r, "spearman_vs_base_rate0.5": round(spearman(base_urg, u), 4)})
    out["rate_invariance"] = {"note": "deterministic ranking is invariant to rate (pure time rescale)",
                              "checks": rate_checks}

    # ---- independent DEM-error ensemble -> top-k inclusion frequency + rank spread ----
    rng = np.random.default_rng(seed)
    ranks = np.zeros((mc, len(query)))
    intop = np.zeros(len(query))
    for m in range(mc):
        e = c.elev0 + rng.normal(0, 1.5, c.n).astype(np.float32)
        r = float(rng.uniform(0.3, 0.8))
        u, _ = solve_urg(e, r, 12.0)
        rk = rankdata(-u)
        ranks[m] = rk
        intop[np.argsort(-u)[:k]] += 1
    incl_freq = intop / mc
    rank_med = np.median(ranks, axis=0)
    rank_p10 = np.percentile(ranks, 10, axis=0)
    rank_p90 = np.percentile(ranks, 90, axis=0)

    always = int((incl_freq == 1.0).sum())
    never = int((incl_freq == 0.0).sum())
    sometimes = int(((incl_freq > 0) & (incl_freq < 1)).sum())
    out["dem_error_ensemble"] = {
        "note": "inclusion frequency = fraction of %d DEM-error draws in which the place is top-%d. "
                "A STABILITY diagnostic, not a probability of real isolation." % (mc, k),
        "places_always_topk": always, "places_sometimes_topk": sometimes, "places_never_topk": never,
        "unstable_top_places": sorted(
            [{"name": qname[i], "incl_freq": round(float(incl_freq[i]), 2),
              "rank_med": int(rank_med[i]), "rank_p10": int(rank_p10[i]), "rank_p90": int(rank_p90[i])}
             for i in range(len(query)) if 0 < incl_freq[i] < 1],
            key=lambda d: -d["incl_freq"])[:20],
    }

    json.dump(out, open(os.path.join(RESULTS, "sensitivity.json"), "w"), indent=1)
    _fig_rank_stability(qname, base_urg, rank_med, rank_p10, rank_p90, k)

    # ---- console ----
    print("=" * 72)
    print("SENSITIVITY  (base: safe_elev=12, rate=0.5; k=%d, DEM-error draws=%d)" % (k, mc))
    print("=" * 72)
    print("\nsafe_elev sweep (Spearman / top-%d Jaccard vs base; tracked TTIs):" % k)
    for r in safe_sweep:
        extra = "  ".join(f"{nm}={r.get(nm+'_tti')}" for nm in track)
        print("  safe=%4.1fm  rho=%+.3f  J=%.3f  n_iso=%3d   %s"
              % (r["safe_elev"], r["spearman_vs_base"], r["topk_jaccard_vs_base"], r["n_isolated_within_48h"], extra))
    print("\nregional DEM bias sweep:")
    for r in reg:
        print("  bias=%+.1fm  rho=%+.3f  J=%.3f  n_iso=%3d"
              % (r["bias_m"], r["spearman_vs_base"], r["topk_jaccard_vs_base"], r["n_isolated_within_48h"]))
    print("\nrate invariance:", [(c2["rate"], c2["spearman_vs_base_rate0.5"]) for c2 in rate_checks])
    de = out["dem_error_ensemble"]
    print("\nDEM-error ensemble top-%d: always=%d  sometimes=%d (volatile)  of %d places"
          % (k, de["places_always_topk"], de["places_sometimes_topk"], len(query)))
    for d in de["unstable_top_places"][:10]:
        print("  %-22s incl=%.2f  rank med=%3d [%3d-%3d]" % (d["name"][:21], d["incl_freq"], d["rank_med"], d["rank_p10"], d["rank_p90"]))
    print("\nwall=%.1fs -> research/results/sensitivity.json + fig_rank_stability.png" % (time.perf_counter() - t0))
    return out


def _fig_rank_stability(qname, base_urg, rank_med, rank_p10, rank_p90, k):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    order = np.argsort(rank_med)[: 2 * k]           # the ~top-40 by median rank
    y = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(7, 9))
    for yi, i in zip(y, order):
        ax.plot([rank_p10[i], rank_p90[i]], [yi, yi], color="#4C78A8", lw=2, alpha=0.6)
        ax.plot(rank_med[i], yi, "o", color="#E45756", ms=4)
    ax.axvline(k + 0.5, color="#999", ls="--", lw=1, label=f"top-{k} cutoff")
    ax.set_yticks(y); ax.set_yticklabels([qname[i][:22] for i in order], fontsize=6)
    ax.invert_yaxis()
    ax.set_xlabel("rank across DEM-error draws (1 = most urgent)   •=median, bar=p10–p90")
    ax.set_title("Ranking stability under DEM error (±1.5 m, 25 draws)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "fig_rank_stability.png"), dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    run()
