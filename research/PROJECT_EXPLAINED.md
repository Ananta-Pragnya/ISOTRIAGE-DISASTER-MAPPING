# Isochrone — complete exam study guide

*Every file, every formula, every algorithm, every important import — explained as what / how / why.
Read top to bottom once; then use §3 (formulas) and §4 (algorithms) as flashcards. Everything here
was read from the live code on 2026-12-25.*

---

## 0. The whole project in 30 seconds

Isochrone answers one question during a flood: **which neighbourhoods will lose their last road to
safe ground, and in what order?** It builds a real road graph of Chennai, simulates (or observes) a
flood that closes roads over time, and computes each neighbourhood's **time-to-isolation (TTI)** — the
hour its last escape route is cut. It then ranks a rescue queue, puts uncertain cases in a "verify"
list, and draws a dashboard with a time slider. The intellectual core is a **reframe**: flooding is
usually "where is the water" (image segmentation); Isochrone makes it "who gets cut off, when" (a
**graph-connectivity / widest-path** problem).

---

## 1. Data-flow (what feeds what)

```
                         ┌─────────────────────── REAL, no login ───────────────────────┐
 OpenStreetMap (roads, hospitals, shelters, rivers, places)  ──►  graph.npz (nodes/edges)
 AWS terrain tiles (DEM)  ──────────────────────────────────►  per-node elevation
                         └───────────────────────────────────────────────────────────────┘
                                                  │
              ┌───────────────────────────────────┼───────────────── OPTIONAL (needs Google login) ──┐
              │                                    │                                                   │
   flood SCENARIO (spill-fill on terrain)   OR   observed SAR flood  ◄── U-Net ◄── Sentinel-1 (Earth Engine)
              │                                    │                           ▲
              └──────────────┬─────────────────────┘                           │  hard-negative filter
                             ▼                                                  │  (flood ≠ paddy ≠ pond)
         per-edge road FAILURE TIME  τ(e) = max(f_u,f_v)/rate                   │
                             ▼
         reverse-time union-find  ──►  TTI per neighbourhood  (the core)
                             ▼
         Monte-Carlo over DEM error + rise rate  ──►  TTI interval, p(isolated), confidence
                             ▼
         GO / VERIFY ranking  +  hour-by-hour forecast timeline
                             ▼
         standalone HTML dashboard  (Leaflet map + time slider)   [optional FastAPI server]
```

**Pipeline entry point:** `run_all.py` → `chennai_real.build()` (fetch) → `chennai_pipeline.run()`
(the science) → `build_dashboard.build()` (the HTML).

---

## 2. The "W" workflow numbers (you'll see W2…W9 in comments)

| tag | meaning | files |
|---|---|---|
| W2 | SAR flood **segmentation** (U-Net) | `model.py`, `data.py`, `metrics.py`, `train.py`, `infer.py` |
| W3 | **hard-negative** suppression (flood ≠ paddy ≠ aquaculture) | `hardneg.py`, `siamese.py`, `demo_w3.py` |
| W4 | **exposure** (real roads + terrain + population) | `chennai_real.py`, `chennai_pipeline.build_static` |
| W5 | **isolation** engine (TTI) | `isolation_engine.py`, `isolation_fast.py` |
| W6 | **uncertainty** + triage (Monte-Carlo, conformal) | `chennai_pipeline.run`, `uncertainty.py` |
| W7 | **serving** (dashboard / API) | `build_dashboard.py`, `serve.py` |
| W9 | **forecast** timeline | `chennai_pipeline.run` (timeline block) |

---

## 3. EVERY formula (consolidated — memorise these)

**F1 — dB normalisation** (`data.py`). SAR backscatter in decibels → 0..1 for the network:
```
norm(x) = (clip(x, −30, 5) − (−30)) / (5 − (−30)) = (clip(x,−30,5) + 30) / 35
```
Why: neural nets train best on ~[0,1]; −30..+5 dB spans water (dark) to urban (bright).

**F2 — segmentation loss** (`metrics.masked_bce_dice`): masked **BCE + soft Dice**.
```
BCE   = mean over valid pixels of  binary_cross_entropy_with_logits(logit, target)
Dice  = 1 − (2·Σ(p·t) + 1) / (Σp + Σt + 1)        p = sigmoid(logit), t = target∈{0,1}
loss  = BCE + w_dice · Dice       (w_dice = 1)
```
Why: floods are a small fraction of pixels (class imbalance). BCE handles per-pixel accuracy; Dice
directly optimises overlap (so the model can't win by predicting "all dry". The "+1" is Laplace
smoothing so Dice is defined when a tile has no flood.

**F3 — pixel scores** (`metrics.scores`): for TP/FP/FN/TN of the flood class,
```
IoU (= CSI) = TP / (TP+FP+FN)      precision = TP/(TP+FP)      recall = TP/(TP+FN)
```
Why IoU is called CSI: in flood science the Critical Success Index *is* intersection-over-union.
Precision and recall are reported separately because a **false flood** wastes a sortie while a
**missed flood** strands people — different costs.

**F4 — spill-fill flood field** (`chennai_pipeline.flood_threshold`). Per node, the water **level**
(metres) at which the flood first reaches it, spreading from rivers/coast over terrain:
```
f(v) = min over paths (source → v) of  max elevation along the path
```
computed by Dijkstra with the relaxation `new_level = max(current_level, elev[v])`. Why max-along-path:
water at level L floods node v iff there is a connected route from a source whose terrain never rises
above L — a "fill to the brim of the lowest barrier" model.

**F5 — road failure time** (`chennai_pipeline.solve`):
```
τ(edge) = max(f[u], f[v]) / rate          (hours; a road drowns when the higher of its two ends floods)
```
Consequence (proved in `sanity_checks.py`): `rate` only **rescales time**, so the TTI *ranking* is
rate-invariant; `rate` matters only for whether a TTI lands inside the forecast horizon.

**F6 — time-to-isolation (THE core)** (`isolation_engine`, `isolation_fast`):
```
TTI(a) = max over escape routes (a → safe) of  min τ(e) along the route     (a widest / max-min path)
```
`TTI = 0` already cut off; `TTI = ∞` never cut off. "Safe" = node with `elev ≥ safe_elev` (12 m).
Why max-min not sum: a neighbourhood survives on its *best* route, and a route dies at its *weakest*
(earliest-drowning) road — so you maximise a bottleneck, which is **not** what shortest-path minimises.

**F7 — urgency** (`isolation_engine.urgency`), a decay that is 1 when cut off now, →0 for far-off:
```
urgency(TTI) = 1 / (1 + TTI / τ)         τ = 6 h (mobilisation timescale);  urgency(∞)=0
```

**F8 — access difficulty** (`chennai_pipeline.access`), low ground is harder to reach:
```
access(elev) = 1 + max(0, (safe_elev − elev)) / safe_elev     (1 on safe ground, up to 2 at sea level)
```

**F9 — triage score** (`isolation_engine.triage_score` / the pipeline's row score):
```
score = population × urgency(TTI) × access / max(confidence, floor)
```
Why divide by confidence: a shakier estimate is bumped up for review, not buried.

**F10 — Monte-Carlo outputs** (`chennai_pipeline.run`). Over `mc` draws of `elev+N(0,σ)` and
`rate~U(lo,hi)`:
```
p_isolated = fraction of draws with TTI ≤ horizon
confidence = 2·max(p_isolated, 1−p_isolated) − 1       (0 at p=0.5 "coin-flip", 1 at p=0 or 1)
tti_p10 / tti_p90 = 10th / 90th percentile of finite TTIs
```
**Important honesty point:** `confidence` is Monte-Carlo *agreement*, **not** a calibrated probability.

**F11 — GO / VERIFY rule** (`chennai_pipeline.run`): decodes (shown in the audit) to
```
GO      ⇔ connected & p_isolated ≥ 0.75      (confident it gets cut off)
VERIFY  ⇔ 0.5 ≤ p_isolated < 0.75            (send a drone/human)
n/a     ⇔ not connected, or p_isolated < 0.25, or no median TTI
```

**F12 — hard-negative flood test** (`hardneg.floodwater`). A dark pixel is **real new flood** only if:
```
flood = dark AND (not permanent water) AND (not habitual) AND (statistically new) AND (not paddy-like)
 dark       : post_dB < −16
 new        : z ≥ 3 and drop ≥ 3 dB,   where drop = μ_baseline − post,  z = drop / sd
 μ, sd      : robust baseline centre/spread,  sd = 1.4826 · MAD   (median abs. deviation)
 permanent  : JRC surface-water occurrence ≥ 75 %
 habitual   : baseline water-frequency ≥ 0.5
 soft score : σ(z − 3) · σ((−16 − post)/1.5) · (1 − freq);   sigma = 2·√(score·(1−score))   (Bernoulli std)
```
Why: open water, paddy fields and aquaculture ponds all look dark in SAR; comparing to a seasonal
baseline removes the ones that are *normally* dark, so only genuinely new water survives.

**F13 — attention gate** (`model.AttentionGate`, Oktay et al.):
```
out = skip ⊙ σ( ψ( ReLU( W_s·skip + W_g·gate ) ) )
```
Why: lets the decoder *re-weight* encoder features, focusing on flood-relevant regions.

**F14 — tiled-inference blend** (`infer.predict_large`): overlapping tiles averaged with a 2-D **Hann
window** `w = hann(T) ⊗ hann(T)`, `output = Σ(pred·w) / Σw`. Why: kills visible seams between tiles.

**F15 — split conformal** (`uncertainty.conformal_threshold`): with nonconformity `1 − p(true class)`,
```
q = quantile( nonconformities, ceil((n+1)(1−α)) / n );   pixel "confident" if max(p,1−p) ≥ 1 − q
```
gives ≥ (1−α) coverage **if** calibration and test data are exchangeable. (In the repo it is only run
on *synthetic* data, so the guarantee is in-distribution only.)

**F16 — research statistics** (`research/baseline.py`, hand-rolled so every number is transparent):
```
Spearman ρ = Pearson correlation computed on the ranks of the two variables
ROC-AUC   = P(score of a positive > score of a negative)  (Mann–Whitney form, ties = 0.5)
Average precision = Σ precision(k)·Δrecall(k) over the score-sorted list
```

---

## 4. EVERY algorithm (consolidated)

| algorithm | where | one-line why |
|---|---|---|
| **Dijkstra (priority queue)** | `flood_threshold` | cheapest "max elevation barrier" path from flood sources = spill-fill level |
| **Union-Find / DSU with path-halving** | `isolation_engine`, `isolation_fast`, `widest_path_exercise` | fast "are these in the same connected group?" while repeatedly merging |
| **Reverse-time processing** | the TTI solvers | add roads back latest-failing-first; first reconnection = TTI (turns many deletions into cheap merges) |
| **BFS flood-fill** | reachability check; verify oracle | "can this ward EVER reach safe ground with all roads?" |
| **Monte-Carlo sampling** | `chennai_pipeline.run` | propagate DEM + rate uncertainty into TTI intervals |
| **U-Net (encoder–decoder + skips)** | `model.py` | per-pixel flood segmentation; skips keep fine detail |
| **Attention U-Net** | `model.AttentionGate` | gate skip features by decoder context |
| **Siamese change detection** | `siamese.py` | compare pre/post SAR via shared encoder + |difference| |
| **Robust statistics (median, MAD)** | `hardneg.py` | baseline centre/spread resistant to the odd flooded frame |
| **Separable box filter (cumsum)** | `hardneg.uniform_filter` | parcel-level smoothing without SciPy |
| **Tiled inference + Hann blending** | `infer.predict_large` | run a big GeoTIFF through a small net, seamlessly |
| **OneCycleLR + AdamW** | `train.py` | LR warmup/anneal; stops the net collapsing to "all flood" |
| **Split conformal prediction** | `uncertainty.py` | coverage-guaranteed confident/verify split |
| **k-d tree radius query (cKDTree)** | `research/baseline.py` | "road nodes within 500 m of this place" fast |
| **Krüger series UTM projection** | `ee_download_chennai._utm44` | lon/lat → metres with no geo dependency, so tiles align |

---

## 5. File-by-file

### GROUP A — the isolation core (the exam centrepiece)

**`isolation_engine.py`** — *reference* TTI engine + triage scoring.
- **What:** `time_to_isolation(nodes, edges, settlements, safe_nodes)` → `{settlement: TTI}`; plus
  `urgency`, `triage_score`, `rank_queue`.
- **How:** builds a DSU, pre-marks safe nodes, sorts edges by **descending** `t_fail`, adds them in
  groups of equal time, and the moment a settlement's component contains a safe node it records that
  time as the TTI (F6/Prop in `math_formulation.md`). `urgency` = F7, `triage_score` = F9,
  `rank_queue` splits GO (confidence ≥ c_star) from VERIFY and sorts by score.
- **Why:** clean, readable ground truth; the fast version is checked against it.
- **Imports:** `math` (INF), `dataclasses.dataclass` (the frozen `Edge`).

**`flood_seg/isolation_fast.py`** — *fast* TTI for the 122 k-node graph.
- **What:** `tti_fast(n_nodes, eu, ev, et, safe_mask, query_nodes)`; same answer as the engine.
- **How:** identical reverse-time union-find but on **integer NumPy arrays** with a single
  **super-sink** node wired to every safe node (so "reached safe" = "same component as the sink"),
  avoiding rebuilding 140 k `Edge` objects on every Monte-Carlo call. Uses `np.argsort(-et)` to order
  edges, path-halving `find`.
- **Why:** it's called ~30× inside the MC loop; speed matters (measured 2.37 s/solve).
- **Imports:** `numpy`. The `__main__` block cross-checks against `isolation_engine` on 200 graphs.

**`widest_path_exercise.py`** — the **teaching** version (the one you own).
- **What:** the same algorithm with the `DSU.union` merge written by the student.
- **How:** `union` now does `self.p[ra] = rb` (attach one group under the other) and
  `self.safe[rb] = self.safe[rb] or self.safe[ra]` (merged group is safe if either side was). Runs
  against the WardA/B/C/D example and asserts TTI = 4/2/0/∞.
- **Why:** proves the student can derive the core, not just run AI code. `sanity_checks.py` confirms
  it matches the verified engine on 300 random graphs.
- **Imports:** `math`.

### GROUP B — real-data pipeline

**`flood_seg/chennai_real.py`** — W4 data acquisition (no login).
- **What:** `build()` writes `chennai_real/graph.npz` (coords, elev, edges, oneway, class),
  `features.json` (hospitals/shelters/places), `rivers.json`, `dem.tif`.
- **How:** queries **OpenStreetMap** via Overpass mirrors for roads/points/rivers (disk-cached so a
  rerun never refetches); downloads **AWS open DEM** tiles (`elevation-tiles-prod`, Web-Mercator z13),
  mosaics them (`rasterio.merge`), and samples elevation at each road node (reproject lon/lat → tile
  CRS, nearest pixel). Edge lengths via the **haversine** formula `_hav`. Node set is compressed to
  only those used by road ways and reindexed 0…N−1.
- **Why:** makes the whole thing run on *real* Chennai geography with zero credentials — the project's
  reproducibility backbone.
- **Imports:** `requests` (HTTP), `numpy`, `rasterio` (+ `.merge`, `.warp`), `math`, `json/os/time`.

**`flood_seg/chennai_pipeline.py`** — W4+W5+W6+W9, the orchestrator.
- **What:** `build_static()` loads the graph and snaps places/sources to nodes; `flood_threshold()` is
  the spill-fill (F4); `solve()` turns the flood field into `τ` (F5) and calls `tti_fast`; `run()` does
  the deterministic solve + Monte-Carlo + GO/VERIFY + forecast and writes `triage.json`.
- **How:** sources = river vertices ∪ coast nodes (`elev ≤ 0.5`). `safe_mask = elev ≥ 12`. MC loop
  perturbs elevation `+N(0,1.5 m)` and rate `~U(0.3,0.8)`; aggregates to p_isolated / confidence /
  percentiles (F10). A BFS marks structurally-unreachable places (`status = no_road_to_safe`). The
  forecast loops hours 1…48 counting isolated wards/people and `flooded_node_frac = (f0 ≤ rate·h)`.
- **Why:** single place that converts geography + a flood assumption into a ranked, uncertainty-aware
  queue.
- **Imports:** `numpy`, `heapq` (Dijkstra), `collections.deque` (BFS), `json`; reuses `urgency, INF`
  and `tti_fast`.

**`flood_seg/observed.py`** — wire observed SAR flooding into the graph.
- **What:** `make_demo_sar()` (STAND-IN), `infer_chennai()` (real U-Net step), `sample_observed()`
  (per-node p_flood/mask/sigma).
- **How:** `make_demo_sar` paints a synthetic 2-band SAR where `elev < 2.5 m` reads flood-like — a
  clearly-labelled placeholder. `infer_chennai` runs the trained U-Net over a real SAR GeoTIFF to a
  georeferenced `observed_flood.tif`. `sample_observed` reprojects node lon/lat into the raster CRS and
  reads the nearest pixel, giving `obs_wet` nodes that the pipeline seeds at TTI 0.
- **Why:** the seam for swapping the *scenario* flood for an *observed* one. Today the shipped
  `observed_flood.tif` is the DEM stand-in → near-redundant with the terrain scenario (see audit).
- **Imports:** `numpy`, `rasterio` (+ `.warp`), reuses `data.normalise/add_ratio_channel`, lazy
  `torch` + `model.UNet`.

**`flood_seg/build_dashboard.py`** — W7 standalone HTML.
- **What:** `build()` inlines `triage.json` into one self-contained HTML file.
- **How:** a big HTML/JS `TEMPLATE` with placeholders (`__DATA__`, `__RATE__`, `__HZ__`, `__NN__`)
  filled by string replacement; **Leaflet** draws a dark map, circle markers sized by population and
  coloured by TTI, a **time slider** that re-styles markers and recomputes KPIs per hour, and GO/VERIFY
  tabs. No server needed.
- **Why:** lets a non-technical person explore the triage; the slider visualises the W9 forecast.
- **Imports:** `json` only (everything else is browser-side Leaflet from a CDN).

**`flood_seg/serve.py`** — optional FastAPI wrapper.
- **What:** endpoints `/` (dashboard), `/triage` (JSON), `/recompute?rate=&mc=&safe_elev=` (rerun),
  `/ward/{name}`.
- **How:** thin FastAPI app; `/recompute` calls `chennai_pipeline.run` then `build_dashboard.build`.
  Guarded so importing without FastAPI installed doesn't crash.
- **Why:** turns the static output into a live, re-runnable service.
- **Imports:** `fastapi` (optional), `json/os`.

**`run_all.py`** — one-command reproduction.
- **What / How:** if `graph.npz` is missing, fetch; use `observed_flood.tif` if present else scenario;
  run the pipeline; build the dashboard. **Why:** the single command a reviewer runs.
- **Imports:** `flood_seg.{chennai_real, chennai_pipeline, build_dashboard}`.

### GROUP C — SAR segmentation (W2)

**`flood_seg/model.py`** — the neural network.
- **What:** `UNet(in_ch, base, depth, attention, p_drop)` + `AttentionGate`.
- **How:** encoder = repeated `_block` (two 3×3 conv → BatchNorm → ReLU, optional Dropout2d) with
  max-pool halving resolution; decoder = transposed-conv upsampling, concatenate the matching encoder
  **skip** (optionally attention-gated, F13), another block; a 1×1 `head` outputs one logit per pixel.
- **Why:** U-Net is the standard segmentation architecture; skips recover spatial detail lost to
  pooling; dropout stays on at inference for MC-dropout uncertainty.
- **Imports:** `torch`, `torch.nn`, `torch.nn.functional`.

**`flood_seg/data.py`** — datasets + normalisation.
- **What:** `normalise` (F1), `add_ratio_channel` (VV−VH 3rd band), `Sen1Floods11` (real loader),
  `SyntheticSAR` (offline fake).
- **How:** `Sen1Floods11` reads CSV splits and VV/VH + label GeoTIFFs; label convention **1 flood /
  0 dry / −1 no-data**; random crop + **geometric-only** augmentation (rotate/flip — never radiometric,
  which would corrupt backscatter physics). `bolivia` split is a **held-out event** = honest
  out-of-region test. `SyntheticSAR` makes dark blobs = flood for a no-download smoke test.
- **Why:** clean train/val/held-out separation is what makes the reported IoU credible.
- **Imports:** `numpy`, `torch`, `torch.utils.data.Dataset`, `csv/os`, lazy `rasterio`.

**`flood_seg/metrics.py`** — loss + scores (F2, F3). **Imports:** `torch`, `torch.nn.functional`.

**`flood_seg/train.py`** — training loop.
- **What / How:** AdamW + **OneCycleLR** (comment notes plain Adam plateaus at "all flood"); trains on
  Sen1Floods11 (or synthetic), checkpoints on best **val IoU**, finally reports val + **Bolivia
  held-out**. **Why:** standard, reproducible training with an honest held-out metric.
- **Imports:** `torch`, `DataLoader`, the `data/metrics/model` modules, `argparse/json/time`.

**`flood_seg/infer.py`** — tiled inference (F14, MC-dropout). **Imports:** `torch`, `numpy`,
`argparse`, lazy `rasterio`, reuses `data`/`model`.

### GROUP D — hard-negative / change detection (W3)

**`flood_seg/hardneg.py`** — the flood≠paddy≠pond filter (F12).
- **What:** `floodwater(...)` returns mask + soft score + sigma + parts; `baseline_stats`,
  `naive_water`, `removed_false_floods`, `uniform_filter`, plus Chennai loaders.
- **How:** robust baseline (median, MAD→sd, smoothed water-frequency); a pixel is confident flood only
  if dark & new & not-permanent & not-habitual & not-paddy; **ambiguous** paddy-like cases are *not
  decided silently* — they go to "verify" with high sigma. `uniform_filter` is a pure-NumPy
  cumulative-sum box mean (no SciPy).
- **Why:** a single-frame "dark = flood" classifier floods the map with false positives over deltas;
  this is the domain-knowledge layer that beats it. Validated only on a **synthetic** tile so far.
- **Imports:** `numpy`, `dataclasses`.

**`flood_seg/siamese.py`** — Siamese change-detection U-Net.
- **What / How:** shared encoder runs on pre and post SAR; decoder sees `|f_pre − f_post|` plus `f_post`
  at each scale. **Why:** change detection is more robust than single-date, but needs bi-temporal
  labels (not in Sen1Floods11), so it's a refinement path. **Imports:** `torch`, reuses `model._block`.

**`flood_seg/demo_w3.py`** — synthetic delta proof.
- **What / How:** builds a 256×256 scene with lake/paddy/aquaculture/true-flood zones, runs
  `naive_water` vs `floodwater`, prints % false-flood removed per zone, and overfits the Siamese net for
  60 steps as a shape smoke-test. **Why:** demonstrates (on synthetic data) that W3 removes the
  habitual-water false positives. **Imports:** `numpy`, `torch`, the `hardneg`/`siamese` modules.

### GROUP E — uncertainty (W6)

**`flood_seg/uncertainty.py`** — ensemble + MC-dropout + conformal (F15).
- **What / How:** `load_ensemble`/`ensemble_predict` average several checkpoints (mean = p_flood,
  std = epistemic uncertainty); `conformal_threshold`/`apply_conformal` do split conformal.
- **Why:** principled "confident vs send-to-verify" at the pixel level. **Key audit fact:** this module
  is **NOT imported by `chennai_pipeline`** — the per-ward intervals come from the pipeline's own DEM+rate
  Monte-Carlo, and the conformal demo runs on **synthetic** data only. **Imports:** `numpy`, `torch`,
  `model.UNet`.

### GROUP F — Earth Engine (optional, needs the user's Google login)

**`flood_seg/ee_download_chennai.py`** — pull real Chennai 2015 Sentinel-1 + context.
- **What / How:** defines S1 (`COPERNICUS/S1_GRD`), baseline stats (median/robust-sd/water-freq),
  JRC surface water, Copernicus DEM, WorldPop; tiles the AOI on a **UTM-44N** grid (`_utm44`, Krüger
  series), downloads each tile via `getDownloadURL` (ThreadPool), stitches to GeoTIFFs, zips. `probe()`
  self-tests each EE step so you see exactly which one fails.
- **Why:** produces the *observed* inputs that `hardneg`/`observed` consume. Needs Google auth → I can't
  run it. **Imports:** `ee` (Earth Engine), `requests`, `numpy`, lazy `rasterio`, `concurrent.futures`.

### GROUP G — the research layer (what this study added)

| file | what it establishes |
|---|---|
| `research/verify_solver.py` | solver correctness vs 2 independent oracles + 10 edge cases + 3 monotonicity laws |
| `research/baseline.py` | STUDY 1: TTI ranking vs inundation-extent ranking; decision-time sweep; disagreement sets; 2 figures |
| `research/sensitivity.py` | ranking vs counts under safe_elev / DEM bias / rate; rank-stability figure |
| `research/sanity_checks.py` | plain-language: teaching solver == engine (300 graphs); rate-invariance; extent-improves-with-time |
| `research/scientific_audit.md` | claims table (risks A–I): observed vs assumed vs simulated |
| `research/math_formulation.md` | TTI definition, proof, assumptions |
| `research/historical_evidence.md` | Dec-2015 sources + schema + why validation is blocked |
| `research/failure_register.md` | 12 concrete failure modes with instances |
| `research/technical_brief.md`, `research_report.md`, `learning_guide.md`, `defense_cheatsheet.md` | write-ups + your study/defence material |

*Full detail on these is in each file; the method/statistics they use are F6, F16 and §4.*

### Data artifacts (not code, but you should know them)

- `chennai_real/graph.npz` — arrays: `coords(122140,2)`, `elev(122140)`, `edges(139479,3)` =(u,v,length_m),
  `edge_oneway`, `edge_class`.
- `chennai_real/features.json` — 595 hospitals, 7 shelters, 387 places (only 4 with a real population tag).
- `chennai_real/triage.json` — the pipeline output the dashboard reads.
- `chennai_real/dem.tif`, `rivers.json`, `observed_flood.tif` (stand-in), `_demo_sar.tif`.
- `colab_results/*.pt` + `*_metrics.json` — trained U-Net / attention-U-Net weights and their scores.
- `runs/` — synthetic smoke-test outputs.

---

## 6. Imports — what each third-party library is for

- **numpy** — all array maths (graph arrays, flood field, MC).
- **torch / torch.nn / torch.nn.functional** — the neural networks (U-Net, Siamese), training, inference.
- **rasterio** (+ `.merge`, `.warp`, `.io.MemoryFile`) — read/write/mosaic/reproject GeoTIFF rasters (DEM, SAR).
- **requests** — HTTP for OSM Overpass and AWS/Earth-Engine tile downloads.
- **networkx** — *only in `verify_solver.py`*, as an independent connectivity oracle.
- **scipy.spatial.cKDTree** — fast radius search in `baseline.py` (places ↔ nearby road nodes).
- **matplotlib** — the research figures.
- **ee** — Google Earth Engine client (optional SAR pull).
- **fastapi / uvicorn** — optional serving.
- **heapq** — binary heap behind Dijkstra in `flood_threshold`.
- **collections.deque / defaultdict** — BFS queue and adjacency lists.
- **dataclasses** — the `Edge` and `HardNegConfig` records.

---

## 7. Likely exam questions (broad — see `defense_cheatsheet.md` for the core-algorithm 10)

1. **Walk the data flow** from OSM to the dashboard, naming the file at each arrow (use §1).
2. **Why a graph problem, not an image problem?** Segmentation answers "where is water"; triage needs
   "who loses their last route" — connectivity. (The reframe.)
3. **Derive TTI** and prove the reverse-time union-find computes it (F6 + `math_formulation.md`).
4. **Why Dice *and* BCE** in the loss? (class imbalance; Dice optimises overlap directly — F2.)
5. **What is IoU/CSI, precision, recall** and why report precision/recall separately? (F3; asymmetric costs.)
6. **How does the hard-negative filter tell flood from paddy?** (baseline comparison; F12.)
7. **Where does uncertainty come from in the headline numbers?** (DEM+rate Monte-Carlo in the pipeline —
   *not* `uncertainty.py`, which is synthetic-only.)
8. **What is "safe" in the model?** elevation ≥ 12 m (not hospitals) — and why that's a sensitivity.
9. **Attention gate / skip connections** — what do they do in the U-Net? (F13; detail recovery.)
10. **Tiled inference** — why Hann-window blending? (seam removal — F14.)
11. **What's real vs simulated vs untested?** (§8 — the honesty map.)
12. **If asked to improve one thing:** real Sentinel-1 via Earth Engine to replace the scenario flood.

---

## 8. The honesty map (say this, don't overclaim)

| layer | status |
|---|---|
| road graph, terrain, hospitals, rivers | **REAL** (OSM + AWS DEM, no login) |
| flood that closes the roads | **SCENARIO** (spill-fill on terrain); real SAR pending a Google login |
| the `observed_flood.tif` shipped today | **STAND-IN** (painted from the DEM), near-redundant with the scenario |
| isolation algorithm (TTI) | **VERIFIED CORRECT** (2 oracles, 10 cases, monotonicity, 300+500 graphs) |
| TTI *ranking* | robust to parameters |
| GO/VERIFY *count* ("176/69") | **fragile** (141–284 across plausible settings) → quote the ranking |
| per-ward confidence / intervals | scenario spread, **not calibrated** |
| U-Net flood accuracy (IoU≈0.6, recall≈0.7) | **REAL but on Bolivia**, not Chennai; ~30 % of flood pixels missed |
| hard-negative 99.5 % removal | **SYNTHETIC** tile only |
| historical skill vs Dec 2015 | **NOT validated** — data needed is named in `historical_evidence.md` |
| rescue/operational impact | **UNTESTED** |

**The one sentence:** *a verified connectivity model that, on a flood scenario over real Chennai roads,
prioritises neighbourhoods differently from flood-extent — most in the early-warning window — and whose
real-world accuracy is not yet tested.*
