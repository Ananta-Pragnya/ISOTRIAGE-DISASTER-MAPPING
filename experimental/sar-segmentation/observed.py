"""Wire observed SAR flooding into the triage pipeline (W2 -> W3/W5).

The REAL path (after the user's EE sign-in):
  1. Export Chennai Sentinel-1 (Isochrone_EE_Download_Colab.ipynb) -> a 2-band VV/VH dB GeoTIFF.
  2. infer_chennai(sar_tif, 'colab_results/unet.pt') -> chennai_real/observed_flood.tif  (p_flood, mask, sigma)
  3. chennai_pipeline.run(observed='chennai_real/observed_flood.tif')  -> observed flood seeds t=0, rising-water forecasts forward.

Until then, make_demo_sar() builds a clearly-labelled STAND-IN SAR tile on the real Chennai DEM grid so the
whole seam (trained U-Net -> georeferenced flood raster -> road graph -> dashboard) runs on the real weights.
"""
from __future__ import annotations
import numpy as np
import rasterio
from .data import normalise, add_ratio_channel


def make_demo_sar(dem_path="chennai_real/dem.tif", out="chennai_real/_demo_sar.tif", flood_below_m=2.5, seed=0):
    """STAND-IN ONLY: synthesize a 2-band VV/VH dB SAR scene on the DEM grid; low ground reads flood-like."""
    rng = np.random.default_rng(seed)
    with rasterio.open(dem_path) as d:
        elev = d.read(1).astype("float32"); prof = d.profile
    flood = elev < flood_below_m
    vv = np.where(flood, -22.0, -9.0).astype("float32") + (rng.gamma(4, 1, elev.shape) * 0.9 - 3.6)
    vh = np.where(flood, -28.0, -15.0).astype("float32") + (rng.gamma(4, 1, elev.shape) * 0.9 - 3.6)
    prof.update(count=2, dtype="float32", nodata=None)
    with rasterio.open(out, "w", **prof) as o:
        o.write(vv, 1); o.write(vh, 2); o.descriptions = ("VV", "VH")
    print(f"demo SAR -> {out} (STAND-IN; flood where elev<{flood_below_m} m)  shape {elev.shape}")
    return out


def infer_chennai(sar_path, ckpt="colab_results/unet.pt", out="chennai_real/observed_flood.tif", mc=5, thr=0.5):
    """Run the TRAINED U-Net over a Chennai SAR GeoTIFF -> georeferenced p_flood/mask/sigma. (The real W2 step.)"""
    import torch
    from .model import UNet
    from .infer import predict_large, _enable_dropout
    ck = torch.load(ckpt, map_location="cpu"); a = ck["args"]
    model = UNet(ck["in_ch"], a["base"], 4, a["attention"], p_drop=0.1 if mc > 1 else 0.0)
    model.load_state_dict(ck["model"], strict=False); model.eval()
    if mc > 1: _enable_dropout(model)
    with rasterio.open(sar_path) as src:
        x = normalise(src.read()); prof = src.profile
    if ck["in_ch"] == 3: x = add_ratio_channel(x)
    p, sigma = predict_large(model, x, mc=mc)
    prof.update(count=3, dtype="float32", compress="deflate", nodata=None)
    with rasterio.open(out, "w", **prof) as dst:
        dst.write(p.astype("float32"), 1); dst.write((p > thr).astype("float32"), 2); dst.write(sigma.astype("float32"), 3)
        dst.descriptions = ("p_flood", "flood_mask", "sigma")
    print(f"observed flood -> {out}  flooded fraction {(p > thr).mean()*100:.1f}%  (U-Net: {ckpt})")
    return out


def sample_observed(observed_path, coords_latlon):
    """Per-node observed p_flood + mask + sigma, sampling the raster (reprojecting lon/lat to its CRS)."""
    from rasterio.warp import transform as warp
    with rasterio.open(observed_path) as d:
        P = d.read(1); M = d.read(2); S = d.read(3); inv = ~d.transform
        lats = [c[0] for c in coords_latlon]; lons = [c[1] for c in coords_latlon]
        xs, ys = warp("EPSG:4326", d.crs, lons, lats)
        p = np.zeros(len(coords_latlon), "float32"); m = np.zeros(len(coords_latlon), bool); s = np.zeros(len(coords_latlon), "float32")
        H, W = P.shape
        for i, (x, y) in enumerate(zip(xs, ys)):
            col, row = inv * (x, y); r, c = int(row), int(col)
            if 0 <= r < H and 0 <= c < W:
                p[i] = P[r, c]; m[i] = M[r, c] > 0.5; s[i] = S[r, c]
    return p, m, s


if __name__ == "__main__":
    import os
    sar = make_demo_sar()
    if os.path.exists("colab_results/unet.pt"):
        infer_chennai(sar)
    else:
        print("no trained checkpoint; skipping inference")
