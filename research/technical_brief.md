# Isochrone — one-page technical brief

**Question.** In a flooding city, standard practice asks *"where is the water?"* (a
remote-sensing / inundation-extent problem). This project asks a different question:
*"who loses their last road to safe ground, and when?"* — a **graph-connectivity** problem.
Concretely: **does temporal network connectivity identify settlements about to be cut off
earlier, or differently, than inundation-extent severity?**

**Quantity.** *Time-to-isolation* `TTI(a)` = the last hour at which access node `a` can still
reach safe high ground. Formally it is a **maximum-bottleneck (widest-path)** value,
`TTI(a) = max over routes of (min road-failure-time along the route)` — the moment the *best*
remaining escape route loses its *weakest* road. This is a max-min objective, so additive
shortest-path (Dijkstra-distance) optimises the wrong thing. It is solved exactly for all
settlements at once with a **reverse-time union-find**: replay road failures backwards, and the
level at which a settlement first rejoins the safe component is its TTI. *(Textbook algorithm;
the contribution is the framing, not the algorithm.)*

**Data (real).** Chennai bbox (12.95–13.18 N, 80.18–80.30 E): OpenStreetMap roads
(122,140 nodes / 139,479 edges) and AWS open-DEM terrain, fetched without login. The **flood
itself is a physical rising-water scenario**, not an observation (real Sentinel-1 SAR is wired
but needs a sign-in; the shipped "observed" layer is a clearly-labelled DEM stand-in).

**What is verified.** The solver computes the intended quantity: it agrees with two independent
oracles (per-threshold BFS and NetworkX) across 500 random graphs, 10 hand-built edge cases, and
3 monotonicity properties (`research/verify_solver.py`, all pass).

**Key result (scenario).** Against an inundation-extent baseline built from the *same* flood
field, connectivity ranking and extent ranking agree substantially at a 12 h decision point
(Spearman 0.67, top-20 Jaccard 0.67) but **diverge where it matters most — early**. Extent only
becomes a strong predictor of eventual isolation once the flood is nearly complete:

| decision time | 3 h | 6 h | 12 h | 24 h |
|---|---|---|---|---|
| extent AUC for eventual isolation | 0.61 | 0.63 | 0.72 | 0.93 |

In the early-warning window (≤ 6 h) a static flood map carries little signal about *who gets cut
off*; the connectivity view does. A minority of places are "network-only urgent" (barely flooded
locally but soon isolated by an upstream bottleneck) — the cases that justify the reframe.

**Honesty / limits (stated, not hidden).**
- Flood input is a **scenario**, not the observed 2015 hydrograph.
- **No historical validation**: no georeferenced record of which 2015 roads closed when exists
  publicly; qualitative geography matches (Velachery, Saidapet, Kotturpuram flagged) but the
  worst-hit suburbs lie outside the study box, and the model under-calls two Adyar-breach
  neighbourhoods at the `safe_elev` threshold.
- The **ranking is robust**, but the **absolute "isolated" count is not** (141–284 across
  plausible parameters) — so the ordering, not the count, is the output.
- Uncertainty intervals are scenario spread, **not calibrated**; "safe" means reachable high
  ground, not a vetted shelter; one-way streets are treated two-way.

**Status.** Algorithm: verified. Scenario behaviour vs baseline: measured. Historical skill:
open, with the exact missing data named (`research/historical_evidence.md`). The defensible claim
is a *methodological* one about early-warning signal, not an operational rescue claim.

*Reproduce:* `python research/verify_solver.py`, `python research/baseline.py`,
`python research/sensitivity.py`. Full detail: `research/research_report.md`.
