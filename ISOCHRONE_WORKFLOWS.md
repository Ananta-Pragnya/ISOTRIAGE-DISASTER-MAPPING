# Isochrone — Workflow Specification (extracted from `ISOCHROME FLOOD TRIAGE.pdf`, Master Plan v0.1)

**Source scope.** The folder contains one file: a 7-page, image-only PDF (no text layer; read by rendering pages). It is a *master plan / technical architecture* document, not code. Everything below is therefore a **plan-level workflow**.

**Provenance convention** used in every workflow:
- **[DOC]** — stated in the PDF.
- **[ENG]** — my engineering elaboration needed to make the step implementable (formulas, parameters, I/O schemas). Treat as proposal, not as something the PDF commits to.
- Page 4–5 of the PDF clip the right-hand column of "The isolation engine, concretely" (steps 1–4 are cut off at the page edge). Those four steps are **reconstructed from visible fragments** (see W5) and flagged accordingly.

**Product thesis [DOC].** Post-event flood triage: *"It has flooded — who is cut off, and in what order do we go?"* Testbed: Chennai floods, Dec 2015. Signature metric: **time-to-isolation** (hours until a settlement's last viable road to a safe node fails).

---

## 0. Workflow index

| ID | Workflow | PDF anchor | Milestone |
|---|---|---|---|
| W0 | End-to-end pipeline (Sense→See→Fuse→Decide→Act) | Fig 1 | — |
| W1 | Data acquisition & spatial data spine | Data layer, M0 | M0 · wk 1 |
| W2 | SAR flood segmentation (U-Net baseline + FM benchmark) | ADR-01/02, M1 | M1 · wk 2–3 |
| W3 | Hard-negative suppression (floodwater ≠ paddy ≠ aquaculture) | ADR-03, M2 | M2 · wk 4 |
| W4 | Exposure fusion (population, roads, buildings, POIs) | Fig 1 stage 3 | M3 prerequisite |
| W5 | Isolation engine (time-dependent graph → time-to-isolation) | ADR-04, M3 | M3 · wk 5–6 |
| W6 | Uncertainty quantification, triage scoring, verify loop | ADR-05, M4 | M4 · wk 7 |
| W7 | Triage dashboard (Act) & human decision | Stage 5, M5 | M5 · wk 8 |
| W8 | Validation against Chennai 2015 ground truth | Data layer, M1/M3/M5 | cross-cutting |
| W9 | Stretch: short-horizon forward-spread forecast | Stretch | post-M5 |
| W10 | Decision governance (ADR lifecycle & model-switch trigger) | ADR section | continuous |
| W11 | Delivery control: phase gates & risk defusal | Master plan, Risks | continuous |

---

## W0 — End-to-end pipeline

Five swappable modules; **each arrow is a data contract** so a weak stage cannot silently corrupt the next [DOC].

```
 1 SENSE            2 SEE                     3 FUSE                4 DECIDE                    5 ACT
┌────────────┐   ┌──────────────────────┐  ┌───────────────┐   ┌──────────────────────┐   ┌──────────────────┐
│Sentinel-1  │   │Flood segmentation    │  │WorldPop       │   │ISOLATION ENGINE      │   │Triage dashboard  │
│Sentinel-2  │──▶│ U-Net on SAR         │─▶│OSM road graph │──▶│ time-dependent graph │──▶│ ranked queue     │
│Cop. DEM    │ im│ Hard-negative filter │fm│Buildings·POIs │ex │ edge-failure times   │rk │ map + timers     │
│GPM IMERG   │ ag│ JRC perm. water +    │  │               │   │ time-to-isolation    │   │ confidence       │
└────────────┘   │ multi-temporal Δ     │  └───────────────┘   │ triage score + rank  │   │ human decides    │
                 │ → floodwater + σ     │          ▲           └──────────────────────┘   └──────────────────┘
                 └──────────────────────┘          └── low confidence → request drone / human verify ◀──┘
```

**Contracts (edges)** — [ENG] schemas for what the PDF labels *imagery*, *flood mask*, *exposure*, *ranked*:

| Edge | Payload | Required fields |
|---|---|---|
| imagery | co-registered raster stack | S1 VV/VH (dB), S2 bands + cloud mask, DEM, acquisition timestamps, CRS/transform |
| flood mask | per-pixel `floodwater` raster | `p_flood` ∈[0,1], `sigma` (uncertainty), `t_obs`, provenance (scene IDs) |
| exposure | joined layers | per-settlement population, per-edge road attributes, building/POI points |
| ranked | queue table | `settlement_id, tti_hours, pop_exposed, access_difficulty, confidence, triage_score, rank, action ∈ {go, verify}` |

**Feedback path [DOC].** Low confidence in *Decide* routes back to *Fuse/Sense* as "request drone / human verify" — uncertainty is escalated, never guessed.

---

## W1 — Data acquisition & spatial data spine (M0, week 1)

**Goal.** One reproducible notebook rendering pre/post SAR + ground truth for the study area [DOC: "Done when"].

| Step | Action | Source | Notes |
|---|---|---|---|
| 1.1 | Define AOI (Chennai + delta wards) and event window **Nov–Dec 2015** | — [DOC] | |
| 1.2 | Pull Sentinel-1 SAR (all-weather, ~6–12 day revisit) via **Google Earth Engine** | S1 GRD | [DOC]. [ENG] keep IW mode, VV+VH, ascending/descending separately; log orbit direction |
| 1.3 | Radiometric prep | — | [ENG] terrain-flatten with DEM, speckle filter (e.g., Refined Lee / multi-temporal), convert to dB, clip to AOI |
| 1.4 | Pull Sentinel-2 optical (10 m, clear-sky only) | S2 SR | [DOC] role: cross-check, training labels, base map. [ENG] cloud-mask (SCL/s2cloudless) |
| 1.5 | Pull Copernicus DEM (30 m) | GLO-30 | flow direction, road depth, sanity physics |
| 1.6 | Pull JRC Global Surface Water | JRC GSW | permanent-water mask → used in W3 |
| 1.7 | Pull WorldPop / GHSL (~100 m) | WorldPop | exposure |
| 1.8 | Pull OSM roads/bridges/hospitals/shelters | OSM via OSMnx | graph substrate for W5 |
| 1.9 | Pull Google Open Buildings | GOB | settlement detail where OSM is thin |
| 1.10 | Optional rainfall: GPM IMERG (half-hourly) | IMERG | stretch only (W9) |
| 1.11 | Pull training sets: Sen1Floods11, UrbanSARFloods, Kuro Siwo | public | W2 |
| 1.12 | Lock Chennai 2015 ground-truth extent | documented inundation maps | W8 |
| 1.13 | Harmonise: common CRS (e.g., UTM 44N), 10 m grid for rasters, resample WorldPop/DEM | — | [ENG] store as Cloud-Optimised GeoTIFF / Zarr; version by hash |

**Exit gate.** Notebook runs end-to-end from a clean environment (Docker) and renders pre-event SAR, post-event SAR, and the ground-truth polygon. Reproducibility ("nothing behind a paywall or NDA") is an explicit selling point [DOC].

---

## W2 — Flood segmentation (M1, weeks 2–3)

**Decisions bound:** ADR-01 (SAR-first), ADR-02 (U-Net before foundation model).

```
Sen1Floods11 / UrbanSARFloods / Kuro Siwo ──▶ train U-Net (attention U-Net variant)
                                                   │
                  Chennai S1 pre/post stack ──▶ inference ──▶ flood mask ──▶ IoU/CSI vs 2015 extent
                                                   │
                      Prithvi / Clay (benchmark only) ──▶ same eval ──▶ U-Net-vs-FM table
```

| Step | Detail |
|---|---|
| 2.1 Input design | [ENG] channels = VV, VH, (VV−VH), optional pre-event VV/VH, DEM-derived HAND/slope as auxiliary channels |
| 2.2 Model | U-Net / attention U-Net, `segmentation-models-pytorch`, ~31 M parameters class [DOC: "~31M-parameter U-Net"] |
| 2.3 Loss | [ENG] BCE + Dice (or Lovász) to handle flood/non-flood imbalance |
| 2.4 Augmentation | [ENG] flips/rotations, speckle-noise injection; no radiometric augmentations that destroy backscatter physics |
| 2.5 Train/val split | [ENG] split by **region/event**, not random tiles, to prevent spatial leakage |
| 2.6 Inference | tile Chennai AOI with overlap, blend, reproject to grid |
| 2.7 Metrics | **IoU, CSI** against 2015 extent [DOC]; [ENG] also precision/recall separately (false floods vs missed floods have different human cost) |
| 2.8 Benchmark | Run Prithvi/Clay as a **comparison**, not default [DOC]; report table U-Net vs FM (accuracy, params, compute/time) |
| 2.9 Optical cross-check | Where S2 is clear-sky, compare water extent to S1 mask [DOC role] |

**Known cost [DOC].** SAR speckle and urban double-bounce → first result scoped to peri-urban + delta wards (see W11).
**Exit gate.** Chennai flood mask + honest accuracy numbers + U-Net-vs-FM table.
**Revisit trigger (ADR-02).** Switch to FM only if it clearly wins on urban scenes.

---

## W3 — Hard-negative suppression: floodwater ≠ paddy ≠ aquaculture (M2, week 4)

**Problem [DOC].** In the Chennai delta, half the "water" a naive model flags is normal paddy and shrimp/aquaculture ponds. Distinguishing *new* water is the credibility test.

**Algorithm** (ADR-03: multi-temporal change detection, Siamese, minus JRC permanent water):

```
floodwater = ( water_post  ∧  ¬JRC_permanent_water )
             ∧ ChangeDetect_Siamese( S1_preEvent_baseline , S1_postEvent ) > τ
             ∧ ¬seasonal_paddy_aquaculture_signature
```

| Step | Detail |
|---|---|
| 3.1 Pre-event baseline | [ENG] median/percentile composite of SAR over a matched seasonal window to capture normal paddy flooding cycle |
| 3.2 Permanent-water subtraction | Subtract JRC Global Surface Water (occurrence/seasonality threshold [ENG], e.g., ≥ 75 % occurrence) |
| 3.3 Siamese change detection | Shared-weight encoder on (pre, post) pair; difference/concat features → decoder → change mask [DOC] |
| 3.4 Output | `floodwater` mask **+ σ** (flagged "NEW floodwater + σ" in Fig 1) |
| 3.5 Evidence artefact | Side-by-side on a paddy/aquaculture zone: baseline false floods vs filtered result [DOC "Done when"] |

**Exit gate.** A visual + quantitative (false-positive area removed) comparison proving removed false floods.

---

## W4 — Exposure fusion (Fuse stage)

Inputs: flood mask (W3), WorldPop/GHSL, OSM graph, buildings, POIs.

| Step | Action |
|---|---|
| 4.1 Settlement units | [ENG] define "ward/settlement" polygons (administrative wards; cluster Open Buildings where OSM/admin is thin) |
| 4.2 Population allocation | Zonal-sum WorldPop per settlement; [ENG] optionally dasymetric refinement using building footprints |
| 4.3 Road graph build | OSMnx → NetworkX `MultiDiGraph`; attributes: highway class, length, speed, bridge/tunnel flag, elevation profile (from DEM) |
| 4.4 Safe-node set | Hospitals, shelters, high-ground nodes (from POIs/DEM) — the destination set for W5 |
| 4.5 Snap | Snap settlement centroids/population to nearest graph node(s); record snap distance as a data-quality flag |
| 4.6 Output | `exposure` bundle consumed by W5 (see W0 contract) |

---

## W5 — Isolation engine (M3, weeks 5–6) — *the signature workflow*

**Concept [DOC].** People are stranded, not just flooded; the escape route floods before the village does. Basis: percolation / dynamic shortest-path, repurposed into a live operational output.

> **Reconstruction note.** The PDF lists four numbered steps beside the diagram, but the right column is cut off. The text below is reconstructed from the visible fragments ("roads… become… edge… settlements… high-…", "Predict edge… time… flood… (from mask… DEM)… rise rate… estimated hour… becomes impassable", "Roll forward… each… remove… failed… reach… nearest… node", "Record… moment… each settlement… disconnected… time-to-isolation"). Intent is clear; exact wording is not.

**Step 1 — Build the graph.** Roads → edges, junctions → nodes; settlements and safe/high-ground nodes (hospitals, shelters) are marked. *(W4)*

**Step 2 — Predict edge-failure time.** For each edge, combine flood mask + DEM to estimate flood depth along the segment; apply an assumed water-rise rate to estimate the **hour the edge becomes impassable**.
- [ENG] `depth_e(t) = max over segment( water_surface(t) − road_elevation )`; `t_fail_e = min{t : depth_e(t) > d_crit}`.
- [ENG] `d_crit` by vehicle class (e.g., ~0.3 m cars, higher for rescue trucks/boats); keep configurable per scenario.
- [ENG] Edges already inside the observed mask at `t_obs` get `t_fail = t_obs` (already failed). Edges with σ high get an interval `[t_lo, t_hi]`, not a point (feeds W6).

**Step 3 — Roll time forward.** At each event time (sorted edge failures), remove failed edges and recompute reachability from each settlement to the nearest safe node (multi-source Dijkstra / BFS on the surviving graph).
- [ENG] Complexity: O(F · (E log V)) naive; use incremental/decremental connectivity or reverse-time union-find (add edges in reverse failure order) for O(E α(V)) over the whole sweep.

**Step 4 — Record the disconnection moment.** For each settlement, `time_to_isolation = min{t : no path to any safe node}` (hours). A settlement already disconnected at `t_obs` has TTI = 0 (already cut off); never-disconnected → ∞ ("not at risk in window").

**Outputs per settlement:** `tti_hours`, `last_viable_path`, `critical_edge` (the bridge/road whose failure isolates it — operationally useful: protect or pre-position there), `pop_exposed`, `access_difficulty`.

**Exit gate [DOC].** Ranked table of Chennai wards by time-to-isolation, **cross-checked against where people were actually stranded**.

---

## W6 — Uncertainty, triage score & verify routing (M4, week 7)

**Uncertainty (ADR-05).** Per-cell confidence via **deep ensembles / MC-dropout**, wrapped in **conformal prediction** for calibrated coverage.

| Step | Detail |
|---|---|
| 6.1 Ensemble | [ENG] N≈5 independently seeded U-Nets, or T≈20 MC-dropout passes → mean `p_flood`, predictive variance `σ²` |
| 6.2 Conformal calibration | [ENG] split-conformal on a held-out calibration set; yields prediction sets with ≥ (1−α) coverage per pixel/region |
| 6.3 Propagate to graph | Pixel σ → per-edge failure-time interval → per-settlement TTI interval (Monte-Carlo over edge-failure draws) |
| 6.4 Confidence scalar | [ENG] settlement `confidence ∈ (0,1]` from TTI interval width and coverage of observation (e.g., cloud/SAR-shadow gaps) |

**Triage score [DOC].**

```
triage_score = population_exposed × urgency(time_to_isolation) × access_difficulty ÷ confidence
```
- `urgency(·)` monotone decreasing in TTI [DOC: low TTI pushes a ward up]; [ENG] e.g., `urgency = 1/(1+TTI/τ)` or exponential decay — choose and document.
- `access_difficulty` [ENG]: derived from remaining-path quality (depth on route, road class, detour length).
- Dividing by `confidence` makes low confidence push the ward toward **"verify first"** rather than silently up or down [DOC].

**Routing rule [DOC/ENG].**
```
if confidence ≥ c*   → action = "go here now"      (ranked by triage_score)
else                 → action = "verify" (drone / human check), keep in queue with flag
```
Choosing `c*` is an operational policy decision (cost of a wasted sortie vs. cost of a wrong "safe").

**Exit gate [DOC].** Output visibly separates "go here now" from "we're not sure — check here."

---

## W7 — Triage dashboard & human decision (M5, week 8)

| Step | Detail |
|---|---|
| 7.1 Serving | FastAPI service exposing ranked queue, per-settlement detail, GeoJSON layers; Docker-packaged [stack: DOC] |
| 7.2 Map UI | Leaflet / deck.gl: flood mask, road graph coloured by failure time, settlement markers sized by population [stack: DOC; styling: ENG] |
| 7.3 Panels | Ranked queue; **countdown timers** (time-to-isolation); confidence badge; action (go/verify) [DOC: "ranked queue, map + timers, confidence"] |
| 7.4 Human-in-the-loop | The system ranks; **a human decides** [DOC]. [ENG] record accept/override + reason for audit and later calibration |
| 7.5 Narrative | One-page story + Chennai 2015 "would have caught it" case study [DOC] |

**Exit gate [DOC].** A stranger understands the rescue order in 30 seconds.

---

## W8 — Validation against Chennai 2015 (cross-cutting)

| Layer validated | Method | Metric / report style |
|---|---|---|
| Flood mask (W2/W3) | Compare to documented 2015 inundation extent | IoU, CSI (quantitative) [DOC] |
| Hard-negative filter (W3) | Paddy/aquaculture zone before/after | False-positive area removed, side-by-side [DOC] |
| Isolation ranking (W5) | Compare ranked wards with documented stranded localities | **Qualitative corroboration, not a precision metric** [DOC — ground truth is fuzzy] |
| System claim (W7) | "Would have flagged the right stranded wards" retrospective | Case-study narrative [DOC] |

[ENG] Add rank-correlation (e.g., Spearman/Kendall) between ranked TTI and a binary/ordinal stranded-locality list, plus recall@k of stranded wards in the top-k queue — reported explicitly as corroboration.

---

## W9 — Stretch: forecast the next step (post-M5)

**Gate [DOC].** Only if M0–M5 are solid. Light **DEM + rainfall forward-spread** so the map shows "now" and the next few hours; labelled as the ambitious extension.

- [ENG] Inputs: current flood mask, DEM, GPM IMERG rainfall. Method: simple flow-routing / HAND-based inundation spread (not a hydrodynamic model).
- Plugs into W5 Step 2 as a better `t_fail` estimator and drives the "scrub forward in time" UI.
- **Exit [DOC]:** the map scrubs forward in time — **or it is cut cleanly with no loose wires.**
- Risk [DOC]: no dense time-series to validate forecasting → keep out of the core claim.

---

## W10 — Decision governance (ADR lifecycle)

All five ADRs are `accepted`; each carries an alternative beaten, evidence, and a cost.

| ADR | Decision | Beat | Cost accepted | Revisit trigger |
|---|---|---|---|---|
| 01 sensing | SAR-first, optical as support | Optical-first | Speckle; urban double-bounce (→ ADR-03 / scope limits) | — |
| 02 model | U-Net baseline before foundation model | Prithvi/Clay default | May leave FM gains unused | FM clearly wins on urban scenes |
| 03 hard problem | Multi-temporal change detection + JRC mask | Single-frame water classification | Needs pre-event baseline | — |
| 04 signature | Time-to-isolation on time-dependent graph | Static flood map | Requires road graph + depth model | — |
| 05 trust | Calibrated uncertainty, routed to human | Confident point predictions | Added compute (ensembles) | — |

[ENG] Workflow: any change to an accepted ADR → new ADR entry (supersedes), re-run W2–W8 affected evaluations, update contracts in W0.

---

## W11 — Delivery control: phase gates & risk defusal

**Phase gates** (each ends in something demonstrable, so any boundary yields a defensible result) [DOC]:

| Gate | Week | Demonstrable artefact |
|---|---|---|
| M0 | 1 | Notebook: pre/post SAR + ground truth |
| M1 | 2–3 | Chennai flood mask + IoU/CSI + U-Net-vs-FM table |
| M2 | 4 | Before/after paddy-aquaculture side-by-side |
| M3 | 5–6 | Ranked wards by time-to-isolation, cross-checked |
| M4 | 7 | "Go now" vs "verify" output |
| M5 | 8 | Dashboard + one-page narrative |
| Stretch | — | Time scrubber, or clean cut |

**Risk → mitigation [DOC]:**

| Risk | Mitigation |
|---|---|
| No dense time-series to validate forecasting | Forecasting is stretch; core = post-event mapping + isolation on a known event |
| Urban SAR (double-bounce) | Scope first result to peri-urban + delta wards; urban = future work |
| "This already exists" pushback | Lead with honest novelty: integration + isolation metric + data-scarce focus |
| Fuzzy isolation ground truth | Qualitative validation vs documented stranded localities; corroboration, not precision |
| Scope creep (quakes, people-detection, rainfall) | One disaster, one city, one metric; everything else parked |

**Proposed stack [DOC]:** Google Earth Engine · Python · PyTorch · segmentation-models-pytorch · rasterio/xarray · NetworkX · OSMnx · GeoPandas · scikit-learn · FastAPI · Leaflet/deck.gl · Docker.

---

## Open items / gaps worth resolving before implementation

1. **Clipped PDF text** (W5 steps 1–4) — confirm wording against the source document.
2. **Undefined parameters in the PDF:** `urgency()` form, `access_difficulty` definition, confidence threshold `c*`, flood-depth threshold `d_crit`, water-rise-rate model, settlement unit definition. All marked [ENG] above and need decisions.
3. **Ground-truth stranded-locality list** for Chennai 2015 is not specified as a dataset; needs sourcing.
4. **Naming:** PDF notes "Isochrone" is a working name (file is spelled `ISOCHROME`).

---

## Implementation status (updated 2026-12-14)

See [README_ISOCHRONE.md](README_ISOCHRONE.md) for how to run each piece.

| ID | Workflow | Status |
|---|---|---|
| W1 | Data acquisition | **Real, no-login** for OSM + terrain (`flood_seg/chennai_real.py`); optional real-SAR via EE needs user login |
| W2 | SAR flood segmentation | **Trained** (U-Net + attention, Bolivia held-out IoU ≈ 0.60; `colab_results/`) |
| W3 | Hard-negative suppression | **Built**, validated on synthetic delta tile (99.5% false floods removed) |
| W4 | Exposure fusion | **Built** on real roads/population/safe nodes (`chennai_pipeline.py`) |
| W5 | Isolation engine | **Built + verified** (matches brute force on 300 graphs); runs on real Chennai graph |
| W6 | Uncertainty + triage | **Built on live graph** — Monte-Carlo (DEM error + rate) → TTI intervals, confidence, GO/VERIFY; conformal + deep-ensemble module too |
| W7 | Dashboard + serving | **Built** — standalone dashboard (GO/VERIFY + time scrubber) + optional FastAPI (`serve.py`) |
| W8 | Chennai 2015 validation | **Qualitative corroboration** — top wards match real 2015 cut-off areas |
| W9 | Forward forecast | **Built** — hour-by-hour inundation + isolation timeline; drives the scrubber |
| W5→W9 | End-to-end on real geography | **Working** without Earth Engine (`python run_all.py`) |

Still pending (both need the user's Google login or a GPU): observed Sentinel-1 SAR for Chennai (replaces the terrain *scenario* with observed flooding) and the Prithvi/Clay foundation-model benchmark table.
