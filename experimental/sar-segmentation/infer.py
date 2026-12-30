"""Tiled inference over a large 2-band SAR GeoTIFF (e.g. the Chennai Nov-Dec 2015 stack).

Overlapping tiles are blended with a Hann window to remove seams. Outputs a georeferenced
p_flood raster plus, with --mc N, an MC-dropout sigma raster (feeds W6 uncertainty).
  python -m flood_seg.infer --ckpt runs/unet.pt --sar chennai_post.tif --out chennai_flood.tif --mc 10
"""
from __future__ import annotations
import argparse
import numpy as np
import torch
from .data import normalise, add_ratio_channel
from .model import UNet


def _enable_dropout(m):
    for mod in m.modules():
        if isinstance(mod, torch.nn.Dropout2d):
            mod.train()


@torch.no_grad()
def predict_large(model, x, tile=256, overlap=64, mc=1, dev="cpu"):
    C, H, W = x.shape
    step = tile - overlap
    win = np.outer(np.hanning(tile), np.hanning(tile)).astype(np.float32) + 1e-3
    acc, wsum, acc2 = (np.zeros((H, W), np.float32) for _ in range(3))
    pad = np.pad(x, ((0, 0), (0, max(0, tile - H)), (0, max(0, tile - W))), mode="reflect")
    for r in list(range(0, max(1, H - tile + 1), step)) + [max(0, H - tile)]:
        for c in list(range(0, max(1, W - tile + 1), step)) + [max(0, W - tile)]:
            t = torch.from_numpy(pad[:, r:r + tile, c:c + tile]).unsqueeze(0).to(dev)
            ps = torch.stack([torch.sigmoid(model(t))[0, 0] for _ in range(mc)]).cpu().numpy()
            sl = (slice(r, r + tile), slice(c, c + tile))
            h, w = min(tile, H - r), min(tile, W - c)
            acc[r:r+h, c:c+w] += (ps.mean(0) * win)[:h, :w]
            acc2[r:r+h, c:c+w] += (ps.std(0) * win)[:h, :w]
            wsum[r:r+h, c:c+w] += win[:h, :w]
    return acc / wsum, acc2 / wsum


def main():
    import rasterio
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True); ap.add_argument("--sar", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--mc", type=int, default=1)
    ap.add_argument("--thr", type=float, default=0.5)
    a = ap.parse_args()
    ck = torch.load(a.ckpt)
    ar = ck["args"]
    model = UNet(ck["in_ch"], ar["base"], 4, ar["attention"], p_drop=0.1 if a.mc > 1 else 0.0)
    model.load_state_dict(ck["model"], strict=False); model.eval()
    if a.mc > 1:
        _enable_dropout(model)
    with rasterio.open(a.sar) as src:
        x = normalise(src.read()); prof = src.profile
    if ck["in_ch"] == 3:
        x = add_ratio_channel(x)
    p, sigma = predict_large(model, x, mc=a.mc)
    prof.update(count=3, dtype="float32", compress="deflate")
    with rasterio.open(a.out, "w", **prof) as dst:
        dst.write(p, 1); dst.write((p > a.thr).astype("float32"), 2); dst.write(sigma, 3)
        dst.descriptions = ("p_flood", "flood_mask", "sigma")
    print(f"wrote {a.out}: flooded fraction={(p > a.thr).mean():.3f}")


if __name__ == "__main__":
    main()
