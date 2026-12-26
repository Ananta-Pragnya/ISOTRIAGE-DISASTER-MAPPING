"""Isochrone W5 prototype: time-dependent road graph -> time-to-isolation (TTI).

Reverse-time union-find: instead of deleting edges as they fail and re-running
reachability each time, we replay the failures backwards, *adding* edges, and
watch when each settlement first joins a safe component. Cost ~ O(E log E)
for the sort plus near-linear unions, versus O(F * E log V) for the naive sweep.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

INF = math.inf


@dataclass(frozen=True)
class Edge:
    u: str
    v: str
    t_fail: float  # hours after t_obs at which the road becomes impassable (0 = already failed)


class _DSU:
    def __init__(self, nodes):
        self.p = {n: n for n in nodes}
        self.safe = {n: False for n in nodes}  # does the component contain a safe node?

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb
            self.safe[rb] = self.safe[rb] or self.safe[ra]


def time_to_isolation(nodes, edges, settlements, safe_nodes):
    """Return {settlement: TTI hours}. 0 = already cut off, inf = never cut off.

    TTI(s) = max over paths s->safe of (min t_fail along the path): the moment
    the *best* path's weakest road drowns (a widest-path / bottleneck value).
    Adding edges in descending t_fail, the first edge whose addition joins s
    to a safe component has t_fail == TTI(s).
    """
    dsu = _DSU(nodes)
    for s in safe_nodes:
        dsu.safe[s] = True

    tti = {}
    pending = set()
    for s in settlements:
        if s in safe_nodes:
            tti[s] = INF
        else:
            pending.add(s)

    by_time = sorted(edges, key=lambda e: -e.t_fail)
    i = 0
    while i < len(by_time) and pending:
        t = by_time[i].t_fail
        while i < len(by_time) and by_time[i].t_fail == t:
            dsu.union(by_time[i].u, by_time[i].v)
            i += 1
        for s in [s for s in pending if dsu.safe[dsu.find(s)]]:
            tti[s] = t
            pending.discard(s)

    for s in pending:  # never reaches a safe node, even with every edge
        tti[s] = 0.0
    return tti


URGENCY_TAU_H = 6.0  # hours: mobilisation time scale; TTI == tau halves urgency


def urgency(tti_hours: float) -> float:
    """Hyperbolic decay 1 / (1 + TTI/tau): 1.0 when already cut off, ->0 as TTI->inf.

    Non-negative, monotonically decreasing, defined at 0 and math.inf.
    """
    if math.isinf(tti_hours):
        return 0.0
    return 1.0 / (1.0 + max(tti_hours, 0.0) / URGENCY_TAU_H)


def triage_score(pop_exposed, tti_hours, access_difficulty, confidence):
    """triage_score = population x urgency(TTI) x access_difficulty / confidence."""
    return pop_exposed * urgency(tti_hours) * access_difficulty / max(confidence, 1e-6)


def rank_queue(rows, c_star=0.6):
    """rows: dicts with settlement, pop, tti, access, confidence -> ranked queue.

    Confident rows (confidence >= c_star) are 'go' and ranked by score; the rest
    are 'verify' (drone / human check) and listed after, still flagged.
    """
    out = []
    for r in rows:
        score = triage_score(r["pop"], r["tti"], r["access"], r["confidence"])
        out.append({**r, "score": score,
                    "action": "go" if r["confidence"] >= c_star else "verify"})
    out.sort(key=lambda r: (r["action"] != "go", -r["score"]))
    return out


if __name__ == "__main__":
    nodes = ["WardA", "WardB", "WardC", "WardD", "Hospital", "Shelter", "J1"]
    edges = [Edge("WardA", "Hospital", 4), Edge("WardA", "J1", 1), Edge("J1", "Shelter", 9),
             Edge("WardB", "J1", 2), Edge("WardC", "Shelter", 0), Edge("WardD", "Hospital", INF)]
    tti = time_to_isolation(nodes, edges, ["WardA", "WardB", "WardC", "WardD"], {"Hospital", "Shelter"})
    meta = {"WardA": (1900, 1.2, 0.9), "WardB": (800, 1.5, 0.4),
            "WardC": (1200, 1.0, 0.8), "WardD": (3000, 1.0, 0.9)}
    rows = [dict(settlement=w, pop=meta[w][0], tti=tti[w], access=meta[w][1], confidence=meta[w][2])
            for w in tti]
    print(f"{'rank':<5}{'ward':<8}{'TTI(h)':>7}{'pop':>6}{'conf':>6}{'score':>9}  action")
    for i, r in enumerate(rank_queue(rows), 1):
        print(f"{i:<5}{r['settlement']:<8}{r['tti']:>7}{r['pop']:>6}{r['confidence']:>6}{r['score']:>9.0f}  {r['action']}")
