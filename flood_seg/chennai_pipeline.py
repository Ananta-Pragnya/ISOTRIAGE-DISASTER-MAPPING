"""W4+W5+W6+W9 end-to-end on the REAL Chennai graph (no Earth Engine).

W4 exposure: real OSM roads + population + hospitals/shelters + AWS-DEM elevation.
W5 isolation: min-max flood-arrival level per node -> edge drown times -> time-to-isolation.
W6 uncertainty: Monte-Carlo over DEM error (+/- sigma) and rise-rate -> per-ward TTI interval,
   probability-of-isolation, calibrated confidence, and 'go' vs 'verify' routing.
W9 forecast: forward-time inundation + isolation timeline (the map scrubs forward in hours).
"""
from __future__ import annotations
import collections, heapq, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from isolation_engine import urgency, INF
from flood_seg.isolation_fast import tti_fast

SAFE_ELEV = 12.0; RISE_RATE = 0.5; COAST_ELEV = 0.5; DATA = "chennai_real"
POP_BY_TYPE = {"suburb": 40000, "neighbourhood": 12000, "quarter": 8000, "town": 60000, "village": 5000}


def load():
    d = np.load(f"{DATA}/graph.npz", allow_pickle=True)
    feats = json.load(open(f"{DATA}/features.json", encoding="utf-8"))
    rivers = json.load(open(f"{DATA}/rivers.json", encoding="utf-8"))
    return d, feats, rivers


def adjacency(n, edges):
    adj = [[] for _ in range(n)]
    for (u, v, L) in edges:
        u, v = int(u), int(v); adj[u].append(v); adj[v].append(u)
    return adj


def nearest_nodes(coords, pts):
    out = []
    for lat, lon in pts:
        out.append(int(((coords[:, 0] - lat) ** 2 + (coords[:, 1] - lon) ** 2).argmin()))
    return out


def flood_threshold(elev, adj, source_nodes, observed_wet=None):
    """Min-max water-arrival level per node (Dijkstra on max elevation from sources).
    observed_wet nodes are seeded at level 0 (flooded NOW, from SAR), regardless of elevation."""
    f = np.full(len(elev), INF)
    pq = []
    for s in source_nodes:
        lvl = max(float(elev[s]), 0.0)
        if lvl < f[s]:
            f[s] = lvl; heapq.heappush(pq, (lvl, s))
    if observed_wet is not None:
        for s in observed_wet:
            if 0.0 < f[s]:
                f[s] = 0.0; heapq.heappush(pq, (0.0, s))
    while pq:
        lvl, u = heapq.heappop(pq)
        if lvl > f[u]:
            continue
        for v in adj[u]:
            nl = lvl if elev[v] <= lvl else float(elev[v])
            if nl < f[v]:
                f[v] = nl; heapq.heappush(pq, (nl, v))
    return f


class Ctx:
    pass


def build_static():
    d, feats, rivers = load()
    c = Ctx()
    c.coords = d["coords"]; c.elev0 = np.nan_to_num(d["elev"], nan=0.0)
    c.edges = d["edges"]; c.n = c.coords.shape[0]
    c.eu = c.edges[:, 0].astype(np.int64); c.ev = c.edges[:, 1].astype(np.int64)
    c.adj = adjacency(c.n, c.edges)
    river_pts = [p for ln in rivers for p in ln]
    c.sources = sorted(set(nearest_nodes(c.coords, river_pts)) | set(np.where(c.elev0 <= COAST_ELEV)[0].tolist()))
    c.places = feats["places"]; c.feats = feats
    c.snap = nearest_nodes(c.coords, [(p["lat"], p["lon"]) for p in c.places])
    c.query = sorted(set(c.snap))
    return c


def solve(c, elev, rate, safe_elev, observed_wet=None):
    """Return (tti per query node dict, flood-threshold f)."""
    f = flood_threshold(elev, c.adj, c.sources, observed_wet)
    et = np.maximum(f[c.eu], f[c.ev])
    et = np.where(np.isfinite(et), et / rate, INF)
    safe_mask = elev >= safe_elev
    tti = tti_fast(c.n, c.eu, c.ev, et, safe_mask, c.query)
    return tti, f


def access(elevn, safe_elev):
    return 1.0 + max(0.0, (safe_elev - elevn)) / safe_elev


def run(rate=RISE_RATE, safe_elev=SAFE_ELEV, mc=30, dem_sigma=1.5,
        rate_lo=0.3, rate_hi=0.8, horizon=48, seed=0, observed=None):
    c = build_static()
    obs_wet = None; obs_info = {"enabled": False}
    if observed:
        from flood_seg.observed import sample_observed
        import os as _os
        op, om, osig = sample_observed(observed, c.coords.tolist())
        obs_wet = np.where(om)[0]
        step = max(1, len(obs_wet) // 4000)
        obs_info = {"enabled": True, "source": _os.path.basename(observed),
                    "nodes_wet": int(om.sum()), "node_frac": round(float(om.mean()), 3),
                    "road_points": [[round(float(c.coords[i, 0]), 5), round(float(c.coords[i, 1]), 5)]
                                    for i in obs_wet[::step]]}
        c.obs_mask_place = om[c.snap]
    base_tti, f0 = solve(c, c.elev0, rate, safe_elev, obs_wet)   # headline deterministic solve

    # W6 Monte-Carlo: perturb elevation (DEM error) and rise-rate
    rng = np.random.default_rng(seed)
    samples = {q: [] for q in c.query}
    for k in range(mc):
        e = c.elev0 + rng.normal(0, dem_sigma, c.n).astype(np.float32)
        r = float(rng.uniform(rate_lo, rate_hi))
        tti_k, _ = solve(c, e, r, safe_elev, obs_wet)
        for q in c.query:
            samples[q].append(tti_k[q])

    # reachability: with all edges present, can the ward ever reach safe ground?
    sink = c.n
    seen = set([sink]); dq = collections.deque([sink])
    alladj = collections.defaultdict(list)
    for u, v in zip(c.eu, c.ev):
        alladj[int(u)].append(int(v)); alladj[int(v)].append(int(u))
    for s in np.where(c.elev0 >= safe_elev)[0]:
        alladj[int(s)].append(sink); alladj[sink].append(int(s))
    while dq:
        x = dq.popleft()
        for y in alladj[x]:
            if y not in seen:
                seen.add(y); dq.append(y)

    rows = []
    for i, p in enumerate(c.places):
        q = c.snap[i]
        pop = p["population"] or POP_BY_TYPE.get(p["place"], 10000)
        if pop > 300000:
            pop = POP_BY_TYPE.get(p["place"], 10000)
        connected = q in seen
        arr = np.array(samples[q], float)
        in_win = arr <= horizon
        p_iso = float(in_win.mean())                       # prob isolated within forecast window
        fin = arr[np.isfinite(arr) & in_win]
        med = float(np.median(fin)) if fin.size else None
        p10 = float(np.percentile(fin, 10)) if fin.size else None
        p90 = float(np.percentile(fin, 90)) if fin.size else None
        conf = round(2 * max(p_iso, 1 - p_iso) - 1, 3)     # agreement across MC: 0 at p=.5, 1 at p=0/1
        row = {"name": p["name"], "lat": p["lat"], "lon": p["lon"], "place": p["place"],
               "pop": int(pop), "node_elev": round(float(c.elev0[q]), 1),
               "tti_h": (round(med, 1) if med is not None else None),
               "tti_p10": (round(p10, 1) if p10 is not None else None),
               "tti_p90": (round(p90, 1) if p90 is not None else None),
               "p_isolated": round(p_iso, 2), "confidence": conf,
               "base_tti": (round(float(base_tti[q]), 1) if np.isfinite(base_tti[q]) else None),
               "observed_wet": bool(obs_info["enabled"] and c.obs_mask_place[i]),
               "status": "no_road_to_safe" if not connected else "ok"}
        if not connected or med is None or p_iso < 0.5:
            row["score"] = 0.0
            row["action"] = "n/a" if (not connected or p_iso < 0.25) else "verify"
        else:
            row["score"] = round(pop * urgency(med) * access(row["node_elev"], safe_elev) / max(conf, 0.15), 0)
            row["action"] = "go" if conf >= 0.5 else "verify"
        rows.append(row)

    go = sorted([r for r in rows if r["action"] == "go"], key=lambda r: -r["score"])
    verify = sorted([r for r in rows if r["action"] == "verify"], key=lambda r: -r["score"])

    # W9 forecast timeline (derived from base solve): wards isolated + people + flooded area by hour
    timeline = []
    base_med = {r["name"]: r["tti_h"] for r in rows}
    for h in range(1, horizon + 1):
        iso = [r for r in rows if r["tti_h"] is not None and r["tti_h"] <= h and r["status"] == "ok"]
        timeline.append({"h": h, "wards_isolated": len(iso),
                         "people": int(sum(r["pop"] for r in iso)),
                         "flooded_node_frac": round(float((f0 <= rate * h).mean()), 3)})

    out = {"rate_m_per_h": rate, "safe_elev_m": safe_elev, "mc_samples": mc, "dem_sigma_m": dem_sigma,
           "rate_range": [rate_lo, rate_hi], "horizon_h": horizon,
           "n_nodes": c.n, "n_edges": len(c.edges), "n_flood_sources": len(c.sources),
           "wards_total": len(rows), "wards_go": len(go), "wards_verify": len(verify),
           "wards_no_road_to_safe": sum(r["status"] == "no_road_to_safe" for r in rows),
           "observed": obs_info,
           "ranked": go, "verify_queue": verify, "all": rows, "timeline": timeline,
           "hospitals": c.feats["hospitals"], "shelters": c.feats["shelters"]}
    json.dump(out, open(f"{DATA}/triage.json", "w"), indent=1)

    print(f"nodes={c.n} edges={len(c.edges)} MC={mc} (DEM±{dem_sigma}m, rate {rate_lo}-{rate_hi} m/h)")
    print(f"wards: {len(rows)} total | {len(go)} GO (confident) | {len(verify)} VERIFY (uncertain) | "
          f"{out['wards_no_road_to_safe']} no road to safe")
    if obs_info["enabled"]:
        print(f"OBSERVED flood seeded from {obs_info['source']}: {obs_info['nodes_wet']} wet road nodes "
              f"({obs_info['node_frac']*100:.0f}%) -> wards flooded now have TTI 0")
    print("\nTOP 12 GO (median TTI [p10-p90], confidence):")
    print(f"  {'#':<3}{'ward':<24}{'TTI':>6}{'[p10-p90]':>14}{'conf':>6}{'pop':>8}{'score':>10}")
    for i, r in enumerate(go[:12], 1):
        iv = f"[{r['tti_p10']}-{r['tti_p90']}]"
        print(f"  {i:<3}{r['name'][:23]:<24}{r['tti_h']:>6.1f}{iv:>14}{r['confidence']:>6.2f}{r['pop']:>8}{r['score']:>10.0f}")
    if verify:
        print(f"\nVERIFY queue (low MC agreement -> send drone/human): {len(verify)} wards, e.g. "
              + ", ".join(r["name"][:18] for r in verify[:6]))
    print("\nForecast (people who lose road access by hour):")
    for h in (6, 12, 24, 48):
        t = timeline[h - 1]; print(f"  t+{h:>2}h: {t['wards_isolated']:>3} wards, {t['people']:>7,} people, "
                                    f"{t['flooded_node_frac']*100:>4.0f}% roads under water")
    return out


if __name__ == "__main__":
    run()
