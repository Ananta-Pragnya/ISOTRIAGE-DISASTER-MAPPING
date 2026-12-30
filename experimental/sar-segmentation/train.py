"""Train + evaluate. Examples:
  python -m flood_seg.train --root D:/sen1floods11 --epochs 30 --attention
  python -m flood_seg.train --synthetic --epochs 3          # offline smoke test
"""
from __future__ import annotations
import argparse, json, time
import torch
from torch.utils.data import DataLoader
from .data import Sen1Floods11, SyntheticSAR
from .metrics import masked_bce_dice, confusion, scores
from .model import UNet, n_params


@torch.no_grad()
def evaluate(model, loader, dev):
    model.eval()
    tot = [0, 0, 0, 0]
    for x, y in loader:
        c = confusion(model(x.to(dev)), y.to(dev))
        tot = [a + b for a, b in zip(tot, c)]
    return scores(*tot)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root"); ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--epochs", type=int, default=30); ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=3e-3); ap.add_argument("--base", type=int, default=32)
    ap.add_argument("--attention", action="store_true"); ap.add_argument("--ratio", action="store_true")
    ap.add_argument("--crop", type=int, default=256); ap.add_argument("--out", default="runs/unet.pt")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    if a.synthetic:
        tr, va, te = SyntheticSAR(48, seed=1), SyntheticSAR(16, seed=2), SyntheticSAR(16, seed=3)
        in_ch = 2
    else:
        tr = Sen1Floods11(a.root, "train", a.crop, a.ratio)
        va = Sen1Floods11(a.root, "valid", 0, a.ratio, augment=False)
        te = Sen1Floods11(a.root, "bolivia", 0, a.ratio, augment=False)  # held-out event
        in_ch = 3 if a.ratio else 2
    mk = lambda d, sh: DataLoader(d, batch_size=a.bs if sh else 1, shuffle=sh, num_workers=0)
    ltr, lva, lte = mk(tr, True), mk(va, False), mk(te, False)

    model = UNet(in_ch, a.base, 4, a.attention).to(dev)
    print(f"params={n_params(model)/1e6:.2f}M device={dev} train={len(tr)} val={len(va)} test={len(te)}")
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * len(ltr))  # warmup matters: plain Adam plateaus at "all flood"
    best = -1
    for ep in range(a.epochs):
        model.train(); t0 = time.time(); run = 0
        for x, y in ltr:
            x, y = x.to(dev), y.to(dev)
            opt.zero_grad(); loss = masked_bce_dice(model(x), y); loss.backward(); opt.step(); sched.step(); run += loss.item()
        v = evaluate(model, lva, dev)
        print(f"ep{ep+1:3d} loss={run/len(ltr):.4f} val IoU={v['IoU_CSI']:.3f} P={v['precision']:.3f} "
              f"R={v['recall']:.3f} ({time.time()-t0:.0f}s)")
        if v["IoU_CSI"] > best:
            best = v["IoU_CSI"]
            import os; os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
            torch.save({"model": model.state_dict(), "args": vars(a), "in_ch": in_ch}, a.out)
    model.load_state_dict(torch.load(a.out)["model"])
    res = {"val": evaluate(model, lva, dev), "test_heldout": evaluate(model, lte, dev),
           "params_M": n_params(model) / 1e6}
    print(json.dumps(res, indent=2))
    json.dump(res, open(a.out.replace(".pt", "_metrics.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
