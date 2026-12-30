"""W3 hard-negative suppression: floodwater != permanent water != paddy != aquaculture.

floodwater = dark_now  AND  NOT JRC_permanent  AND  statistically_new_vs_baseline  AND  NOT habitual_water
All inputs are VV backscatter in dB (rasters share one grid). Baseline = SAR stack BEFORE the event
over a matched seasonal window, so normal paddy flooding is already inside the baseline distribution.
Returns a soft score too, so downstream W6 gets sigma instead of a bare mask.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


def uniform_filter(a, size, mode="nearest"):
    """Separable box mean (pure numpy; replaces scipy.ndimage.uniform_filter for our use)."""
    r = size // 2
    out = a.astype(np.float64)
    for ax in (0, 1):
        pad = [(0, 0), (0, 0)]; pad[ax] = (r, r)
        p = np.pad(out, pad, mode="edge")
        c = np.cumsum(p, axis=ax)
        c = np.concatenate([np.take(p, [0], axis=ax) * 0, c], axis=ax)
        lo = np.take(c, range(0, a.shape[ax]), axis=ax)
        hi = np.take(c, range(size, size + a.shape[ax]), axis=ax)
        out = (hi - lo) / size
    return out

WATER_DB = -16.0  # VV below this is water-like (open calm water is typically < -18 dB)


@dataclass
class HardNegConfig:
    water_db: float = WATER_DB
    jrc_occurrence: float = 75.0   # % of time water in JRC GSW -> permanent
    z_thr: float = 3.0             # robust z of the backscatter DROP vs baseline
    min_drop_db: float = 3.0       # absolute drop floor (guards tiny-variance pixels)
    habitual_freq: float = 0.5     # fraction of baseline frames already water-like -> not "new"
    sd_floor_db: float = 1.0       # stops z exploding where baseline is unrealistically flat
    paddy_freq: float = 0.2        # smoothed baseline water-frequency in [paddy_freq, habitual_freq) = paddy-like
    smooth_px: int = 15            # neighbourhood for parcel-level phenology (paddy parcels share a cycle)


def baseline_stats(stack_db, cfg=HardNegConfig()):
    """stack_db: (T,H,W) pre-event dB frames. Robust per-pixel centre/spread + habitual-water frequency."""
    mu = np.nanmedian(stack_db, axis=0)
    mad = np.nanmedian(np.abs(stack_db - mu), axis=0) * 1.4826
    sd = np.maximum(mad, cfg.sd_floor_db)
    freq = np.nanmean(stack_db < cfg.water_db, axis=0)
    freq = uniform_filter(freq, size=cfg.smooth_px, mode="nearest")  # parcel-level, not per-pixel noise
    return mu, sd, freq


def naive_water(post_db, cfg=HardNegConfig()):
    """What a single-frame classifier does: every dark pixel is 'flood'. The thing we must beat."""
    return post_db < cfg.water_db


def floodwater(post_db, baseline_stack_db=None, jrc_occurrence=None, cfg=HardNegConfig(), stats=None):
    """Return dict(mask, score, sigma, parts). jrc_occurrence: (H,W) 0-100 or None.
    Give either baseline_stack_db (T,H,W) or stats=(mu, sd, freq) precomputed server-side (Earth Engine)."""
    if stats is not None:
        mu, sd, freq = stats
        sd = np.maximum(sd, cfg.sd_floor_db)
        freq = uniform_filter(freq, size=cfg.smooth_px, mode="nearest")
    else:
        mu, sd, freq = baseline_stats(baseline_stack_db, cfg)
    drop = mu - post_db
    z = drop / sd
    dark = post_db < cfg.water_db
    permanent = np.zeros_like(dark) if jrc_occurrence is None else (jrc_occurrence >= cfg.jrc_occurrence)
    habitual = freq >= cfg.habitual_freq
    new = (z >= cfg.z_thr) & (drop >= cfg.min_drop_db)
    paddy_like = (freq >= cfg.paddy_freq) & ~habitual
    # Ambiguous: dark + new vs median baseline, but the parcel is known to flood seasonally. Could be normal
    # paddy water OR real flood -> never decided silently; excluded from the confident mask, sent to 'verify'.
    ambiguous = dark & ~permanent & new & paddy_like
    mask = dark & ~permanent & ~habitual & new & ~paddy_like

    sig = lambda v: 1 / (1 + np.exp(-v))
    score = sig((z - cfg.z_thr) / 1.0) * sig((cfg.water_db - post_db) / 1.5) * (1 - freq)
    score = np.where(permanent, 0.0, score)
    sigma = np.sqrt(np.clip(score * (1 - score), 0, 0.25)) * 2  # Bernoulli std, rescaled to 0..1
    sigma = np.where(ambiguous, np.maximum(sigma, 0.9), sigma)    # ambiguous => high uncertainty (feeds W6)
    return {"mask": mask, "ambiguous": ambiguous, "score": score, "sigma": sigma,
            "parts": {"dark": dark, "permanent": permanent, "habitual": habitual, "new": new, "paddy_like": paddy_like}}


def removed_false_floods(naive, filtered, truth):
    """Evidence artefact for the M2 gate: false-flood area removed, and flood kept."""
    fp_naive, fp_filt = (naive & ~truth).sum(), (filtered & ~truth).sum()
    tp_naive, tp_filt = (naive & truth).sum(), (filtered & truth).sum()
    iou = lambda m: (m & truth).sum() / max((m | truth).sum(), 1)
    return {"false_flood_px_naive": int(fp_naive), "false_flood_px_filtered": int(fp_filt),
            "false_flood_removed_pct": 100 * (1 - fp_filt / max(fp_naive, 1)),
            "true_flood_kept_pct": 100 * tp_filt / max(tp_naive, 1),
            "IoU_naive": float(iou(naive)), "IoU_filtered": float(iou(filtered))}


def load_chennai(folder, nodata=-9999):
    """Load the files produced by ee_download_chennai.download_all(); nodata -> NaN. Returns dict of arrays + profile."""
    import rasterio
    rd = lambda n: rasterio.open(f"{folder}/{n}.tif")
    out = {}
    for n in ["post_vv_vh", "baseline_stats", "jrc_occurrence", "dem", "worldpop"]:
        with rd(n) as d:
            a = d.read().astype("float32"); a[a == nodata] = np.nan; out[n] = a; out["profile"] = d.profile
    return out


def run_chennai(folder, cfg=HardNegConfig()):
    d = load_chennai(folder)
    mu, sd, freq = d["baseline_stats"]
    jrc = np.nan_to_num(d["jrc_occurrence"][0], nan=0.0)
    post = d["post_vv_vh"][0]
    freq = np.nan_to_num(freq, nan=0.0)
    res = floodwater(np.nan_to_num(post, nan=0.0), jrc_occurrence=jrc, cfg=cfg, stats=(np.nan_to_num(mu, nan=0.0), np.nan_to_num(sd, nan=cfg.sd_floor_db), freq))
    valid = np.isfinite(post)
    res["mask"] &= valid; res["ambiguous"] &= valid
    res["naive"] = naive_water(post) & valid
    return res, d
