"""Sanity checks on the solver and on the study's two load-bearing properties.

    1  widest_path_reference.py agrees with isolation_engine on 300 random
       graphs.
    2a The ranking is independent of the rise rate, which only rescales time.
    2b A flood-extent snapshot predicts eventual isolation better the later it
       is taken, so an early snapshot is weak and the connectivity view carries
       the early signal.

    python research/sanity_checks.py
"""
from __future__ import annotations
import math, os, random, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import isolation_engine as ENGINE
import widest_path_reference as REFERENCE
from flood_seg import chennai_pipeline as P
from research.baseline import auc_mann_whitney


def check1_exercise_matches_engine(n_graphs=300, seed=0):
    """Does the solver the student completed agree with the trusted engine?"""
    rng = random.Random(seed)
    weights = [0.0, 1, 2, 3, 5, math.inf]
    for _ in range(n_graphs):
        n = rng.randint(3, 8)
        nodes = [f"n{i}" for i in range(n)]
        edges = [(f"n{a}", f"n{b}", rng.choice(weights))
                 for a in range(n) for b in range(a + 1, n) if rng.random() < 0.45]
        safe = {nodes[0]}
        settlements = nodes[1:]
        # reference engine, Edge objects
        eng = ENGINE.time_to_isolation(nodes, [ENGINE.Edge(u, v, t) for u, v, t in edges], settlements, safe)
        # tuple implementation
        exo = REFERENCE.time_to_isolation(nodes, edges, settlements, safe)
        for s in settlements:
            a, b = eng[s], exo[s]
            ok = (a == b) or (math.isinf(a) and math.isinf(b))
            assert ok, f"mismatch on {s}: engine={a} exercise={b} edges={edges}"
    return n_graphs


def check2a_rate_invariance():
    """Changing the rise rate must not change the ranking (it only rescales time)."""
    c = P.build_static()
    def order(rate):
        tti, _ = P.solve(c, c.elev0, rate, 12.0)
        items = sorted(c.query, key=lambda q: (math.isinf(tti[q]), tti[q]))
        return items
    o1, o2 = order(0.3), order(0.8)
    return o1 == o2


def check2b_extent_improves_with_time():
    """A flood map predicts eventual isolation better the later it is taken (AUC rises)."""
    from scipy.spatial import cKDTree
    c = P.build_static()
    f = P.flood_threshold(c.elev0, c.adj, c.sources)
    et = np.where(np.isfinite(np.maximum(f[c.eu], f[c.ev])),
                  np.maximum(f[c.eu], f[c.ev]) / 0.5, np.inf)
    tti = P.tti_fast(c.n, c.eu, c.ev, et, c.elev0 >= 12.0, c.query)
    # buffers in local metres
    lat0 = float(np.median(c.coords[:, 0])); R = 6371000.0
    x = np.radians(c.coords[:, 1] - np.median(c.coords[:, 1])) * R * math.cos(math.radians(lat0))
    y = np.radians(c.coords[:, 0] - lat0) * R
    tree = cKDTree(np.column_stack([x, y]))
    bufs = [np.array(tree.query_ball_point([x[c.snap[i]], y[c.snap[i]]], 500.0), int)
            for i in range(len(c.places))]
    label = np.array([1 if math.isfinite(tti[c.snap[i]]) and tti[c.snap[i]] <= 48 else 0
                      for i in range(len(c.places))])
    aucs = []
    for td in [3.0, 6.0, 12.0, 24.0]:
        flooded = f <= 0.5 * td
        area = np.array([float(flooded[b].mean()) if b.size else 0.0 for b in bufs])
        aucs.append(round(auc_mann_whitney(area, label), 3))
    return aucs


if __name__ == "__main__":
    print("[1] widest_path_reference vs isolation_engine, 300 random graphs ...")
    n = check1_exercise_matches_engine(300)
    print(f"   PASS: identical on all {n} graphs.\n")

    print("[2a] ranking at rate 0.3 vs 0.8 m/h ...")
    same = check2a_rate_invariance()
    print(f"   {'PASS' if same else 'FAIL'}: rate only rescales time, it never reorders the queue.\n")

    print("[2b] flood-extent skill against decision time ...")
    aucs = check2b_extent_improves_with_time()
    rising = all(aucs[i] <= aucs[i + 1] + 1e-9 for i in range(len(aucs) - 1))
    print(f"   AUC at t_d = 3/6/12/24h: {aucs}")
    print(f"   {'PASS' if rising else 'FAIL'}: extent is weak early, strong late; the connectivity")
    print("          view carries the early signal.\n")

    print("ALL SANITY CHECKS DONE.")
