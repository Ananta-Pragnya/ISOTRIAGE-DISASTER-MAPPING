"""W6 segmentation uncertainty: deep ensemble + MC-dropout + split conformal calibration.

- Deep ensemble: run several trained checkpoints; mean = p_flood, std = epistemic uncertainty.
- MC-dropout: keep Dropout2d active at inference (model.py exposes p_drop) for extra samples.
- Split conformal: calibrate a nonconformity threshold on held-out data so the 'confident' set has
  guaranteed >= (1 - alpha) coverage; pixels outside it are flagged 'verify' (drone/human), never guessed.
"""
from __future__ import annotations
import numpy as np
import torch
from .model import UNet


def load_ensemble(ckpts, device="cpu", mc_dropout=0.0):
    models = []
    for cp in ckpts:
        d = torch.load(cp, map_location=device)
        a = d["args"]
        m = UNet(d["in_ch"], a["base"], 4, a["attention"], p_drop=mc_dropout)
        m.load_state_dict(d["model"], strict=False); m.to(device).eval()
        if mc_dropout:
            for mod in m.modules():
                if isinstance(mod, torch.nn.Dropout2d): mod.train()
        models.append(m)
    return models


@torch.no_grad()
def ensemble_predict(models, x, mc=1):
    """x: (B,C,H,W). Returns mean prob (B,H,W) and std (epistemic) across ensemble*mc samples."""
    ps = []
    for m in models:
        for _ in range(mc):
            ps.append(torch.sigmoid(m(x))[:, 0])
    P = torch.stack(ps)
    return P.mean(0), P.std(0)


def conformal_threshold(prob, target, alpha=0.1, ignore=-1):
    """Split conformal on a calibration set. nonconformity = 1 - p(true class).
    Returns q: a pixel is 'confident' when max(p,1-p) >= 1 - q  => coverage >= 1-alpha."""
    valid = target != ignore
    p = prob[valid]; t = target[valid]
    nonconf = np.where(t == 1, 1 - p, p)
    n = len(nonconf)
    q = np.quantile(nonconf, min(1.0, np.ceil((n + 1) * (1 - alpha)) / n))
    return float(q)


def apply_conformal(prob, q):
    """Return (mask, verify) : confident flood, and 'uncertain -> verify' pixels."""
    conf_flood = prob >= 1 - q
    conf_dry = (1 - prob) >= 1 - q
    verify = ~(conf_flood | conf_dry)
    return conf_flood, verify


def demo():
    import os
    from .data import SyntheticSAR
    from .metrics import confusion, scores
    ckpts = [f"colab_results/{n}.pt" for n in ("unet", "aunet") if os.path.exists(f"colab_results/{n}.pt")]
    if not ckpts:
        print("no trained checkpoints in colab_results/ — skipping"); return
    models = load_ensemble(ckpts, mc_dropout=0.0)
    calib = SyntheticSAR(16, seed=42); test = SyntheticSAR(16, seed=7)
    xc = torch.stack([calib[i][0] for i in range(len(calib))]); yc = torch.stack([calib[i][1] for i in range(len(calib))])[:, 0].numpy()
    xt = torch.stack([test[i][0] for i in range(len(test))]); yt = torch.stack([test[i][1] for i in range(len(test))])[:, 0].numpy()
    pc, _ = ensemble_predict(models, xc); pt, std = ensemble_predict(models, xt)
    q = conformal_threshold(pc.numpy(), yc, alpha=0.1)
    mask, verify = apply_conformal(pt.numpy(), q)
    # empirical coverage on test: fraction of pixels whose confident prediction is correct
    conf = ~verify
    pred = pt.numpy() >= 0.5
    cov = (pred[conf] == (yt[conf] == 1)).mean()
    print(f"ensemble: {len(ckpts)} models | conformal q={q:.3f} (target coverage 90%)")
    print(f"  empirical coverage on confident pixels: {cov*100:.1f}%")
    print(f"  pixels routed to 'verify': {verify.mean()*100:.1f}%  | mean epistemic std: {float(std.mean()):.3f}")
    print(f"  (note: trained on SAR, shown on synthetic — real numbers need Chennai SAR from the EE step)")


if __name__ == "__main__":
    demo()
