# Isochrone

**When does a settlement lose its last road to safe ground?**

Isochrone computes, for every settlement in a road network, the time at which no route to
high ground remains passable under a rising-water scenario. The quantity is a
**maximum-bottleneck (widest-path)** value, not a travel time, and it behaves differently from
flood extent: a place can be dry and already cut off, or waist-deep and still connected.

Built on Chennai: **122,140 nodes, 139,479 road edges, 387 settlements**, OpenStreetMap geometry
with a terrain-tile DEM. Pure NumPy, no GIS server, no GPU.

**Status: verified, not validated.** The solver provably computes the quantity it claims to
compute. Whether that quantity matches observed road closures in Chennai 2015 has not been
tested, because the flood input is a terrain spill-fill approximation rather than a calibrated
hydraulic model. Section 6 states exactly what is missing and where a hydraulic model attaches.

---

## 1. Formulation

Assign each road edge `e` a **failure time** `τ(e) ∈ [0, ∞]`: the hour at which it becomes
impassable. Edge `e` is usable at time `t` iff `t < τ(e)`.

For a settlement `a` and a set `S` of safe-ground nodes, define the **survival** of a route `P`
as its weakest link and the settlement's survival as its best route:

```
w(P) = min       τ(e)                 the first link on P to fail
       e ∈ P

W(a) = max { w(P) : P a path from a to some s ∈ S }
```

**Time to isolation** `TTI(a) = W(a)`: `a` is connected to safe ground at every `t < W(a)` and at
no `t ≥ W(a)`. Proof in [research/math_formulation.md](research/math_formulation.md).

This is a **max-min** problem on the semiring `(ℝ, max, min)`, not the `(ℝ, min, +)` of shortest
path. The consequence that matters: `TTI` depends only on *which* edges are extreme, not on all
their values. Perturbing a non-bottleneck edge changes nothing at all. A shortest path accumulates
every error in its inputs; a bottleneck path is set by a single one. This is the basis for
expecting rankings to survive a change of flood model better than absolute times do — a
hypothesis with a mechanism, not yet a measured result.

A dual appears in the same codebase: the flood model solves
`f(v) = min over paths of (max elevation along path)`, a **minimum**-bottleneck path living in the
minimum spanning tree, while `TTI` is a **maximum**-bottleneck path in the maximum spanning tree.
Same graph, opposite polarity.

## 2. Pipeline and data provenance

| Stage | Method | Source | Status |
|---|---|---|---|
| Road graph | OSM ways → undirected graph | Overpass, cached | observed |
| Elevation | EPSG:3857 raster, 9.55 m/px, float32 | AWS Terrain Tiles (`elevation-tiles-prod`), z13 | observed, see caveat |
| Settlements | 387 OSM `place` nodes | OSM tags | observed |
| Flood field `f(v)` | spill-fill from 1,799 river/coast sources | DEM + OSM waterways | **modelled** |
| Edge failure `τ(e)` | `max(f(u), f(v)) / rate`, `rate = 0.5 m h⁻¹` | — | **modelled** |
| `TTI` | reverse-time union-find over `τ` | — | derived |
| Uncertainty | 30 draws, DEM noise `σ = 1.5 m` | — | **stability diagnostic, not probability** |

**DEM caveat, stated up front:** the raster is 9.55 m/px, but that is the web-Mercator tile
grid, not the information content. At zoom 13 over Chennai the underlying data is SRTM-derived
(~30 m posting), resampled up. Effective vertical accuracy is SRTM's, not a 10 m product's, and
in flat deltaic terrain where 1 m of elevation decides inundation this is the binding constraint
on every result below. The `σ = 1.5 m` DEM-noise ensemble is an attempt to bound its effect, not
a correction for it.

Safe ground is `elevation ≥ 12.0 m`; horizon 48 h. The interface labels every modelled layer as
modelled; no layer in the shipped build is presented as an observation it is not.

## 3. Result: flood extent becomes informative only after the decision point

The question the system was built to answer is whether the network step earns its place, or
whether inundation extent alone would rank settlements equally well. Measured against the
isolation outcome at increasing decision times:

| Decision time | Water level | AUC of extent vs isolation | Rank agreement (ρ) | Mean inundated fraction |
|---:|---:|---:|---:|---:|
| 3 h | 1.5 m | **0.611** | 0.548 | 0.010 |
| 6 h | 3.0 m | 0.632 | 0.592 | 0.024 |
| 12 h | 6.0 m | 0.724 | 0.669 | 0.086 |
| 24 h | 12.0 m | **0.929** | 0.865 | 0.500 |

`research/results/baseline.json`, cohort of 386 settlements, 208 isolated within 48 h.

**Extent and connectivity converge only as the flood approaches completion.** At 3 h — when an
evacuation decision is actually made — an extent-based ranking is close to uninformative
(AUC 0.61); by 24 h it is excellent (AUC 0.93) and half the area is already under water. The
network view carries signal precisely in the window where extent does not.

The disagreement is concrete. At a 12 h decision point, four settlements are top-20 by `TTI` but
outside the top-20 by local inundation:

| Settlement | TTI (h) | TTI rank | Extent rank | Inundated now |
|---|---:|---:|---:|---:|
| Govindan Nagar | 5.4 | 8 | 23 | 0.59 |
| Stanley Nagar | 8.5 | 16 | 28 | 0.47 |
| Swaminathan Nagar | 8.5 | 17 | 29 | 0.46 |
| Udhayam Nagar | 8.9 | 18 | 24 | 0.58 |

Their last route out is severed upstream before the settlement itself looks badly flooded. The
converse set (flooded but still connected) exists but is marginal — those four sit at rank 23
against a cut-off of 20, so the asymmetry runs mainly in one direction: **extent under-weights
places cut off from elsewhere.**

## 4. Verification: what is proved

| Check | Result |
|---|---|
| 4 independent solvers agree (union-find, max-bottleneck Dijkstra, binary-search BFS, brute force) | 500 random graphs, exact agreement |
| Hand-constructed edge cases | 10 cases × 4 solvers, exact |
| Monotonicity (delay a closure / add an edge / add a destination never worsens `TTI`) | 200 trials, no violation |
| Reference solver vs production engine | 300 random graphs, exact |
| Rate invariance of the deterministic ranking | ρ = 1.000 at 0.3 / 0.5 / 0.8 m h⁻¹ |

`python research/verify_solver.py` → `ALL CHECKS PASSED`.

Rate invariance is a **theorem, not a finding**: a monotone transform of `τ` commutes with both
`min` and `max`, so the ranking cannot change. It is reported as a regression test on the
implementation, not as evidence about the world.

**Parameter sensitivity** (`research/results/sensitivity.json`): rank correlation against the
baseline stays at ρ ≥ 0.87 for safe-ground elevation 10–14 m and ρ ≥ 0.94 for a regional
elevation bias of ±1 m; top-20 overlap stays at 0.905–1.0. Under a 25-draw DEM-error ensemble,
10 settlements are top-20 in every draw and 19 in some.

## 5. Validation: what is absent

| | Verification | Validation |
|---|---|---|
| Question | Does the code compute `W(a)` correctly? | Does `W(a)` describe reality? |
| Evidence | 4 solvers, 10 hand cases, 200 property trials | **none** |

No comparison against observed road closures has been performed. Corroboration is limited to
qualitative agreement with documented 2015 disruption accounts
([research/historical_evidence.md](research/historical_evidence.md)); it is not a skill score.
A DEM-painted stand-in raster was built, tested, found to change nothing (176/69 triage split
either way), and removed rather than shipped as an observation
([research/failure_register.md](research/failure_register.md), F12).

## 6. Known limitations

**The flood model is the weakest link.** Spill-fill is a bathtub approximation: it propagates a
level, not a flow. It has no momentum, no routing time, no storage, and no discharge. Specifically
it cannot represent:

- **Drainage and pumping** — Chennai's stormwater network and pump capacity are absent entirely.
- **Reservoir releases** — the Chembarambakkam release that drove the 2015 Adyar peak is
  unrepresentable by a terrain model in principle, not merely unimplemented.
- **Bridges and culverts** — a bathtub drowns a deck by its elevation; real closures usually begin
  at the approach embankment.
- **Resolution mismatch** — a ~30 m effective DEM posting against a 5–10 m carriageway.
- **Non-hydraulic closure** — debris, stalled vehicles, police barricades. Even an exact
  `h(x,y,t)` yields an optimistic lower bound on closure.

**Two specific modelling choices are unjustified in the code and should be read as such:**

1. `τ(e) = max(f(u), f(v)) / rate` ([flood_seg/chennai_pipeline.py](flood_seg/chennai_pipeline.py),
   `solve`) — a segment fails only when its *higher* end floods. If one end floods at 3 m and the
   other at 7 m, at level 5 m the road runs from water into dry land and a vehicle meets water
   partway. `min` is the physically defensible choice; `max` is optimistic and systematically
   over-states how long roads survive. No reason for `max` is recorded anywhere. Flipping it is a
   one-line sensitivity run needing no external data.
2. **Population is largely assumed.** Only 4 of 387 settlements carry an OSM `population` tag; the
   rest take a per-type constant (suburb 40,000, neighbourhood 12,000, …). Every affected-people
   figure in the interface is labelled an assumed band, but it is a constant, not an estimate, and
   no conclusion should rest on it.

**Not established:** that the system identifies vulnerable settlements correctly; that its
uncertainty bands are calibrated; that its triage ordering is operationally sound.

## 7. Where a calibrated hydraulic model attaches

The graph layer consumes exactly one thing: a vector `τ(e)` over 139,479 edges. Everything above
`τ` is interchangeable.

A HEC-RAS 2D (or comparable) solution over the Adyar gives depth `h(x,y,t)` and velocity
`v(x,y,t)`. Converting that to `τ` requires one decision — a **passability criterion** per
segment, plausibly a threshold on the depth–velocity product `h·v` rather than on depth alone,
since vehicle instability is driven by both — and then:

```
τ(e) = min { t : segment e fails the passability criterion at time t }
```

The integration point is a single function: `solve()` in
[flood_seg/chennai_pipeline.py](flood_seg/chennai_pipeline.py) builds `τ` from the spill-fill
field. Replacing those two lines with a lookup against a hydraulic raster leaves the solver, the
verification suite and the comparison apparatus untouched.

**The experiment this makes possible:** recompute `TTI` under both flood models and measure rank
correlation and top-k overlap between them. The max-min structure (section 1) predicts that
rankings move far less than absolute times. If that holds, the graph layer is robust to flood-model
error in the way the formulation suggests; if it fails, the result is more interesting still,
because it localises the sensitivity to specific bottleneck edges. Either outcome is reportable.
The sensitivity harness for this comparison already exists (`research/sensitivity.py`); it
currently varies DEM error and parameters rather than the flood model itself.

## 8. Layout

```
isolation_engine.py          reverse-time union-find solver (production)
widest_path_reference.py     max-bottleneck Dijkstra (independent cross-check)
run_all.py                   rebuild everything
flood_seg/
  chennai_pipeline.py        spill-fill flood field → τ → TTI
  chennai_real.py            OSM + DEM ingest
  isolation_fast.py          vectorised union-find inner loop
research/
  math_formulation.md        TTI = max-bottleneck, with proof
  research_report.md         method and results
  scientific_audit.md        claim-by-claim provenance audit
  failure_register.md        things tried that did not work
  historical_evidence.md     2015 disruption accounts
  verify_solver.py           4-solver agreement + property tests
  sanity_checks.py           ranking invariance + extent-skill sweep
  baseline.py sensitivity.py experiments
web/                         browser viewer, runs from file://
```

## 9. Running it

```
pip install numpy rasterio requests networkx   # networkx: verification suite only
python run_all.py            # ingest, solve, write chennai_real/ (~10 min, network required)
python research/verify_solver.py
python research/baseline.py
python web/build_data.py     # pack to web/data/*.js
```

Then open `web/index.html` directly — the viewer is static, with no fetch and no server.
Generated data is not committed; `run_all.py` rebuilds it.

## 10. What this is not

Not an operational tool, not connected to any live feed, and not validated against observed
closures. It is a verified solver for a well-posed graph quantity, a measured result about when
flood extent stops being a useful proxy for connectivity, and an explicit statement of the
hydrological work needed to make its outputs trustworthy.
