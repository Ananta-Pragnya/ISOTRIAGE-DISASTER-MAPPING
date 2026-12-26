# Isochrone — build status & how to run

Post-flood rescue triage: *"it has flooded — who is cut off, and in what order do we go?"*
Testbed: Chennai, December 2015. This README is the map of what is built, what is real data, and what is still a scenario or pending. The full technical workflow spec is in [ISOCHRONE_WORKFLOWS.md](ISOCHRONE_WORKFLOWS.md).

## TL;DR — what works today

```powershell
python run_all.py          # fetch real data (cached) -> triage -> dashboard, one command, no login
```
or step by step:
```powershell
python -m flood_seg.chennai_pipeline      # real Chennai roads+terrain -> ranked queue + Monte-Carlo confidence + forecast
python -m flood_seg.build_dashboard       # -> chennai_triage_dashboard.html  (open by double-click)
uvicorn flood_seg.serve:app --reload      # optional: REST API + served dashboard (needs: pip install fastapi uvicorn)
```

The pipeline runs **end-to-end on the real Chennai road network and real terrain, with no login and no Earth Engine.**
The dashboard shows 176 confident **GO** wards + 69 **VERIFY** wards, each with a time-to-isolation confidence
interval, and a **time scrubber** that rolls the flood forward hour by hour (W9 forecast).

## What is REAL vs SCENARIO vs PENDING

| Piece | State | Detail |
|---|---|---|
| Road network, hospitals, shelters, rivers, neighbourhoods | **REAL** | OpenStreetMap (122,140 nodes / 139,479 edges), fetched no-login via `chennai_real.py` |
| Terrain (elevation) | **REAL** | AWS open terrain tiles, mosaicked DEM (−4…60 m, median 10 m) |
| Flood extent driving failures | **SCENARIO** | Physical "rising water from rivers+coast" model (`chennai_pipeline.run(rate=…)`). Not observed flooding. |
| Flood segmentation model (W2) | **REAL (trained)** | U-Net + attention U-Net trained on Sen1Floods11, Bolivia held-out IoU ≈ 0.60 (`colab_results/`) |
| Hard-negative filter (W3) | **BUILT, synthetic-validated** | 99.5% of paddy/aquaculture/permanent-water false floods removed on a synthetic delta tile |
| Isolation engine (W5) | **REAL algo, verified** | Reverse-time union-find; matches brute force on 300 + 200 random graphs; runs on the real Chennai graph |
| Uncertainty + triage + verify-routing (W6) | **REAL, on live graph** | Monte-Carlo over DEM error + rise-rate → per-ward TTI interval, p(isolated), confidence, GO vs VERIFY; plus conformal + deep-ensemble segmentation module (`uncertainty.py`) |
| Forward-time forecast (W9) | **BUILT** | Inundation + isolation timeline by hour; drives the dashboard time scrubber |
| Serving layer (W7) | **BUILT** | Standalone HTML dashboard + optional FastAPI (`serve.py`) |
| Observed-SAR flood for Chennai (W3 on real data) | **PENDING** | Needs the user's Google/Earth-Engine login — see `ee_download_chennai.py` + the Colab notebook |
| Foundation-model benchmark (Prithvi/Clay, W2) | **PENDING** | Needs GPU + SAR; U-Net-vs-FM table not yet filled |

**The one thing I cannot do for you:** pull Sentinel-1 SAR for Chennai 2015. Earth Engine requires *your* Google account — that is an auth boundary, not a bug. Everything else now runs without it.

### Swapping in observed SAR flood (the seam is already wired)

The observed-flood path is built and runs today on a **stand-in SAR scene** (synthesized on the real DEM grid) through the **real trained U-Net** — so the chain *U-Net → georeferenced flood raster → road graph → dashboard* is proven. To replace the stand-in with real flooding:

```powershell
# 1. get Chennai Sentinel-1 VV/VH dB GeoTIFF via the EE notebook (your one Google sign-in)
# 2. run the trained U-Net on it -> chennai_real/observed_flood.tif
python -c "from flood_seg.observed import infer_chennai; infer_chennai('chennai_post_2015.tif')"
# 3. re-run — observed flood seeds t=0, the rising-water model forecasts forward
python run_all.py
```

`run_all.py` auto-detects `chennai_real/observed_flood.tif`: wards flooded *now* get TTI 0, the dashboard shows a toggleable **Observed flood (SAR)** layer and a "flooded now" tag. With no observed file it falls back to the terrain scenario. Nothing else changes — one file in, real flood out.

## Validation signal (W8)

The top of the ranked queue — **Velachery, Madipakkam, Adambakkam, Taramani, Perungudi, Foreshore Estate** — are real neighbourhoods that were among the worst cut-off in the actual December 2015 Chennai floods. This is qualitative corroboration on real geography, exactly as the plan framed it (not a precision metric).

## Files

| File | Role | Workflow |
|---|---|---|
| `run_all.py` | one command: fetch → triage → dashboard | all |
| `isolation_engine.py` | time-to-isolation + triage score + urgency | W5/W6 |
| `flood_seg/isolation_fast.py` | fast int solver for Monte-Carlo (verified vs engine) | W5/W6 |
| `flood_seg/chennai_real.py` | fetch real OSM + AWS-DEM (no login) | W1/W4 |
| `flood_seg/chennai_pipeline.py` | flood model → isolation → MC confidence → forecast | W4/W5/W6/W9 |
| `flood_seg/uncertainty.py` | deep ensemble + MC-dropout + conformal | W6 |
| `flood_seg/observed.py` | run trained U-Net on SAR → observed flood raster → graph | W2→W5 |
| `flood_seg/build_dashboard.py` | standalone HTML dashboard (GO/VERIFY + time scrubber + observed layer) | W7/W9 |
| `flood_seg/serve.py` | optional FastAPI service | W7 |
| `flood_seg/model.py` `metrics.py` `data.py` `train.py` `infer.py` | SAR flood segmentation | W2 |
| `flood_seg/hardneg.py` `siamese.py` `demo_w3.py` | floodwater ≠ paddy ≠ aquaculture | W3 |
| `flood_seg/ee_download_chennai.py` + `Isochrone_EE_Download_Colab.ipynb` | optional real-SAR pull (needs your Google login) | W1 |
| `Isochrone_W2_Colab.ipynb` | train segmentation on a free GPU | W2 |
| `colab_results/RESULTS_M1.md` | trained-model metrics table | W2/M1 |

## Reproduce from scratch

```powershell
python -m flood_seg.chennai_real        # re-fetch real data (cached in chennai_real/cache, so reruns are instant)
python -m flood_seg.chennai_pipeline    # run triage
python -m flood_seg.build_dashboard     # build dashboard
python -m flood_seg.demo_w3             # W3 hard-negative proof (synthetic)
```

## Scenario knobs (chennai_pipeline)

- `rate` (m/h): how fast water rises. Higher = shorter TTIs. Default 0.5.
- `safe_elev` (m): ground this high counts as a safe refuge. Default 12.
- Swap the terrain scenario for observed SAR once the EE download is done (see W3 `run_chennai`).

## Discrepancies reconciled this pass

- Removed the dead `ee_export_chennai.py` / `Isochrone_EE_Export_Colab.ipynb` (Drive-export path that kept hitting OAuth-scope errors). Superseded by the no-login `chennai_real.py` for geography and the tiled `ee_download_chennai.py` for optional SAR.
- Dropped the `scipy` dependency in `hardneg.py` (version-mismatched with the installed numpy) for a pure-numpy box filter.
- Fixed real-data bugs found while wiring: UTM bounds error margin, DEM Web-Mercator sampling, float32 `merge` nodata zeroing, and an OSM population mis-tag (metro total on a neighbourhood node).
