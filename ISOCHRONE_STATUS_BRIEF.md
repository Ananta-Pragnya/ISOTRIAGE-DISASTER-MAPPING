# Isochrone — status brief (handoff to a new session)

*Self-contained context dump. Paste this whole file into a fresh session. Written 2026-12; testbed is Chennai, December 2015 floods.*

---

## 0. What this project is (one paragraph)

**Isochrone** is a post-flood rescue-triage system. Given that a city has flooded, it predicts **which settlements lose road access to safe ground, and in what order** — ranking a rescue queue. Its signature metric is **time-to-isolation (TTI)**: the number of hours until a settlement's *last* passable road to safety is severed. The core intellectual move is a reframe: flood response is usually treated as "where is the water" (a segmentation / remote-sensing problem); Isochrone treats it as "who loses their last way out, and when" (a **graph-connectivity / widest-path problem**).

## 1. The core algorithm (the real spike)

TTI is a **maximum-bottleneck (widest-path)** quantity:

```
TTI(s) = max over all paths s→safe ( min edge-failure-time along that path )
```

i.e. a settlement survives as long as its *best* escape route survives, and a route dies when its *weakest* (earliest-drowning) road drowns. This is **max-min, not min-sum** — which is why **Dijkstra (shortest path) is the wrong tool**; you are maximizing a bottleneck, not minimizing a sum.

Solved with **reverse-time union-find**: replay road failures *backwards* (add roads in descending failure-time), and the hour a settlement *first* reconnects to the safe set is exactly its TTI. One near-linear sweep answers all settlements at once — important because it is run dozens of times inside a Monte-Carlo loop over a 122k-node graph. Verified against brute force on 300 + 200 random graphs. (Reference impl: `isolation_engine.py`; fast int version: `flood_seg/isolation_fast.py`.)

## 2. What runs end-to-end TODAY (no login required)

```powershell
python run_all.py     # fetch real data (cached) -> triage -> dashboard
```

Pipeline: real OSM roads + AWS-DEM terrain → physical flood scenario → per-road failure times → reverse-time union-find TTI → Monte-Carlo uncertainty → GO/VERIFY routing → hour-by-hour forecast → standalone HTML dashboard (time scrubber, confidence intervals, observed-flood toggle). Output: **176 GO wards + 69 VERIFY wards**, each with a TTI interval.

## 3. REAL vs SCENARIO vs PENDING

| Piece | State |
|---|---|
| Road network, hospitals, shelters, rivers, wards (OSM, 122,140 nodes / 139,479 edges) | **REAL**, fetched no-login |
| Terrain / elevation (AWS open terrain tiles, mosaicked DEM) | **REAL** |
| Flood extent driving road failures | **SCENARIO** — physical rising-water model, *not* observed flooding |
| SAR flood-segmentation model (W2: U-Net + attention U-Net, Sen1Floods11) | **REAL (trained)**, Bolivia held-out IoU ≈ 0.60, recall ≈ 0.70 (≈30% of flood pixels missed — a safety concern) |
| Hard-negative filter (W3: floodwater ≠ paddy ≠ aquaculture) | **BUILT**, validated only on a synthetic delta tile (99.5% false floods removed) |
| Isolation engine (W5) | **REAL algo, verified** vs brute force |
| Uncertainty + triage + verify-routing (W6: MC over DEM error + rise-rate; conformal + deep-ensemble module) | **REAL, on live graph** |
| Forward-time forecast (W9) | **BUILT** (drives dashboard scrubber) |
| Serving layer (W7: standalone HTML + optional FastAPI) | **BUILT** |
| Observed Sentinel-1 SAR flood for Chennai 2015 | **PENDING** — needs the user's Google/Earth-Engine login; seam wired, runs on a stand-in SAR scene today |
| Foundation-model benchmark (Prithvi/Clay vs U-Net) | **PENDING** — needs GPU |

## 4. Validation (qualitative)

Top of the ranked queue — Velachery, Madipakkam, Adambakkam, Taramani, Perungudi, Foreshore Estate — are real neighborhoods among the worst cut-off in the actual Dec 2015 Chennai floods. This is corroboration on real geography, **not** a precision metric. **There is currently no quantitative baseline comparison** (see gaps).

## 5. File map

| File | Role |
|---|---|
| `run_all.py` | one command: fetch → triage → dashboard |
| `isolation_engine.py` | TTI (reverse-time union-find) + triage score + urgency |
| `flood_seg/isolation_fast.py` | fast int TTI solver for Monte-Carlo (verified vs engine) |
| `flood_seg/chennai_real.py` | fetch real OSM + AWS-DEM, no login (disk-cached) |
| `flood_seg/chennai_pipeline.py` | flood model → isolation → MC confidence → forecast |
| `flood_seg/uncertainty.py` | deep ensemble + MC-dropout + conformal prediction |
| `flood_seg/observed.py` | run trained U-Net on SAR → observed-flood raster → graph |
| `flood_seg/build_dashboard.py` | standalone HTML dashboard |
| `flood_seg/serve.py` | optional FastAPI service |
| `flood_seg/model.py` `metrics.py` `data.py` `train.py` `infer.py` | SAR flood segmentation (W2) |
| `flood_seg/hardneg.py` `siamese.py` `demo_w3.py` | hard-negative suppression (W3) |
| `ISOCHRONE_WORKFLOWS.md` | full technical workflow spec, W0–W11 |
| `README_ISOCHRONE.md` | master build-status doc |
| `widest_path_exercise.py` | teaching scaffold for the core algorithm (has an open TODO) |
| `colab_results/RESULTS_M1.md` | trained-model metrics |

## 6. Known gaps / honest limitations

- **Flood input is a scenario, not observed** (real SAR pending one sign-in).
- **No quantitative baseline** — TTI-ranking has never been compared numerically against flood-extent / depth / distance-to-hospital rankings. This is the single biggest missing piece of rigor.
- **No independently-sourced ground-truth dataset** of actual 2015 road closures; validation is anecdotal.
- Model recall ≈ 0.70 → ~30% of flood pixels missed.
- Present-day OSM road network ≠ the 2015 network.
- "Connected to a hospital" ≠ "safe" (hospital could be flooded; travel time vs. departure window not modeled).
- Reverse-time union-find assumes **monotonic** flooding (roads only fail, never reopen).
- **Heavy AI assistance** was used to build the code — see §8.

## 7. Strategic context (why this exists right now)

This is being developed as a project for **Ivy League undergraduate admissions** (the student is a high-schooler). Key strategic conclusions from prior discussion:

- Admissions reads the project as **evidence about the person**, not as software. Polish is table stakes; the differentiators are a **sharp intellectual spike**, **initiative beyond the keyboard**, and **authenticity/ownership**.
- The spike is the **reframe** (isolation as a graph-bottleneck problem), NOT the model count. **Adding more modules/buzzwords is negative signal** at this tier.
- Direction being adopted: reframe from "disaster app" to **a research question** — roughly *"Can network topology identify communities at risk of losing access before flood-extent rankings flag them?"* — and converge on a **small, ownable, defensible** scope rather than a sprawling multi-pillar program.
- Agreed priorities: (1) the student must **own the core algorithm cold** (be able to derive max-min / union-find at a whiteboard); (2) build the **baseline comparison** (topology vs. flood-extent); (3) build a **small, well-sourced historical benchmark dataset** (the highest-authenticity artifact a teen can produce); (4) keep a **Failure Register**; (5) be honest about AI assistance.
- Deferred as over-scoped for undergrad: counterfactual intervention optimization, heavy Bayesian / spatially-correlated-field machinery.

## 8. Open decisions (unresolved — a new session should ask, not assume)

1. **Testbed/domain.** The student **dislikes the Chennai framing** and it is up for change. The algorithm is place- and hazard-agnostic; candidates discussed: (a) a place *personal* to the student (strongest for admissions), (b) **wildfire evacuation** (same max-min algorithm, more current, less crowded than Chennai floods), (c) chronic rural healthcare-access. **Not yet decided — depends on the student's personal connection to a place/hazard.**
2. **Scope cut** of the "Isochrone 2.0" research plan (which pillars to actually build) is agreed in principle but not finalized per-pillar.

## 9. Integrity note for whoever picks this up

The codebase was built with substantial AI assistance. For admissions this is a hard constraint, not a footnote: the student must be able to explain and defend every core design choice, and should keep an honest development record. Do not push the project toward more sophistication than the student can personally own and articulate.
