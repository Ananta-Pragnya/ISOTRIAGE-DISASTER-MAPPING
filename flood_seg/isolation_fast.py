"""Fast integer time-to-isolation for the full city graph (used by Monte-Carlo in W6).

Same reverse-time union-find as isolation_engine.time_to_isolation, but on int arrays with a
super-sink, so it can be called dozens of times without building 140k namedtuple edges each time.
"""
import numpy as np

INF = np.inf


def tti_fast(n_nodes, eu, ev, et, safe_mask, query_nodes):
    """eu,ev,et: int/float arrays per edge. safe_mask: bool[n]. Returns tti array for query_nodes.
    TTI = water level (hours*rate already folded into et) at which the ward loses all paths to safe ground.
    0.0 = isolated/disconnected from the start; inf = never isolated."""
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

    # wire safe nodes to the sink first (they are permanent connections)
    for s in np.where(safe_mask)[0]:
        union(int(s), SINK)

    order = np.argsort(-et, kind="stable")           # add latest-failing edges first
    q = {int(x) for x in query_nodes}
    tti = {x: 0.0 for x in q}                         # default: isolated from the start
    for x in list(q):                                 # a ward on safe ground is never isolated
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
    # parity check vs the reference engine on random graphs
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
