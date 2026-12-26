"""STUDY 1 (scenario): temporal connectivity (TTI) vs conventional inundation baselines.

Research question
-----------------
Under the SAME flood scenario and modelling assumptions, how do settlement rankings
based on temporal network connectivity (time-to-isolation, TTI) differ from rankings
based on LOCAL INUNDATION severity?

Conventional baselines (all derived from the same spill-fill flood field `f`, so the
only thing that differs is the DECISION RULE, not the input data):

  A  area_inundation   : fraction of road nodes within `buffer_m` of the place whose
                         flood-arrival level <= water level at the HORIZON.  ("how much of
                         the area floods" -- extent/severity, ignores connectivity)
  A_now                : same, but at the DECISION-TIME water level (less information).
  B  isolated_binary   : is the place already cut off from safe ground at the decision time?
                         (current connectivity -- a 0/1 conventional trigger)
  C  dist_to_hospital  : metres to nearest hospital. EXPLICITLY a weak accessibility
                         comparator, NOT a flood-severity baseline.

Primary method:  TTI (hours until the last route to safe ground is severed).

Information matching
--------------------
TTI uses the full forward closure schedule. A single inundation snapshot at the decision
time uses less information, so we report inundation BOTH at the decision time (`A_now`,
unmatched) and at the horizon (`A`, matched to TTI's information). This is disclosed, not
hidden.

Internal-evaluation caveat
--------------------------
We also measure how well each baseline recovers the scenario's own isolation outcome
(label = TTI <= horizon). Because that label is produced by the same closure model TTI
uses, high TTI performance here is tautological and is NOT evidence of historical skill.
The informative quantity is the GAP: how much of the connectivity outcome local inundation
FAILS to recover. See research/historical_evidence.md for why Study 1 != validation.

Run:  python research/baseline.py
Out:  research/results/baseline.json          (config + per-place table + metrics)
      research/results/fig_tti_vs_inundation.png
      research/results/fig_rank_agreement.png
"""
from __future__ import annotations
import json, math, os, sys, time
from dataclasses import dataclass, asdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from flood_seg import chennai_pipeline as P

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


@dataclass
class Config:
    rate: float = 0.5          # m/h vertical rise (fixed; ranking is rate-invariant -- see audit)
    safe_elev: float = 12.0    # m; >= this is "safe high ground"
    horizon_h: float = 48.0    # forecast window
    decision_h: float = 12.0   # "now" at which a conventional snapshot would be taken
    buffer_m: float = 500.0    # settlement neighbourhood radius for area inundation
    topk: int = 20
    seed: int = 0


# ---------------------------------------------------------------- geometry helpers
def latlon_to_local_m(coords):
    """Equirectangular projection to metres about the bbox centroid (fine for a city-sized bbox)."""
    lat0 = float(np.median(coords[:, 0]))
    R = 6371000.0
    x = np.radians(coords[:, 1] - np.median(coords[:, 1])) * R * math.cos(math.radians(lat0))
    y = np.radians(coords[:, 0] - lat0) * R
    return np.column_stack([x, y])


# ---------------------------------------------------------------- rank statistics (hand-rolled, transparent)
def rankdata(a):
    """Average ranks, ties shared (like scipy.stats.rankdata default)."""
    a = np.asarray(a, float)
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a), float)
    sa = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sa[j + 1] == sa[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def spearman(x, y):
    """Spearman rho = Pearson on ranks. Returns nan if either is constant."""
    rx, ry = rankdata(x), rankdata(y)
    rx -= rx.mean(); ry -= ry.mean()
    d = math.sqrt((rx * rx).sum() * (ry * ry).sum())
    return float((rx * ry).sum() / d) if d > 0 else float("nan")


def auc_mann_whitney(score, label):
    """Rank-based ROC-AUC: P(score[pos] > score[neg]), ties count 0.5. label in {0,1}."""
    score = np.asarray(score, float); label = np.asarray(label).astype(bool)
    npos = int(label.sum()); nneg = int((~label).sum())
    if npos == 0 or nneg == 0:
        return float("nan")
    r = rankdata(score)
    auc = (r[label].sum() - npos * (npos + 1) / 2.0) / (npos * nneg)
    return float(auc)


def average_precision(score, label):
    """Area under precision-recall curve via the step formula (higher score = more positive)."""
    score = np.asarray(score, float); label = np.asarray(label).astype(int)
    order = np.argsort(-score, kind="mergesort")
    lab = label[order]
    tp = np.cumsum(lab)
    precision = tp / (np.arange(len(lab)) + 1)
    recall = tp / max(1, lab.sum())
    # sum precision at each positive (interpolation-free AP)
    ap = 0.0; prev_recall = 0.0
    for i in range(len(lab)):
        if lab[i] == 1:
            ap += precision[i] * (recall[i] - prev_recall)
            prev_recall = recall[i]
    return float(ap)


def topk_jaccard(score_a, score_b, k, higher_is_more_urgent_a=True, higher_is_more_urgent_b=True):
    ia = set(np.argsort(-np.asarray(score_a, float) if higher_is_more_urgent_a else np.asarray(score_a, float))[:k])
    ib = set(np.argsort(-np.asarray(score_b, float) if higher_is_more_urgent_b else np.asarray(score_b, float))[:k])
    u = len(ia | ib)
    return (len(ia & ib) / u) if u else float("nan")


# ---------------------------------------------------------------- experiment
def run(cfg: Config = Config()):
    os.makedirs(RESULTS, exist_ok=True)
    t0 = time.perf_counter()
    c = P.build_static()

    # one deterministic spill-fill field + TTI on the pure terrain scenario (no observed stand-in)
    f = P.flood_threshold(c.elev0, c.adj, c.sources)          # water-arrival LEVEL (m) per node
    et = np.maximum(f[c.eu], f[c.ev])
    et = np.where(np.isfinite(et), et / cfg.rate, np.inf)      # LEVEL -> hours via constant rate
    safe_mask = c.elev0 >= cfg.safe_elev
    tti = P.tti_fast(c.n, c.eu, c.ev, et, safe_mask, c.query)  # {node: hours}

    water_H = cfg.rate * cfg.horizon_h       # water level (m) at the horizon
    water_now = cfg.rate * cfg.decision_h    # water level (m) at the decision time

    # node flooded (by spill-fill) at a given water level
    flooded_H = f <= water_H
    flooded_now = f <= water_now

    # KD-tree over road nodes in local metres for buffer queries
    from scipy.spatial import cKDTree
    xy = latlon_to_local_m(c.coords)
    tree = cKDTree(xy)

    # hospitals -> nearest local-metre coords for a distance comparator
    hosp = c.feats["hospitals"]
    if hosp:
        hll = np.array([[h["lat"], h["lon"]] for h in hosp], float)
        # project hospital latlon with the SAME transform as nodes
        lat0 = float(np.median(c.coords[:, 0])); lon0 = float(np.median(c.coords[:, 1]))
        R = 6371000.0
        hx = np.radians(hll[:, 1] - lon0) * R * math.cos(math.radians(lat0))
        hy = np.radians(hll[:, 0] - lat0) * R
        htree = cKDTree(np.column_stack([hx, hy]))
    else:
        htree = None

    # structural reachability (can the place EVER reach safe ground with all edges?)
    import collections
    sink = c.n
    alladj = collections.defaultdict(list)
    for u, v in zip(c.eu, c.ev):
        alladj[int(u)].append(int(v)); alladj[int(v)].append(int(u))
    for s in np.where(safe_mask)[0]:
        alladj[int(s)].append(sink); alladj[sink].append(int(s))
    seen = {sink}; dq = collections.deque([sink])
    while dq:
        x = dq.popleft()
        for y in alladj[x]:
            if y not in seen:
                seen.add(y); dq.append(y)

    rows = []
    buffers = []                                              # per-place road-node index sets (reused for sweep)
    for i, p in enumerate(c.places):
        q = c.snap[i]
        t = tti[q]
        idx = tree.query_ball_point(xy[q], cfg.buffer_m)      # road nodes within buffer
        nb = np.array(idx, int)
        buffers.append(nb)
        area_inund_H = float(flooded_H[nb].mean()) if nb.size else 0.0
        area_inund_now = float(flooded_now[nb].mean()) if nb.size else 0.0
        isolated_now = bool(math.isfinite(t) and t <= cfg.decision_h) or (t == 0.0)
        dist_hosp = float(htree.query(xy[q])[0]) if htree is not None else float("nan")
        rows.append({
            "name": p["name"], "lat": p["lat"], "lon": p["lon"], "place": p["place"],
            "node_elev": round(float(c.elev0[q]), 2),
            "tti_h": (None if math.isinf(t) else round(float(t), 3)),
            "never_isolated": bool(math.isinf(t)),
            "connected_ever": bool(q in seen),
            "n_buffer_nodes": int(nb.size),
            "area_inund_horizon": round(area_inund_H, 4),
            "area_inund_now": round(area_inund_now, 4),
            "isolated_by_decision": isolated_now,
            "dist_hospital_m": (None if math.isnan(dist_hosp) else round(dist_hosp, 1)),
        })

    # ---- analysis cohort: places that can EVER reach safe ground (exclude structural islands) ----
    cohort_idx = [i for i, r in enumerate(rows) if r["connected_ever"]]
    cohort = [rows[i] for i in cohort_idx]
    # urgency score for ranking: soonest isolation = most urgent. Never-isolated -> urgency 0.
    def urgency(r):
        return 0.0 if r["tti_h"] is None else 1.0 / (1.0 + r["tti_h"] / 6.0)
    tti_urg = np.array([urgency(r) for r in cohort])
    area_H = np.array([r["area_inund_horizon"] for r in cohort])
    area_N = np.array([r["area_inund_now"] for r in cohort])
    iso_bin = np.array([1.0 if r["isolated_by_decision"] else 0.0 for r in cohort])
    dist = np.array([(r["dist_hospital_m"] if r["dist_hospital_m"] is not None else np.nan) for r in cohort])

    # scenario isolation label (internal target): isolated within the horizon
    label_iso = np.array([(r["tti_h"] is not None) for r in cohort]).astype(int)

    metrics = {
        "cohort_n": len(cohort),
        "n_isolated_within_horizon": int(label_iso.sum()),
        "n_never_isolated": int((label_iso == 0).sum()),
        "spearman_tti_urgency_vs": {
            "area_inund_horizon": round(spearman(tti_urg, area_H), 3),
            "area_inund_now": round(spearman(tti_urg, area_N), 3),
            "neg_dist_hospital": round(spearman(tti_urg, -np.nan_to_num(dist, nan=np.nanmax(dist))), 3),
        },
        "topk_jaccard_vs_tti": {
            "k": cfg.topk,
            "area_inund_horizon": round(topk_jaccard(tti_urg, area_H, cfg.topk), 3),
            "area_inund_now": round(topk_jaccard(tti_urg, area_N, cfg.topk), 3),
        },
        "internal_recovery_of_isolation_label": {
            "note": "target = (TTI<=horizon); produced by the SAME model as TTI. Tautological for TTI; informative only as the inundation GAP.",
            "auc_area_inund_horizon": round(auc_mann_whitney(area_H, label_iso), 3),
            "auc_area_inund_now": round(auc_mann_whitney(area_N, label_iso), 3),
            "ap_area_inund_horizon": round(average_precision(area_H, label_iso), 3),
            "ap_area_inund_now": round(average_precision(area_N, label_iso), 3),
            "base_rate": round(float(label_iso.mean()), 3),
        },
    }

    # ---- decision-time sweep: how much can a flood map at time t_d say about eventual isolation? ----
    # (information matching: later snapshots see more of the schedule, approaching TTI's information)
    sweep = []
    for td in [3.0, 6.0, 12.0, 24.0]:
        wl = cfg.rate * td
        fl = f <= wl
        a_td = np.array([float(fl[buffers[i]].mean()) if buffers[i].size else 0.0 for i in cohort_idx])
        sweep.append({"decision_h": td, "water_level_m": round(wl, 2),
                      "auc_vs_isolation_label": round(auc_mann_whitney(a_td, label_iso), 3),
                      "spearman_vs_tti_urgency": round(spearman(tti_urg, a_td), 3),
                      "mean_inund_fraction": round(float(a_td.mean()), 3)})
    metrics["decision_time_sweep"] = {
        "note": "Inundation extent within buffer at increasing decision times vs the (TTI-defined) isolation "
                "outcome. AUC rises toward 1 as the snapshot approaches the horizon -- i.e. extent only matches "
                "connectivity once the flood is nearly complete; earlier, the network view carries extra signal.",
        "rows": sweep,
    }

    # ---- disagreement sets (the scientific payload) ----
    # Uses the DISCRIMINATING inundation signal: the flood map at the decision time (area_now).
    # (area at the horizon saturates to ~1.0 under near-total inundation and cannot rank -- see sweep.)
    cohort_arr = cohort
    rank_tti = rankdata(-tti_urg)          # rank 1 = most urgent by TTI
    rank_area = rankdata(-area_N)          # rank 1 = most inundated at the decision time
    k = cfg.topk
    top_tti = set(np.argsort(-tti_urg)[:k])
    top_area = set(np.argsort(-area_N)[:k])
    network_only = sorted(top_tti - top_area, key=lambda i: -tti_urg[i])
    extent_only = sorted(top_area - top_tti, key=lambda i: -area_N[i])

    def describe(i):
        r = cohort_arr[i]
        return {"name": r["name"], "tti_h": r["tti_h"], "area_inund_now": r["area_inund_now"],
                "area_inund_horizon": r["area_inund_horizon"], "node_elev": r["node_elev"],
                "tti_rank": int(rank_tti[i]), "area_now_rank": int(rank_area[i])}

    metrics["network_only_urgent"] = {
        "description": "Top-%d by TTI (soonest to lose road access) but NOT top-%d by decision-time inundation "
                       "-- places a local-flooding snapshot at t=%gh would under-prioritise because their last "
                       "route out is severed upstream before the place itself looks badly flooded." % (k, k, cfg.decision_h),
        "count": len(network_only),
        "places": [describe(i) for i in network_only],
    }
    metrics["extent_only_flooded"] = {
        "description": "Top-%d by decision-time inundation but NOT top-%d by TTI -- locally flooded at t=%gh yet "
                       "they retain a route to safe ground, so an extent-only trigger would over-prioritise them." % (k, k, cfg.decision_h),
        "count": len(extent_only),
        "places": [describe(i) for i in extent_only],
    }

    out = {"config": asdict(cfg), "wall_s": round(time.perf_counter() - t0, 1),
           "metrics": metrics, "table": rows}
    json.dump(out, open(os.path.join(RESULTS, "baseline.json"), "w"), indent=1)

    _figures(cfg, cohort_arr, tti_urg, area_N, label_iso, network_only, extent_only)

    # ---- console report ----
    print("=" * 72)
    print("STUDY 1  TTI vs inundation baselines  (scenario, rate=%.2f m/h, buffer=%dm)" % (cfg.rate, cfg.buffer_m))
    print("=" * 72)
    print("cohort (can ever reach safe ground): %d places | isolated<=%gh: %d | never: %d"
          % (metrics["cohort_n"], cfg.horizon_h, metrics["n_isolated_within_horizon"], metrics["n_never_isolated"]))
    print("\nSpearman(TTI-urgency, baseline):")
    for k2, v in metrics["spearman_tti_urgency_vs"].items():
        print(f"   {k2:<22} rho = {v:+.3f}")
    print("\nTop-%d Jaccard overlap with TTI ranking:" % cfg.topk)
    for k2, v in metrics["topk_jaccard_vs_tti"].items():
        if k2 != "k": print(f"   {k2:<22} J = {v:.3f}")
    print("\nInternal recovery of the scenario isolation label (NOT validation):")
    ir = metrics["internal_recovery_of_isolation_label"]
    print(f"   base rate isolated = {ir['base_rate']:.3f}")
    print(f"   area_inund_horizon AUC = {ir['auc_area_inund_horizon']}  AP = {ir['ap_area_inund_horizon']}")
    print(f"   area_inund_now     AUC = {ir['auc_area_inund_now']}  AP = {ir['ap_area_inund_now']}")
    print("\nDecision-time sweep (inundation extent vs eventual isolation):")
    for s in metrics["decision_time_sweep"]["rows"]:
        print("   t_d=%4gh  water=%4.1fm  mean_inund=%.2f  AUC=%.3f  Spearman=%+.3f"
              % (s["decision_h"], s["water_level_m"], s["mean_inund_fraction"],
                 s["auc_vs_isolation_label"], s["spearman_vs_tti_urgency"]))
    print(f"\nNETWORK-ONLY urgent (top-{cfg.topk} TTI, not top-{cfg.topk} decision-time inundation): {len(network_only)}")
    for d in metrics["network_only_urgent"]["places"][:12]:
        print("   %-24s TTI=%5sh  inund(t_d)=%.2f  elev=%4.1fm" %
              (d["name"][:23], d["tti_h"], d["area_inund_now"], d["node_elev"]))
    print(f"\nEXTENT-ONLY flooded (top-{cfg.topk} decision-time inundation, retain a route out): {len(extent_only)}")
    for d in metrics["extent_only_flooded"]["places"][:8]:
        print("   %-24s TTI=%5sh  inund(t_d)=%.2f" % (d["name"][:23], d["tti_h"], d["area_inund_now"]))
    print("\n-> research/results/baseline.json  + 2 figures")
    return out


def _figures(cfg, cohort, tti_urg, area_H, label_iso, network_only, extent_only):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Fig 1: TTI (hours) vs area inundation at horizon, disagreement highlighted
    tti_h = np.array([ (72.0 if r["tti_h"] is None else r["tti_h"]) for r in cohort ])  # never -> 72 (off top)
    never = np.array([r["tti_h"] is None for r in cohort])
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.scatter(area_H[~never], tti_h[~never], s=14, c="#4C78A8", alpha=0.6, label="isolated within horizon")
    ax.scatter(area_H[never], tti_h[never], s=14, c="#BBBBBB", alpha=0.6, label="never isolated (plotted at 72h)")
    for i in network_only:
        ax.scatter(area_H[i], tti_h[i], s=40, facecolors="none", edgecolors="#E45756", linewidths=1.6)
    ax.axhline(cfg.decision_h, color="#999", ls=":", lw=1)
    ax.set_xlabel("decision-time inundation  (fraction of nearby roads flooded at t_d=%gh)" % cfg.decision_h)
    ax.set_ylabel("time-to-isolation  (hours; lower = more urgent)")
    ax.set_title("TTI vs local inundation (red rings = top-20 TTI missed by inundation)")
    ax.legend(fontsize=8, loc="upper right")
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "fig_tti_vs_inundation.png"), dpi=130)
    plt.close(fig)

    # Fig 2: rank-rank agreement
    from numpy import argsort
    rt = rankdata(-tti_urg); ra = rankdata(-area_H)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(ra, rt, s=12, c="#54A24B", alpha=0.5)
    lim = max(rt.max(), ra.max())
    ax.plot([1, lim], [1, lim], color="#999", ls="--", lw=1)
    ax.set_xlabel("rank by area inundation (1 = most)")
    ax.set_ylabel("rank by TTI urgency (1 = most)")
    ax.set_title("Rank agreement: TTI vs inundation")
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "fig_rank_agreement.png"), dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    run()
