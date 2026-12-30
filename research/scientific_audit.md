# Scientific audit — what Isochrone actually establishes

*Produced by tracing the live code and running it, not from prior documentation. Every claim
is classified and every number is traceable to a command in the research report (§Reproduce).
Date: 2026-12-25. Testbed: Chennai bbox lat 12.95–13.18, lon 80.18–80.30.*

The purpose of this audit is to separate **what the system computes correctly** from **what it
assumes** and **what it has not shown**, so that nothing is claimed beyond the evidence.

---

## 1. The scientific path, input by input

| stage | quantity | classification | how it is actually produced |
|---|---|---|---|
| road network | 122,140 nodes / 139,479 edges | **observed** | OpenStreetMap via Overpass (`chennai_real.py`), disk-cached |
| terrain | per-node ground elevation | **observed (proxy)** | AWS open terrain tiles, z13 (~18 m/px), nearest-pixel sample; bare-earth, not road-deck |
| flood sources | 1,799 nodes | **assumed** | river/canal vertices (OSM) ∪ nodes with elev ≤ 0.5 m (coast) |
| flood field `f` | water-arrival **level (m)** per node | **simulated** | min-max spill-fill: Dijkstra on `max(level, elev[v])` from sources (`flood_threshold`) |
| edge failure time | hours until a road drowns | **simulated/derived** | `et = max(f[u],f[v]) / rate`; level→time by a **constant uniform rise rate** |
| "safe" set | 41,168 nodes (34 %) | **assumed** | `elev ≥ 12 m`; hospitals/shelters unused |
| TTI | hours to lose last route | **derived (algorithm verified)** | reverse-time union-find (`isolation_fast.tti_fast`) |
| MC interval (p10–p90) | per-place TTI spread | **simulated** | 30 draws over DEM N(0,1.5 m) + rate U(0.3,0.8); **not** calibrated |
| confidence | 0–1 | **derived (relabel needed)** | `2·max(p,1−p)−1` = MC *agreement*, not probability |
| GO / VERIFY | label | **derived (sensitive)** | rule over p_isolated & agreement (see §3) |
| forecast timeline | wards/people/area by hour | **simulated** | forward replay of the same scenario |
| "observed" flood | *none ships* | **removed** | a DEM-painted stand-in was tested, changed nothing (176/69 either way), and was deleted along with the observed branch |

**One-line summary:** everything geographic is real; the flood itself is a physically-motivated
*scenario*, not an observation; the isolation algorithm on top is correct; the uncertainty and
GO/VERIFY layers are scenario-derived and parameter-sensitive.

---

## 2. Claims table (the nine specific risks A–I)

Format: **claim → actual implementation → evidence → limitation → corrective action.**

| id | claim as it could be read | actual implementation | evidence | limitation | corrective action (status) |
|---|---|---|---|---|---|
| A | "roads represent Dec 2015" | present-day OSM network | `chennai_real.fetch_roads` (live Overpass) | road layout has changed since 2015 | use OSM history for 2015; **documented**, not fixed |
| B | "historical flood evolution" | a rising-water **scenario** from terrain | `flood_threshold` + constant `rate` | not the observed hydrograph | label all runs "scenario"; real SAR pending (§F12) — **documented** |
| C | "flood extent = depth" | only an *arrival level* per node; no depth | `f` is a level threshold, not a depth field | cannot speak to water depth | treat as extent/timing only — **documented** |
| D | "ground elev = road elev" | bare-earth DEM sampled at node | `sample_dem` nearest pixel | bridges/embankments mis-modelled | bridge mask (Failure Register F1) — **documented** |
| E | "hospital = safe" | safety = `elev ≥ 12 m` only | `solve: safe_mask = elev>=safe_elev` | high ground may be unreachable/unsafe; hospitals unused | relabel "safe"="reachable high ground"; vet shelters — **relabel recommended** |
| F | "model output used as validation" | the shipped "observed" flood is a model/stand-in; internal baseline target is model-generated | `observed.make_demo_sar`; `baseline.py` label note | circular; not external truth | label internal-only; need real SAR + closure records — **documented** |
| G | "calibrated confidence intervals" | MC agreement over a scenario | `conf = 2·max(p,1−p)−1` | not coverage-calibrated | rename to "scenario agreement"; reserve "calibrated" for a tested method — **relabel recommended** |
| H | "hard-negative filter works (99.5 %)" | tested on a **synthetic** delta tile | `uncertainty.demo` / `demo_w3.py` use `SyntheticSAR` | no real-world performance shown | keep "synthetic"; needs real paddy/aquaculture scenes — **documented** |
| I | "operational forecast" | retrospective forward replay of one scenario | `chennai_pipeline` timeline | not a live forecast; perfect future knowledge within the scenario | call it "scenario timeline" — **relabel recommended** |

---

## 3. Specific corrections already confirmed by running the code

1. **`uncertainty.py` is disconnected from the headline.** The conformal / deep-ensemble / MC-dropout
   module operates on `SyntheticSAR` segmentation pixels and is **not imported** by
   `chennai_pipeline`. The per-place intervals come from the inline DEM+rate Monte-Carlo only.
   → Any "conformal coverage" statement applies to a synthetic segmentation demo, not to TTI.

2. **Rank-invariance to rate.** Deterministic TTI order is identical for rate ∈ {0.3, 0.5, 0.8}
   and every TTI scales exactly as 1/rate (ratio 2.667 for 0.3 vs 0.8). → `rate` is a pure time
   rescale; the rise-rate MC dimension changes which places fall inside the 48 h horizon
   (hence p_isolated / GO-VERIFY) but **cannot reorder** the queue.

3. **GO/VERIFY decodes to a p_isolated cut.** In the confident branch `conf = 2·p_iso − 1`, so
   `GO ⇔ p_iso ≥ 0.75`, `VERIFY ⇔ 0.5 ≤ p_iso < 0.75`, else n/a. The label is a threshold on MC
   agreement, with thresholds (0.5 / 0.25 / 0.15-floor) that are **hand-set, not evidence-based**.

4. **The "176 GO / 69 VERIFY" headline is parameter-sensitive.** Isolation count within 48 h
   ranges **141–284** across `safe_elev` 10–14 m and ±1 m DEM bias (`sensitivity.json`). The
   ranking is stable (Spearman ≥ 0.87); the **counts are not a finding**.

5. **The stand-in observed flood is near-redundant** with the terrain scenario (both derive from
   the DEM), so enabling it barely moves the result. Headline runs should default to `observed=None`.

---

## 4. What is firmly established vs not

**Established (evidence in-repo):**
- The isolation algorithm computes the intended max-min / threshold-reachability quantity —
  verified against two independent oracles, 10 edge cases, 3 monotonicity properties
  (`research/verify_solver.py`, all pass).
- On the scenario, connectivity-based ranking and inundation ranking **diverge measurably**,
  most where it matters (early decision times) — `research/baseline.py`.

**Not established:**
- Any historical predictive claim (no observed isolation data; see `historical_evidence.md`).
- Calibrated probabilities or intervals.
- Real-world segmentation / hard-negative performance.
- Operational rescue impact.

→ Defensible headline: *"A verified connectivity model that, in a physical flood scenario on
real Chennai geography, prioritises settlements differently from inundation extent — with the
divergence concentrated in the early-warning window — and whose historical skill is not yet tested."*
