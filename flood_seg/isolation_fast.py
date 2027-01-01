"""Time-to-isolation on the full city graph.

Reverse-time union-find over numpy arrays with a super-sink, for repeated calls
inside the Monte Carlo loop. Equivalent to isolation_engine.time_to_isolation.
"""
import numpy as np

INF = np.inf


def tti_fast(n_nodes, eu, ev, et, safe_mask, query_nodes):
    """TTI per query node, as {node: hours}.

    eu, ev, et: per-edge endpoint and failure-time arrays. safe_mask: bool[n_nodes].
    0.0 = isolated from the start, inf = never isolated.

    et may contain inf (an edge that never fails) but not NaN: the tie-grouping
    below compares failure times with ==, and NaN == NaN is False, so a NaN would
    stall the sweep forever instead of raising.
    """
    et = np.asarray(et, dtype=float)
    if np.isnan(et).any():
        raise ValueError(
            "et contains NaN at edge(s) %s; failure times must be real or inf"
            % np.flatnonzero(np.isnan(et))[:5].tolist())

    SINK = n_nodes
    parent = np.arange(n_nodes + 1)

    def find(x):
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for s in np.where(safe_mask)[0]:
        union(int(s), SINK)

    order = np.argsort(-et, kind="stable")   # latest-failing edges first
    q = {int(x) for x in query_nodes}
    tti = {x: 0.0 for x in q}
    for x in list(q):
        if find(x) == find(SINK):
            tti[x] = INF; q.discard(x)

    i = 0
    m = len(order)
    while i < m and q:
        t = et[order[i]]
        j = i
        while j < m and et[order[j]] == t:
            e = order[j]; union(int(eu[e]), int(ev[e])); j += 1
        rs = find(SINK)
        for x in list(q):
            if find(x) == rs:
                tti[x] = float(t); q.discard(x)
        i = j
    return tti


if __name__ == "__main__":
    import itertools, random
    import isolation_engine as IE
    random.seed(0)
    for _ in range(200):
        n = random.randint(3, 8)
        E = [(a, b, random.choice([0.0, 1, 2, 3, 5, IE.INF])) for a, b in itertools.combinations(range(n), 2) if random.random() < .45]
        safe = np.zeros(n, bool); safe[0] = True
        eu = np.array([e[0] for e in E]); ev = np.array([e[1] for e in E]); et = np.array([e[2] for e in E], float)
        q = list(range(1, n))
        fast = tti_fast(n, eu, ev, et, safe, q)
        ref = IE.time_to_isolation([f"n{i}" for i in range(n)] + ["S"],
                                   [IE.Edge(f"n{a}", f"n{b}", t) for a, b, t in E] + [IE.Edge("n0", "S", IE.INF)],
                                   [f"n{i}" for i in q], {"S"})
        for i in q:
            assert fast[i] == ref[f"n{i}"], (E, i, fast[i], ref[f"n{i}"])
    print("tti_fast matches reference engine on 200 random graphs")
