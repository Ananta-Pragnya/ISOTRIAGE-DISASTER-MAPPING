"""Plain-language sanity checks: 'are we right, and does it answer the right question?'

Three checks, each printed in words:

  CHECK 1  The teaching solver you completed (widest_path_exercise.py) gives the SAME answers
           as the verified engine on 300 random graphs. (This is the "300-graph" check the old
           notes claimed but never actually had in code.)

  CHECK 2  The study rests on two properties. We re-assert them so they can't silently break:
           (a) the ranking does NOT depend on the rise rate (rate only rescales time);
           (b) a flood-extent snapshot predicts eventual isolation BETTER the later you take it
               (AUC goes up with decision time) -- which is exactly why an early snapshot is
               weak and a connectivity view helps early. This is the "right question" check.

Run:  python research/sanity_checks.py
"""
from __future__ import annotations
import math, os, random, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import isolation_engine as ENGINE
import widest_path_exercise as EXERCISE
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
        # trusted engine (uses Edge objects)
        eng = ENGINE.time_to_isolation(nodes, [ENGINE.Edge(u, v, t) for u, v, t in edges], settlements, safe)
        # the completed teaching solver (uses plain tuples)
        exo = EXERCISE.time_to_isolation(nodes, edges, settlements, safe)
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
    print("CHECK 1: teaching solver vs verified engine on 300 random graphs ...")
    n = check1_exercise_matches_engine(300)
    print(f"   PASS -- identical on all {n} graphs. The solver you completed is correct.\n")

    print("CHECK 2a: ranking is the same at rate 0.3 and 0.8 m/h ...")
    same = check2a_rate_invariance()
    print(f"   {'PASS' if same else 'FAIL'} -- rate only rescales time, it never reorders the queue.\n")

    print("CHECK 2b: does a flood map predict isolation better the later it is taken?")
    aucs = check2b_extent_improves_with_time()
    rising = all(aucs[i] <= aucs[i + 1] + 1e-9 for i in range(len(aucs) - 1))
    print(f"   AUC at t_d = 3/6/12/24h: {aucs}")
    print(f"   {'PASS' if rising else 'FAIL'} -- extent is weak early, strong late; the connectivity")
    print("          view is what carries the early-warning signal. (The right question.)\n")

    print("ALL SANITY CHECKS DONE.")
