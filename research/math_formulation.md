# Mathematical formulation, proof, and assumptions

*The precise statement of what time-to-isolation (TTI) is, a proof that the reverse-time
union-find computes it, and an explicit list of the modelling assumptions. The underlying
algorithm is a textbook widest-path / threshold-connectivity result; the contribution is the
**framing** of flood triage as this quantity, not a new algorithm.*

---

## 1. Setup and conventions

Let `G = (V, E)` be the road graph (undirected — see Assumption A5). Each edge `e` has a
**failure time** `τ(e) ∈ [0, ∞]`: the hour (measured from the analysis start `t = 0`) at which
that road becomes impassable. `τ(e) = 0` means already impassable at `t = 0`; `τ(e) = ∞` means
it never fails within the model.

- **Analysis start** `t = 0`: the moment the scenario (or observed flood) begins.
- **Usability convention:** edge `e` is usable at time `t` **iff `t < τ(e)`**. So at the instant
  `t = τ(e)` the edge is already gone. (This boundary choice is what makes TTI equal to the
  bottleneck value rather than that value plus an epsilon; ties at exactly `τ(e)` resolve to
  "failed".)
- **Safe set** `S ⊆ V`: the eligible destinations (in the code, `S = { v : elev(v) ≥ 12 m }`).
- **Access node:** each settlement is represented by one node `a ∈ V` (its snapped node).
- **Observation horizon** `H`: the forecast window (48 h). TTI is defined independently of `H`;
  `H` only enters downstream (is the place isolated *within the window*?). Censoring is preserved:
  a road still open at `H` has `τ(e) > H`, not `τ(e) = ∞`.

**Connectivity at time `t`:** `conn(a, t) = 1` iff there is a path from `a` to some `s ∈ S` using
only edges usable at `t` (i.e. all edges on the path have `τ > t`).

### Definition (time-to-isolation)
```
TTI(a) = sup { t ≥ 0 : conn(a, t) = 1 }                       (the last instant a can still reach safety)
```
with `TTI(a) = ∞` if `conn(a, t) = 1` for all `t` (never isolated), and `TTI(a) = 0` if
`conn(a, 0) = 0` (isolated from the start, including the structurally disconnected).

---

## 2. TTI is a maximum-bottleneck (widest-path) quantity

Define the **width** of a path `P` as its weakest (earliest-failing) edge,
`w(P) = min_{e ∈ P} τ(e)`, and the **best-route survival** of `a` as
```
W(a) = max { w(P) : P a path from a to some s ∈ S }          (max over paths of the min edge along it)
```
(`W(a) = 0` if no path exists; `W(a) = ∞` if an all-∞ path exists).

### Proposition 1  `TTI(a) = W(a)`.
*Proof.*
(≥) Let `P*` achieve `W(a) = w(P*)`. Every edge of `P*` has `τ(e) ≥ W(a)`, so for any
`t < W(a)` every edge of `P*` is usable (`t < W(a) ≤ τ(e)`), hence `conn(a,t)=1`. Thus the
supremum of connected times is at least `W(a)`: `TTI(a) ≥ W(a)`.
(≤) Suppose `TTI(a) > W(a)`. Then there is `t` with `W(a) < t` and `conn(a,t)=1`, i.e. a path
`P` all of whose edges satisfy `τ(e) > t > W(a)`. Then `w(P) = min_e τ(e) > W(a)`, contradicting
`W(a)` being the maximum width. So `TTI(a) ≤ W(a)`. ∎

This is why **ordinary (additive) shortest-path Dijkstra is the wrong objective:** shortest-path
minimises a **sum** of edge costs (distance/time), whereas TTI maximises a **min** over a path (a
bottleneck). A 1-hop road that fails at `t=1` is "shorter" but useless if a 3-hop detour survives
to `t=5`; TTI correctly returns 5. (Verified: `verify_solver.py::hand_cases` → `longer_route_survives`.)

**Correction to an earlier, looser statement.** It is not that "Dijkstra" as an algorithm is
wrong — a **modified, max-min Dijkstra** (relax with `d[v] = max(d[u] min-combined with τ)`, pop
the *largest* tentative width) solves widest paths in `O(E log V)`. What is wrong is using the
*additive shortest-path objective*. Isochrone instead uses the reverse-time union-find below,
which answers **all** access nodes in one near-linear sweep (better when thousands of settlements
share one graph, as inside the Monte-Carlo loop).

---

## 3. The reverse-time union-find computes `W(a)`

Process edges in **descending** `τ`. Maintain a disjoint-set structure over `V ∪ {sink}` with
all `s ∈ S` pre-merged to a `sink`. Add edges one failure-level at a time, high `τ` first; when
a level `t` has just been fully added, any access node now in the `sink`'s component is assigned
`TTI(a) = t`, then removed from the pending set. Pending nodes left at the end get `0`.

### Proposition 2  The sweep assigns `TTI(a) = W(a)` for every `a`.
*Proof.* After all edges with `τ ≥ t` are added, the DSU's connectivity is exactly that of the
subgraph `G_{≥t} = (V, {e : τ(e) ≥ t})`. Because `S` is merged to `sink`, `a` shares the sink's
component **iff** `a` reaches some `s ∈ S` in `G_{≥t}`, i.e. **iff** there is a path whose every
edge has `τ ≥ t`, i.e. **iff** `W(a) ≥ t`. Edges are added in descending `τ`, so the *first*
(largest) level `t` at which `a` joins the sink is the largest `t` with `W(a) ≥ t`, which is
`W(a)` itself (the set of achievable widths is exactly the set of edge values ≤ `W(a)`). If `a`
never joins, no path to `S` exists even in `G_{≥0}`, so `W(a) = 0`. By Proposition 1 this equals
`TTI(a)`. ∎

**Three equivalent views (the chain the student should be able to draw):**
```
threshold reachability          max-min path value             reverse-time reconnection
conn in G_{≥t}  ⇔  W(a) ≥ t   ⇔   best route survives to t   ⇔   a joins the safe component at level t
      (Prop 1)                                             (Prop 2)
```

**Complexity.** Sorting edges by `τ` is `O(E log E)`. Unions/finds with path-halving are
near-linear (`O(E α(V))`). The implementation additionally re-scans the *pending access set* once
per distinct failure level; with `L` distinct levels and `Q` access nodes that adds `O(L·Q)`
find-calls. Measured on the real graph: edges `E=139,479`, distinct levels `L=22,964`, access
`Q=386` → one solve ≈ 2.4 s, dominated by that per-level scan, not by the unions (sort 0.013 s,
flood field 0.29 s). Acceptable for 30 Monte-Carlo solves (~75 s); not worth optimising further.

---

## 4. Assumptions (each is a place the model can be wrong)

- **A1 Monotone failure.** Each road fails at most once and never reopens; `τ(e)` is a single
  threshold. Rules out drainage, pumping, tidal recession. Valid for the rising limb (the
  triage-relevant first hours). *Breaks the method's validity if applied to the recession phase.*
- **A2 Fixed eligible destinations.** `S` is chosen once (high ground) and assumed genuinely safe
  and reachable. (Failure Register F4/F5.)
- **A3 Connectivity, not travel time.** TTI asks *whether* a route exists, not whether a person can
  traverse it in time. "Last route exists" ≠ "evacuation is feasible." No departure-window model.
- **A4 Threshold usability.** A road is binary usable/failed at `τ(e)`; no partial passability,
  no speed reduction in rising water.
- **A5 Undirected graph.** One-way streets are treated two-way (16 % of edges). Reverse-time DSU
  solves **undirected** threshold connectivity; directed reachability would need a different
  algorithm. This makes connectivity *optimistic*. (Failure Register F10.)
- **A6 Failure times from a uniform-rise scenario.** `τ(e) = max(f[u],f[v]) / rate` assumes water
  rises at a single constant rate everywhere; `f` is a spill-fill level field, itself a model.
  Consequently the ranking is invariant to `rate` (it is a pure rescale) and depends only on the
  spill-fill *ordering*.

**Scope of the guarantee:** Propositions 1–2 prove the algorithm computes `TTI` **given** `τ`.
They say nothing about whether `τ` matches reality — that is the job of the flood model (A6) and
of historical validation (not yet done). Algorithm correctness and physical correctness are
separate claims and must be stated separately.
