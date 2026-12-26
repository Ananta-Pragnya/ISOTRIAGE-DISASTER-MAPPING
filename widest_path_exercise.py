"""Learning scaffold: build the reverse-time union-find yourself.

Run it:  python widest_path_exercise.py
It replays road failures backwards and should reproduce the TTI values
from isolation_engine.py. Everything is written EXCEPT the one step that
makes the algorithm correct -- the component merge. See TODO(human).
"""
from __future__ import annotations
import math

INF = math.inf


class DSU:
    """Disjoint-set (union-find) that also tracks whether a component
    can reach safe ground."""

    def __init__(self, nodes, safe_nodes):
        self.p = {n: n for n in nodes}                       # parent pointer
        self.safe = {n: (n in safe_nodes) for n in nodes}    # is this ROOT's component safe?

    def find(self, x):
        # path-halving: flattens the tree so future finds are near O(1)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        # Merge the two components. We pick rb to be the new root and hang ra under it.
        self.p[ra] = rb
        # The merged component can reach safe ground if EITHER side could.
        # (We update rb because, after the line above, rb is the root of the merged set.)
        self.safe[rb] = self.safe[rb] or self.safe[ra]


def time_to_isolation(nodes, edges, settlements, safe_nodes):
    """edges: list of (u, v, t_fail). Returns {settlement: TTI hours}."""
    dsu = DSU(nodes, safe_nodes)

    tti, pending = {}, set()
    for s in settlements:
        if s in safe_nodes:
            tti[s] = INF
        else:
            pending.add(s)

    by_time = sorted(edges, key=lambda e: -e[2])   # latest-failing first
    i = 0
    while i < len(by_time) and pending:
        t = by_time[i][2]
        while i < len(by_time) and by_time[i][2] == t:   # add all edges of this t_fail
            dsu.union(by_time[i][0], by_time[i][1])
            i += 1
        for s in [s for s in pending if dsu.safe[dsu.find(s)]]:
            tti[s] = t                                    # first touch == bottleneck == TTI
            pending.discard(s)

    for s in pending:        # never reaches safe ground, even with every road
        tti[s] = 0.0
    return tti


if __name__ == "__main__":
    nodes = ["WardA", "WardB", "WardC", "WardD", "Hospital", "Shelter", "J1"]
    edges = [("WardA", "Hospital", 4), ("WardA", "J1", 1), ("J1", "Shelter", 9),
             ("WardB", "J1", 2), ("WardC", "Shelter", 0), ("WardD", "Hospital", INF)]
    settlements = ["WardA", "WardB", "WardC", "WardD"]
    safe = {"Hospital", "Shelter"}

    expected = {"WardA": 4, "WardB": 2, "WardC": 0.0, "WardD": INF}
    got = time_to_isolation(nodes, edges, settlements, safe)

    print(f"{'ward':<8}{'your TTI':>10}{'expected':>10}   ok?")
    for w in settlements:
        ok = "YES" if got[w] == expected[w] else "NO"
        print(f"{w:<8}{str(got[w]):>10}{str(expected[w]):>10}   {ok}")
    assert got == expected, "not matching yet -- revisit the merge"
    print("\nAll match. You just built a widest-path solver.")
