"""Independent verification of the time-to-isolation (TTI) solvers.

Isochrone computes TTI with a REVERSE-TIME union-find (isolation_engine.time_to_isolation
and flood_seg.isolation_fast.tti_fast). Both are the same algorithmic idea, so checking
them against each other only proves they are *consistent*, not *correct*.

This module adds two INDEPENDENT oracles built from a different definition of the quantity:

    TTI(s) = max over paths s->safe of ( min edge failure-time along the path )          (max-min / widest path)
           = max threshold t such that s reaches a safe node using only edges with t_fail >= t   (threshold reachability)

  oracle_threshold : for each distinct t (descending), rebuild the subgraph of edges with
                     t_fail >= t from scratch and test connectivity to the safe set with a
                     fresh BFS. First t at which s connects is TTI(s). No reverse-time trick.
  oracle_networkx  : same threshold sweep, but connectivity via networkx connected components.

We then:
  (1) fuzz engine == fast == oracle_threshold == oracle_networkx on 500 random graphs,
  (2) check 9 hand-built edge cases (the ones that distinguish max-min from shortest path),
  (3) check three monotonicity properties the physics requires.

Run:    python research/verify_solver.py          (prints a report, exits non-zero on failure)
pytest: pytest research/verify_solver.py -q
"""
from __future__ import annotations
import itertools, math, os, random, sys

import numpy as np
import networkx as nx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import isolation_engine as IE
from flood_seg.isolation_fast import tti_fast

INF = math.inf


# --------------------------------------------------------------------------- oracles
def oracle_threshold(nodes, edges, settlements, safe):
    """Independent TTI via per-threshold fresh BFS (no reverse-time union-find).

    edges: list of (u, v, t_fail). Returns {settlement: TTI}.
    Convention matches isolation_engine: at threshold t the usable edges are those with
    t_fail >= t; TTI(s) is the largest such t for which s still reaches safe. INF = never
    isolated; 0.0 = isolated even with every edge present.
    """
    safe = set(safe)
    thresholds = sorted({e[2] for e in edges}, reverse=True)  # descending distinct t_fail
    tti = {}
    for s in settlements:
        if s in safe:
            tti[s] = INF
            continue
        val = 0.0  # default: isolated even with all edges
        for t in thresholds:
            # subgraph of edges that survive to level t, rebuilt from scratch
            adj = {n: [] for n in nodes}
            for (u, v, tf) in edges:
                if tf >= t:
                    adj[u].append(v)
                    adj[v].append(u)
            # BFS from s; is any safe node reachable?
            seen = {s}
            stack = [s]
            hit = s in safe
            while stack and not hit:
                x = stack.pop()
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y)
                        if y in safe:
                            hit = True
                            break
                        stack.append(y)
            if hit:
                val = t
                break  # thresholds descending, so first hit is the max
        tti[s] = val
    return tti


def oracle_networkx(nodes, edges, settlements, safe):
    """Same threshold sweep, connectivity via networkx. Super-sink joins all safe nodes."""
    safe = set(safe)
    SINK = "__sink__"
    thresholds = sorted({e[2] for e in edges}, reverse=True)
    tti = {}
    for s in settlements:
        if s in safe:
            tti[s] = INF
            continue
        val = 0.0
        for t in thresholds:
            G = nx.Graph()
            G.add_nodes_from(nodes)
            G.add_node(SINK)
            for (u, v, tf) in edges:
                if tf >= t:
                    G.add_edge(u, v)
            for sf in safe:
                G.add_edge(sf, SINK)
            if nx.has_path(G, s, SINK):
                val = t
                break
        tti[s] = val
    return tti


# --------------------------------------------------------------------------- adapters
def run_engine(nodes, edges, settlements, safe):
    return IE.time_to_isolation(
        list(nodes),
        [IE.Edge(u, v, t) for (u, v, t) in edges],
        list(settlements),
        set(safe),
    )


def run_fast(nodes, edges, settlements, safe):
    """Adapt the int/sink solver to the same (nodes, edges, settlements, safe) API."""
    idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    eu = np.array([idx[u] for (u, v, t) in edges], np.int64)
    ev = np.array([idx[v] for (u, v, t) in edges], np.int64)
    et = np.array([t for (u, v, t) in edges], float)
    safe_mask = np.zeros(n, bool)
    for sfe in safe:
        safe_mask[idx[sfe]] = True
    q = [idx[s] for s in settlements]
    raw = tti_fast(n, eu, ev, et, safe_mask, q)
    return {s: raw[idx[s]] for s in settlements}


def _eq(a, b):
    """Equality that treats inf == inf as True (nan never appears here)."""
    if math.isinf(a) and math.isinf(b):
        return (a > 0) == (b > 0)
    return a == b


def _same(d1, d2, keys):
    return all(_eq(d1[k], d2[k]) for k in keys)


# --------------------------------------------------------------------------- fuzz
def random_graph(rng, n_max=9):
    n = rng.randint(3, n_max)
    nodes = [f"n{i}" for i in range(n)]
    weights = [0.0, 1, 2, 3, 5, INF]
    edges = []
    for a, b in itertools.combinations(range(n), 2):
        if rng.random() < 0.45:
            edges.append((f"n{a}", f"n{b}", rng.choice(weights)))
    # random safe set (at least try to include one), random settlement set
    k = rng.randint(1, max(1, n // 2))
    safe = set(rng.sample(nodes, k))
    settlements = [x for x in nodes if x not in safe] or [nodes[0]]
    return nodes, edges, settlements, safe


def fuzz(n_graphs=500, seed=0):
    rng = random.Random(seed)
    mismatches = []
    for gi in range(n_graphs):
        nodes, edges, settlements, safe = random_graph(rng)
        eng = run_engine(nodes, edges, settlements, safe)
        fst = run_fast(nodes, edges, settlements, safe)
        ora = oracle_threshold(nodes, edges, settlements, safe)
        nxo = oracle_networkx(nodes, edges, settlements, safe)
        for s in settlements:
            vals = {"engine": eng[s], "fast": fst[s], "oracle": ora[s], "networkx": nxo[s]}
            if not (_eq(eng[s], ora[s]) and _eq(fst[s], ora[s]) and _eq(nxo[s], ora[s])):
                mismatches.append((gi, s, edges, safe, vals))
    return mismatches


# --------------------------------------------------------------------------- hand cases
def hand_cases():
    """Return list of (name, nodes, edges, settlements, safe, expected_dict)."""
    cases = []

    # 1. A LONGER route survives after a SHORTER route fails -> max-min, not shortest path.
    #    S-a direct edge fails at t=1 (short, 1 hop). S-b-c-SAFE each survives to t=5 (long, 3 hops).
    #    Shortest path would pick the 1-hop route (fails at 1); widest path keeps the long route (TTI=5).
    cases.append((
        "longer_route_survives",
        ["S", "b", "c", "SAFE"],
        [("S", "SAFE", 1), ("S", "b", 5), ("b", "c", 5), ("c", "SAFE", 5)],
        ["S"], {"SAFE"}, {"S": 5},
    ))

    # 2. Multiple destinations: nearest-failing dest is irrelevant; best dest wins.
    cases.append((
        "multiple_destinations",
        ["S", "D1", "D2"],
        [("S", "D1", 2), ("S", "D2", 7)],
        ["S"], {"D1", "D2"}, {"S": 7},
    ))

    # 3. Disconnected settlement (no edges at all to safe) -> TTI 0.
    cases.append((
        "disconnected",
        ["S", "SAFE", "x"],
        [("S", "x", 5)],
        ["S"], {"SAFE"}, {"S": 0.0},
    ))

    # 4. Equal closure times along the only path -> bottleneck is that shared value.
    cases.append((
        "equal_times",
        ["S", "m", "SAFE"],
        [("S", "m", 3), ("m", "SAFE", 3)],
        ["S"], {"SAFE"}, {"S": 3},
    ))

    # 5. Parallel edges between the same pair: the LATER-failing one should win the bottleneck.
    cases.append((
        "parallel_edges",
        ["S", "SAFE"],
        [("S", "SAFE", 2), ("S", "SAFE", 6)],
        ["S"], {"SAFE"}, {"S": 6},
    ))

    # 6. Settlement IS a destination -> never isolated.
    cases.append((
        "settlement_is_safe",
        ["S", "SAFE"],
        [("S", "SAFE", 3)],
        ["S", "SAFE"], {"SAFE"}, {"S": 3, "SAFE": INF},
    ))

    # 7. Missing/absent closure represented as INF (road never fails) -> TTI INF.
    cases.append((
        "never_fails_inf",
        ["S", "SAFE"],
        [("S", "SAFE", INF)],
        ["S"], {"SAFE"}, {"S": INF},
    ))

    # 8. Horizon censoring: a finite but very-late TTI is still finite (not INF).
    #    The SOLVER returns the true value; censoring at a horizon is a downstream decision.
    cases.append((
        "late_finite_tti",
        ["S", "SAFE"],
        [("S", "SAFE", 999)],
        ["S"], {"SAFE"}, {"S": 999},
    ))

    # 9. Multiple access nodes feeding one settlement region (model two accesses as two settlements;
    #    the region's survival is the MAX of its accesses -- tested by asserting both values).
    cases.append((
        "multi_access",
        ["A1", "A2", "j", "SAFE"],
        [("A1", "SAFE", 2), ("A2", "j", 8), ("j", "SAFE", 8)],
        ["A1", "A2"], {"SAFE"}, {"A1": 2, "A2": 8},
    ))

    # 10. An edge already failed (t_fail=0) cannot carry connectivity -> relies on other routes.
    cases.append((
        "already_failed_edge",
        ["S", "x", "SAFE"],
        [("S", "x", 0.0), ("S", "SAFE", 4)],
        ["S"], {"SAFE"}, {"S": 4},
    ))
    return cases


def check_hand_cases():
    fails = []
    for name, nodes, edges, settlements, safe, exp in hand_cases():
        for solver_name, solver in (("engine", run_engine), ("fast", run_fast),
                                    ("oracle", oracle_threshold), ("networkx", oracle_networkx)):
            got = solver(nodes, edges, settlements, safe)
            for s, want in exp.items():
                if not _eq(got[s], want):
                    fails.append((name, solver_name, s, got[s], want))
    return fails


# --------------------------------------------------------------------------- monotonicity
def check_monotonicity(n_trials=200, seed=1):
    """Physics-required properties, checked on the reference engine:
      (M1) delaying a closure (increasing some t_fail) cannot make TTI earlier.
      (M2) adding a usable road cannot make TTI earlier.
      (M3) adding a safe destination cannot make TTI earlier.
    """
    rng = random.Random(seed)
    viol = []
    for _ in range(n_trials):
        nodes, edges, settlements, safe = random_graph(rng)
        base = run_engine(nodes, edges, settlements, safe)

        # M1: bump one random finite edge's t_fail upward
        fin = [i for i, e in enumerate(edges) if math.isfinite(e[2])]
        if fin:
            i = rng.choice(fin)
            e2 = list(edges)
            u, v, t = e2[i]
            e2[i] = (u, v, t + rng.choice([1, 2, 5]))
            after = run_engine(nodes, e2, settlements, safe)
            for s in settlements:
                if after[s] < base[s] and not _eq(after[s], base[s]):
                    viol.append(("M1_delay_closure", s, base[s], after[s]))

        # M2: add a random extra edge (finite weight)
        if len(nodes) >= 2:
            a, b = rng.sample(nodes, 2)
            e2 = list(edges) + [(a, b, rng.choice([1, 2, 3, 5]))]
            after = run_engine(nodes, e2, settlements, safe)
            for s in settlements:
                if after[s] < base[s] and not _eq(after[s], base[s]):
                    viol.append(("M2_add_edge", s, base[s], after[s]))

        # M3: promote a random non-safe node to safe
        nonsafe = [x for x in nodes if x not in safe]
        if nonsafe:
            safe2 = set(safe) | {rng.choice(nonsafe)}
            settl2 = [x for x in settlements if x not in safe2]
            if settl2:
                after = run_engine(nodes, edges, settl2, safe2)
                for s in settl2:
                    if after[s] < base[s] and not _eq(after[s], base[s]):
                        viol.append(("M3_add_destination", s, base[s], after[s]))
    return viol


# --------------------------------------------------------------------------- pytest hooks
def test_fuzz_agreement():
    assert fuzz(500, seed=0) == []


def test_hand_cases():
    assert check_hand_cases() == []


def test_monotonicity():
    assert check_monotonicity(200, seed=1) == []


# --------------------------------------------------------------------------- CLI
if __name__ == "__main__":
    ok = True
    print("=" * 70)
    print("ISOCHRONE SOLVER VERIFICATION  (engine | fast | oracle_bfs | networkx)")
    print("=" * 70)

    mm = fuzz(500, seed=0)
    print(f"\n[1] Fuzz: 500 random graphs, 4 solvers cross-checked ... ", end="")
    if mm:
        ok = False
        print(f"FAIL ({len(mm)} mismatches)")
        for gi, s, edges, safe, vals in mm[:5]:
            print(f"    graph {gi} node {s}: {vals}  safe={safe}  edges={edges}")
    else:
        print("PASS (all 4 agree on every settlement)")

    fc = check_hand_cases()
    print(f"[2] Hand cases: 10 edge cases x 4 solvers ............. ", end="")
    if fc:
        ok = False
        print(f"FAIL ({len(fc)})")
        for name, solver, s, got, want in fc:
            print(f"    {name}/{solver}: {s} got {got} want {want}")
    else:
        print("PASS")

    vio = check_monotonicity(200, seed=1)
    print(f"[3] Monotonicity: delay-closure / add-edge / add-dest .. ", end="")
    if vio:
        ok = False
        print(f"FAIL ({len(vio)} violations)")
        for v in vio[:5]:
            print(f"    {v}")
    else:
        print("PASS (no property violated in 200 trials)")

    print("\n" + ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    sys.exit(0 if ok else 1)
