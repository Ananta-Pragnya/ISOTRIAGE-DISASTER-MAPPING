"""Build the browser data bundle for the Isochrone workstation.

Reads the SAME inputs the research pipeline reads (chennai_real/graph.npz, features.json,
rivers.json, triage*.json, research/results/*.json). Adds one new computation that the
pipeline does not do: a multi-source MAXIMUM-BOTTLENECK Dijkstra run backwards from safe
ground, which yields for every node

    b[v] = max over paths v -> safe ground of ( min edge failure-time on the path )

b[v] is the time-to-isolation by definition, so it CROSS-CHECKS the reverse-time union-find
solver, and its parent pointers reconstruct the LAST ACCESSIBLE ROUTE out of each settlement
plus the single bottleneck edge whose failure severs it.

Output: web/data/*.js, each assigning one global. Plain <script> files, so the workstation
opens from the file system with no server and no network.

Run:  python web/build_data.py
"""
from __future__ import annotations

import base64
import heapq
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from flood_seg.chennai_pipeline import (  # noqa: E402
    COAST_ELEV, RISE_RATE, SAFE_ELEV, adjacency, flood_threshold, nearest_nodes,
)

DATA = "chennai_real"
OUT = os.path.join(HERE, "data")
HORIZON = 48.0

# road classes, ordered: index is what the browser stores per edge
CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary",
           "unclassified", "residential", "service", "link", "other"]


def class_code(name: str) -> int:
    """Collapse the OSM highway tag to one of CLASSES."""
    if name.endswith("_link"):
        return CLASSES.index("link")
    return CLASSES.index(name) if name in CLASSES else CLASSES.index("other")


def b64(arr: np.ndarray) -> str:
    """Pack a typed array as base64 so the browser can rebuild it without parsing numbers."""
    return base64.b64encode(np.ascontiguousarray(arr).tobytes()).decode("ascii")


def quantise(values: np.ndarray, lo: float, hi: float, bits: int = 16) -> np.ndarray:
    """Map values in [lo, hi] onto the unsigned integer range of the given width."""
    top = (1 << bits) - 1
    scaled = (values - lo) / max(hi - lo, 1e-12) * top
    out = np.clip(np.round(scaled), 0, top)
    return out.astype(np.uint16 if bits == 16 else np.uint8)


# --------------------------------------------------------------------------------------
# the new computation: maximum-bottleneck tree rooted at safe ground
# --------------------------------------------------------------------------------------

def bottleneck_tree(n_nodes, eu, ev, tau, safe_mask):
    """Multi-source max-bottleneck Dijkstra from every safe node, over the undirected graph.

    Returns (b, parent, pedge):
      b[v]      widest-path bottleneck from v to safe ground  == time-to-isolation
                (inf if v is itself safe ground, 0.0 if v can never reach safe ground)
      parent[v] next node along that best route (-1 at a safe node or an unreachable one)
      pedge[v]  the edge used to reach parent[v], so the route's failure times are recoverable
    """
    m = len(eu)
    # CSR adjacency: every undirected edge stored in both directions, grouped by source node
    src = np.concatenate([eu, ev])
    dst = np.concatenate([ev, eu])
    eid = np.concatenate([np.arange(m), np.arange(m)])
    order = np.argsort(src, kind="stable")
    dst_s, eid_s = dst[order].tolist(), eid[order].tolist()
    indptr = np.searchsorted(src[order], np.arange(n_nodes + 1)).tolist()

    tau_l = tau.tolist()
    b = [0.0] * n_nodes
    parent = [-1] * n_nodes
    pedge = [-1] * n_nodes
    done = bytearray(n_nodes)

    pq = []
    for s in np.where(safe_mask)[0].tolist():
        b[s] = float("inf")
        pq.append((float("-inf"), s))          # negated: heapq is a min-heap
    heapq.heapify(pq)

    while pq:
        neg, u = heapq.heappop(pq)
        if done[u]:
            continue
        done[u] = 1
        bu = -neg
        for k in range(indptr[u], indptr[u + 1]):
            v = dst_s[k]
            if done[v]:
                continue
            t = tau_l[eid_s[k]]
            cand = bu if bu < t else t          # min(bottleneck so far, this edge)
            if cand > b[v]:
                b[v] = cand
                parent[v] = u
                pedge[v] = eid_s[k]
                heapq.heappush(pq, (-cand, v))
    return b, parent, pedge


def walk_route(start, parent, pedge, tau, limit=4000):
    """Follow parent pointers from a settlement to safe ground. Returns (node list, edge list)."""
    nodes, edges, v, guard = [start], [], start, 0
    while parent[v] != -1 and guard < limit:
        edges.append(pedge[v])
        v = parent[v]
        nodes.append(v)
        guard += 1
    return nodes, edges


def route_length_m(points):
    """Ground length of a lat/lon polyline, by the equirectangular approximation.
    Fine over a few kilometres at Chennai's latitude."""
    total = 0.0
    for (a_lat, a_lon), (b_lat, b_lon) in zip(points, points[1:]):
        mid = np.radians((a_lat + b_lat) / 2)
        dx = np.radians(b_lon - a_lon) * np.cos(mid)
        dy = np.radians(b_lat - a_lat)
        total += 6378137.0 * float(np.hypot(dx, dy))
    return total


def simplify(points, eps=2.5e-5):
    """Ramer-Douglas-Peucker, iterative. points is a list of (lat, lon). eps is in degrees."""
    if len(points) < 3:
        return list(range(len(points)))
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, z = stack.pop()
        if z <= a + 1:
            continue
        ax, ay = points[a]
        zx, zy = points[z]
        dx, dy = zx - ax, zy - ay
        norm = (dx * dx + dy * dy) ** 0.5
        worst, worst_i = -1.0, -1
        for i in range(a + 1, z):
            px, py = points[i]
            if norm < 1e-12:
                d = ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            else:
                d = abs(dy * (px - ax) - dx * (py - ay)) / norm
            if d > worst:
                worst, worst_i = d, i
        if worst > eps:
            keep[worst_i] = True
            stack.append((a, worst_i))
            stack.append((worst_i, z))
    return [i for i, k in enumerate(keep) if k]


def write_js(filename, global_name, payload):
    path = os.path.join(OUT, filename)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"window.{global_name} = ")
        json.dump(payload, fh, separators=(",", ":"), allow_nan=False)
        fh.write(";\n")
    return os.path.getsize(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    sizes = {}

    print("loading graph ...")
    g = np.load(f"{DATA}/graph.npz", allow_pickle=True)
    coords = g["coords"].astype(np.float64)
    elev = np.nan_to_num(g["elev"], nan=0.0).astype(np.float64)
    edges = g["edges"]
    eu = edges[:, 0].astype(np.int64)
    ev = edges[:, 1].astype(np.int64)
    cls = np.array([class_code(c) for c in g["edge_class"].tolist()], dtype=np.uint8)
    n, m = coords.shape[0], len(eu)
    print(f"  nodes={n} edges={m}")

    feats = json.load(open(f"{DATA}/features.json", encoding="utf-8"))
    rivers = json.load(open(f"{DATA}/rivers.json", encoding="utf-8"))

    # ---- modelled flood scenario: spill-fill water arrival level, then edge failure times ----
    print("spill-fill flood model ...")
    adj = adjacency(n, edges)
    river_pts = [p for line in rivers for p in line]
    sources = sorted(set(nearest_nodes(coords, river_pts)) |
                     set(np.where(elev <= COAST_ELEV)[0].tolist()))
    f = flood_threshold(elev, adj, sources, None)          # terrain-only = the modelled scenario
    tau = np.maximum(f[eu], f[ev])
    tau = np.where(np.isfinite(tau), tau / RISE_RATE, np.inf)
    print(f"  flood sources={len(sources)}  finite-tau edges={int(np.isfinite(tau).sum())}")

    safe_mask = elev >= SAFE_ELEV
    print(f"  safe-ground nodes (elev >= {SAFE_ELEV} m): {int(safe_mask.sum())}")

    # ---- the new pass: widest-path tree back to safe ground ----
    print("maximum-bottleneck tree ...")
    b, parent, pedge = bottleneck_tree(n, eu, ev, tau, safe_mask)

    # ---- settlements, from the terrain (modelled) triage run ----
    triage = json.load(open(f"{DATA}/triage.terrain.json", encoding="utf-8"))
    observed_run = json.load(open(f"{DATA}/triage.json", encoding="utf-8"))
    places = feats["places"]
    snap = nearest_nodes(coords, [(p["lat"], p["lon"]) for p in places])
    # triage["all"] is built by iterating features["places"] in order, so align by INDEX.
    # Name is not a key: Chennai has repeated place names (two "Ram Nagar", etc).
    assert len(triage["all"]) == len(places), "triage rows and places are out of step"
    for i, p in enumerate(places):
        assert triage["all"][i]["name"] == p["name"], f"row {i} does not line up with its place"

    lat_lo, lat_hi = float(coords[:, 0].min()), float(coords[:, 0].max())
    lon_lo, lon_hi = float(coords[:, 1].min()), float(coords[:, 1].max())

    rows, routes, agree, disagree = [], [], 0, []
    for i, p in enumerate(places):
        q = snap[i]
        rec = triage["all"][i]
        bq = b[q]

        # cross-check the widest-path bottleneck against the union-find solver
        uf = rec.get("base_tti")
        if uf is None:
            matched = not np.isfinite(bq) or bq == 0.0
        else:
            matched = np.isfinite(bq) and abs(bq - uf) <= 0.051
        if matched:
            agree += 1
        else:
            disagree.append({"name": p["name"],
                             "widest": (round(float(bq), 2) if np.isfinite(bq) else None),
                             "union_find": uf,
                             "elev": rec.get("node_elev"),
                             "status": rec.get("status")})

        route_idx = -1
        route_m = None
        route_n = None
        bneck = None
        if parent[q] != -1:
            nodes, redges = walk_route(q, parent, pedge, tau)
            pts = [(float(coords[v, 0]), float(coords[v, 1])) for v in nodes]
            route_n = len(pts)
            route_m = round(route_length_m(pts))
            kept = simplify(pts)
            if len(kept) >= 2:
                flat = np.empty(len(kept) * 2, dtype=np.uint16)
                flat[0::2] = quantise(np.array([pts[k][0] for k in kept]), lat_lo, lat_hi)
                flat[1::2] = quantise(np.array([pts[k][1] for k in kept]), lon_lo, lon_hi)
                route_idx = len(routes)
                routes.append(b64(flat))
            if redges:
                worst = min(redges, key=lambda e: tau[e])
                if np.isfinite(tau[worst]):
                    mid_lat = float((coords[eu[worst], 0] + coords[ev[worst], 0]) / 2)
                    mid_lon = float((coords[eu[worst], 1] + coords[ev[worst], 1]) / 2)
                    bneck = {"lat": round(mid_lat, 5), "lon": round(mid_lon, 5),
                             "tau": round(float(tau[worst]), 2),
                             "cls": CLASSES[int(cls[worst])]}

        rows.append({
            "name": p["name"],
            "lat": round(p["lat"], 5), "lon": round(p["lon"], 5),
            "kind": p["place"],
            "pop": rec.get("pop"),
            "elev": rec.get("node_elev"),
            "tti": rec.get("tti_h"), "p10": rec.get("tti_p10"), "p90": rec.get("tti_p90"),
            "base": rec.get("base_tti"),
            "p_iso": rec.get("p_isolated"), "conf": rec.get("confidence"),
            "score": rec.get("score"), "action": rec.get("action"),
            "status": rec.get("status"),
            "widest": (round(float(bq), 2) if np.isfinite(bq) else None),
            "route": route_idx, "route_m": route_m, "route_n": route_n, "bneck": bneck,
        })

    print(f"  widest-path vs union-find: {agree}/{len(places)} settlements agree")
    for d in disagree:
        print(f"    MISMATCH {d['name'][:28]:30s} widest={d['widest']}  union_find={d['union_find']}"
              f"  elev={d['elev']}  status={d['status']}")

    # ---- network arrays ----
    print("packing network ...")
    xy = np.empty(n * 2, dtype=np.uint16)
    xy[0::2] = quantise(coords[:, 0], lat_lo, lat_hi)
    xy[1::2] = quantise(coords[:, 1], lon_lo, lon_hi)

    e_lo, e_hi = float(elev.min()), float(elev.max())
    elev_q = quantise(elev, e_lo, e_hi, bits=8)

    ei = np.empty(m * 2, dtype=np.uint32)
    ei[0::2] = eu
    ei[1::2] = ev

    # tau in centi-hours; 65535 marks "never fails inside any horizon we model"
    tau_q = np.where(np.isfinite(tau), np.clip(tau * 100.0, 0, 65534), 65535).astype(np.uint16)

    sizes["network.js"] = write_js("network.js", "ISO_NETWORK", {
        "bbox": [lat_lo, lon_lo, lat_hi, lon_hi],
        "n": int(n), "m": int(m),
        "xy": b64(xy),
        "elev": b64(elev_q), "elev_lo": round(e_lo, 2), "elev_hi": round(e_hi, 2),
        "e": b64(ei),
        "tau": b64(tau_q),
        "cls": b64(cls),
        "classes": CLASSES,
        "safe_elev": SAFE_ELEV,
        "rate": RISE_RATE,
    })

    sizes["settlements.js"] = write_js("settlements.js", "ISO_SETTLEMENTS", {
        "bbox": [lat_lo, lon_lo, lat_hi, lon_hi],
        "places": rows,
        "routes": routes,
        "crosscheck": {"agree": agree, "total": len(places), "disagree": disagree[:20]},
    })

    # ---- context: everything that is measured, plus the clearly-labelled stand-in raster ----
    sizes["context.js"] = write_js("context.js", "ISO_CONTEXT", {
        "hospitals": [{"lat": round(h["lat"], 5), "lon": round(h["lon"], 5)}
                      for h in feats["hospitals"]],
        "shelters": [{"name": s["name"], "lat": round(s["lat"], 5), "lon": round(s["lon"], 5)}
                     for s in feats["shelters"]],
        "rivers": [[[round(a, 5), round(o, 5)] for a, o in line] for line in rivers],
        "standin_wet": observed_run["observed"].get("road_points", []),
        "timeline": triage["timeline"],
        "config": {k: triage[k] for k in
                   ("rate_m_per_h", "safe_elev_m", "mc_samples", "dem_sigma_m",
                    "rate_range", "horizon_h", "n_nodes", "n_edges", "n_flood_sources",
                    "wards_total", "wards_go", "wards_verify", "wards_no_road_to_safe")},
        "observed_variant": {
            "source": observed_run["observed"].get("source"),
            "nodes_wet": observed_run["observed"].get("nodes_wet"),
            "node_frac": observed_run["observed"].get("node_frac"),
            "wards_go": observed_run["wards_go"],
            "wards_verify": observed_run["wards_verify"],
        },
    })

    # ---- analysis: baseline + sensitivity, passed through unchanged ----
    baseline = json.load(open("research/results/baseline.json", encoding="utf-8"))
    sensitivity = json.load(open("research/results/sensitivity.json", encoding="utf-8"))
    keep_cols = ("name", "tti_h", "node_elev", "area_inund_now", "area_inund_horizon",
                 "never_isolated", "connected_ever", "dist_hospital_m")
    table = [{k: r[k] for k in keep_cols if k in r} for r in baseline["table"]]

    sizes["analysis.js"] = write_js("analysis.js", "ISO_ANALYSIS", {
        "baseline": {"config": baseline["config"], "metrics": baseline["metrics"],
                     "wall_s": baseline["wall_s"], "table": table},
        "sensitivity": sensitivity,
    })

    print("\nwrote:")
    for name, size in sizes.items():
        print(f"  data/{name:18s}{size/1024:8.0f} KB")
    print(f"  {'total':18s}  {sum(sizes.values())/1024/1024:6.2f} MB")


if __name__ == "__main__":
    main()
