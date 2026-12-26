# Isochrone — technical research report

*A connectivity-based view of flood triage, audited and tested on real Chennai geography.
This report distinguishes four things that are often conflated: (1) algorithm correctness,
(2) scenario behaviour, (3) historical evidence, (4) operational claims that remain untested.*

Author: (student). Assistant engineering/audit: AI-assisted (see §9, Integrity).
Date: 2026-12-25.

---

## 1. Motivation and research question

Flood response is usually framed as inundation mapping: *where is the water, and how deep?*
That is a remote-sensing problem and it answers "how badly is this area flooded." It does not
directly answer the question a rescue coordinator actually faces: **which communities are about
to lose every road out, and in what order?** Isochrone reframes triage as a **temporal
network-connectivity** problem and tests whether that reframe adds information over inundation
extent.

> **RQ.** Under the same flood scenario and modelling assumptions, does ranking settlements by
> time-to-isolation (temporal connectivity) differ from — and in the early-warning window,
> improve on — ranking them by local inundation extent?

## 2. Method

**Time-to-isolation (TTI).** For each settlement access node `a`, `TTI(a)` is the last hour it
can still reach safe high ground. It is a maximum-bottleneck (widest-path) quantity solved by a
reverse-time union-find in one near-linear sweep over all settlements. Full definitions, a proof
of correctness, and the assumptions are in [`math_formulation.md`](math_formulation.md).

**Pipeline (real data, no login).** OSM roads + AWS DEM → spill-fill flood field `f` (water
arrival *level* per node) → edge failure times `τ = max(f_u,f_v)/rate` → reverse-time TTI →
Monte-Carlo over DEM error + rise-rate → GO/VERIFY → forward scenario timeline. Scale verified
from the data: **122,140 nodes, 139,479 edges, 1,799 flood sources, 387 settlement points**
(of which only 4 carry a real OSM population tag — the rest use a per-type constant, a caveat
for any population-weighted score).

## 3. Algorithm correctness (ESTABLISHED)

The two in-repo solvers (`isolation_engine.py`, `flood_seg/isolation_fast.py`) are the same
reverse-time idea, so the pre-existing check (`fast == engine`, 200 graphs) only proves internal
consistency. We added an **independent** verification, [`verify_solver.py`](verify_solver.py):

- a per-threshold fresh-BFS oracle and a NetworkX oracle (a different algorithmic family);
- 500 random graphs: all four methods agree on every settlement;
- 10 hand-built edge cases incl. *longer-route-survives* (the max-min vs shortest-path
  distinction), parallel edges, equal times, multiple destinations, disconnection, INF/never,
  late-finite (censoring), multi-access;
- 3 monotonicity properties (delaying a closure, adding a road, or adding a destination can never
  make isolation *earlier*): no violations in 200 trials.

**Result: `ALL CHECKS PASSED`.** The engine computes the intended quantity. This is a correctness
claim about the algorithm given `τ`; it is independent of whether `τ` matches reality.

## 4. Scenario behaviour vs an inundation baseline (MEASURED)

[`baseline.py`](baseline.py), STUDY 1 (scenario only). Inundation baselines are built from the
*same* flood field, so only the decision rule differs. Cohort: 386 places reachable to safe
ground; 208 isolated within 48 h.

- **Rank agreement** (TTI-urgency vs decision-time inundation extent, buffer 500 m, t_d = 12 h):
  Spearman **+0.67**, top-20 Jaccard **0.67** — substantial but far from identical.
- **Decision-time sweep** — how well local extent predicts eventual isolation as the snapshot gets
  later (closer to full information):

  | t_d | water level | mean local inundation | AUC vs isolation | Spearman |
  |---|---|---|---|---|
  | 3 h | 1.5 m | 0.01 | 0.611 | +0.548 |
  | 6 h | 3.0 m | 0.02 | 0.632 | +0.592 |
  | 12 h | 6.0 m | 0.09 | 0.724 | +0.669 |
  | 24 h | 12 m | 0.50 | **0.929** | +0.865 |

  **Interpretation:** flood extent only becomes a strong isolation predictor once the flood is
  nearly complete (24 h). In the early-warning window (≤ 6 h), where triage decisions are made,
  extent is weak (AUC ≈ 0.61) and the connectivity view carries the extra signal.
- **Extent saturates.** At the 48 h horizon the water level is 24 m and submerges essentially the
  whole bbox (median elevation 10 m), so horizon-extent is ≈ 1.0 everywhere (Spearman 0.11,
  AUC 0.53 — uninformative). When "will it flood" is near-constant, *when it is cut off* is the
  only discriminating signal — the argument for the reframe, shown empirically.
- **Disagreement set (the payload).** At t_d = 12 h, 4 of the top-20 are **network-only urgent**
  (e.g. Govindan/Stanley/Swaminathan/Udhayam Nagar: ~50 % local inundation but soonest isolated),
  and 4 are **extent-only** (industrial colonies ~70–96 % flooded that keep a route out). Figures:
  `results/fig_tti_vs_inundation.png`, `results/fig_rank_agreement.png`.

This is an **internal** evaluation: the isolation label is produced by the same closure model TTI
uses, so strong TTI numbers here are expected and prove nothing about reality. The informative
content is the *gap* local extent leaves, not an accuracy score.

## 5. Sensitivity (MEASURED) and failure modes

[`sensitivity.py`](sensitivity.py), [`failure_register.md`](failure_register.md):

- **Ranking robust, counts fragile.** Spearman ≥ 0.87 and top-20 Jaccard ≥ 0.90 across
  `safe_elev` 10–14 m and ±1 m DEM bias — but the 48 h isolation count swings **141 → 284**. The
  "176 GO / 69 VERIFY" headline is one draw from a parameter-sensitive distribution, not a finding.
- **Rate-invariance** confirmed exactly (Spearman 1.000): `rate` is a pure time rescale.
- **Top-20 stability:** only ~10 places are *always* top-20 under ±1.5 m DEM error; ~19 form a
  volatile fringe (`results/fig_rank_stability.png`). Publish rank intervals, not a hard list.
- Twelve catalogued failure modes with concrete instances: bridge/bare-earth elevation (F1),
  boundary-induced isolation (F2: Srinivasa/Sai Nagar <200 m from the box edge), mis-snapping
  (F3: Perungudi's node is 200 m away), the `safe_elev` threshold flip (F4), unused shelters (F5),
  monotone-flood (F9), one-way streets (F10), NaN elevations as sources (F11), stand-in SAR (F12).

## 6. Historical evidence (COLLECTED; VALIDATION OPEN)

[`historical_evidence.md`](historical_evidence.md). Independently sourced Dec 2015 records
(government CAG audit, CWC bulletin, NRSC/Bhuvan and IWMI satellite extent maps, contemporaneous
reporting) corroborate the *geography* qualitatively: Velachery (GO), Royapettah (GO),
Kotturpuram / Saidapet / T Nagar (verify) are flagged; the Saidapet-bridge cutoff is a genuine
road-severance record. But:

- no public dataset gives **which roads closed when** (hour-level isolation times), so **timing
  cannot be validated** and no precision/recall is defensible;
- the worst-hit suburbs (Tambaram, Mudichur) are **outside the study box**;
- the model **under-calls** two Adyar-breach neighbourhoods (Nandanam, Jafferkhanpet) that sit
  just above the 12 m safe threshold — a concrete, parameter-linked miss.

The precise data needed to unblock validation is listed in `historical_evidence.md §6`. Until
then the historical question stays open and is reported as such.

## 7. Operational claims (UNTESTED)

No rescue-impact, no isolation-time accuracy, no calibrated probabilities. "Safe" = reachable high
ground, not a vetted shelter. "Confidence" = Monte-Carlo agreement, not coverage. The forward
timeline is a scenario replay, not a live forecast. These are stated as limitations, not results.

## 8. Reproduce

Environment: Python 3.12.6; numpy 2.5.5, scipy 1.13.0, networkx 3.6.1, rasterio 1.5.2,
pandas 3.0.0, matplotlib 3.11.0, Windows 11. (numpy 2.5 > scipy 1.13's tested ceiling — a benign
warning; all stats here are hand-rolled, not scipy, so unaffected.)

```
# fetch (cached) + full pipeline + dashboard (defaults to observed=None after this audit)
python run_all.py
# research artifacts (each prints a report and writes to research/results/)
python research/verify_solver.py        # ~20 s   algorithm correctness
python research/baseline.py             # ~30 s   STUDY 1 scenario comparison + 2 figures
python research/sensitivity.py          # ~115 s  parameter sweeps + stability figure
```
Determinism: all Monte-Carlo uses fixed seeds (`seed=0`). Inputs are disk-cached under
`chennai_real/` (OSM JSON, DEM tiles, `graph.npz`). Per-run outputs: `research/results/*.json`.
One deterministic TTI solve ≈ 2.4 s on the 122k-node graph (sort 0.013 s, flood field 0.29 s,
union-find sweep 2.37 s).

## 9. Integrity

The original codebase was built with substantial AI assistance, and this audit/research layer is
AI-assisted engineering. That is a constraint, not a footnote: the student owns the *ideas and
findings* (the reframe, the proof, the baseline design and its honest interpretation, the failure
modes), demonstrated by being able to derive the max-min/union-find result at a whiteboard and to
explain every limitation above. The one algorithmic step deliberately left for the student to
implement personally is the union-find merge in `widest_path_exercise.py` (see
[`learning_guide.md`](learning_guide.md)); AI-written code is not represented as evidence of the
student's understanding.

## 10. The three next actions, ranked by research value

1. **Wire the real Dec 2015 Sentinel-1 SAR** (Earth Engine export → trained U-Net →
   `observed_flood.tif`) and re-run the baseline on an *observed* flood field. This is the single
   step that turns Study 1 into a partial Study 2 (tests the flood input against reality).
2. **Assemble a small, hand-curated road-closure evidence set** (GCC/Highways/Traffic-Police
   records + dated reporting) with the schema in `historical_evidence.md`, for an honest
   retrieval summary over the in-box city core — the highest-authenticity artifact a student can
   personally build.
3. **Replace the single `safe_elev` cut with vetted destinations and report rank intervals**
   instead of a GO/VERIFY count, closing the most consequential sensitivity (F4/F8).
