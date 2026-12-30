> **Parked.** Not imported by the pipeline, the research scripts or the web viewer,
> and no reported number depends on it. See `../README.md` for why.

# flood_seg — W2 SAR flood segmentation (Sen1Floods11 -> Chennai)

Plain-PyTorch U-Net / attention U-Net (`model.py`), masked BCE+Dice (`metrics.py`), Sen1Floods11
loader (`data.py`), trainer (`train.py`), tiled large-scene inference with MC-dropout sigma (`infer.py`).

## 1. Get the data (HandLabeled subset, ~1 GB; the full set is ~14 GB — not needed)
    pip install gsutil   # or install the Google Cloud SDK
    gsutil -m rsync -r gs://sen1floods11/v1.1/data/flood_events/HandLabeled  D:/sen1floods11/data/flood_events/HandLabeled
    gsutil -m rsync -r gs://sen1floods11/v1.1/splits/flood_handlabeled       D:/sen1floods11/splits/flood_handlabeled

## 2. Train (GPU strongly recommended; CPU works but is slow)
    python -m flood_seg.train --root D:/sen1floods11 --epochs 40 --attention --out runs/aunet.pt
    python -m flood_seg.train --root D:/sen1floods11 --epochs 40 --out runs/unet.pt          # compare
Reports IoU(CSI)/precision/recall on `valid` and on the held-out **Bolivia** event (no spatial leakage).

## 3. Infer on Chennai (export a 2-band VV/VH dB GeoTIFF from Earth Engine first)
    python -m flood_seg.infer --ckpt runs/unet.pt --sar chennai_post_2015.tif --out chennai_flood.tif
Output bands: p_flood, flood_mask, sigma. Next stages: W3 (JRC + change detection), W6 (uncertainty).

## Verified offline
Synthetic-SAR smoke test: val IoU 1.0; tiled 500x500 inference IoU 1.0 vs truth. Not a real-data result.
