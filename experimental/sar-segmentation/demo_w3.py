"""Synthetic Chennai-like delta tile: proves W3 removes paddy / aquaculture / permanent-water false floods.
Zones (256x256): lake (permanent), paddy (seasonally flooded, variable), aquaculture ponds (always dark,
NOT in JRC), TRUE new flood, plus dry land. Run: python -m flood_seg.demo_w3"""
import numpy as np, torch
from .hardneg import floodwater, naive_water, removed_false_floods, HardNegConfig
from .siamese import SiameseUNet


def make_scene(seed=0, T=8, n=256):
    r = np.random.default_rng(seed)
    z = {k: np.zeros((n, n), bool) for k in ["lake", "paddy", "aqua", "flood"]}
    z["lake"][10:60, 10:70] = True
    z["paddy"][100:200, 10:110] = True
    z["aqua"][20:70, 150:240] = True
    z["flood"][130:240, 140:240] = True
    speckle = lambda s: r.gamma(4, 1, s) * 0.9 - 3.6
    base = np.full((T, n, n), -9.0)
    base[:, z["lake"]] = -24
    base[:, z["aqua"]] = -21
    # paddy: each baseline frame is flooded (dark) or planted (bright) at random -> high variance, ~40% dark
    for t in range(T):
        base[t][z["paddy"]] = -20 if r.random() < 0.4 else -10.5
    base += speckle(base.shape)
    post = np.full((n, n), -9.0)
    post[z["lake"]] = -24; post[z["aqua"]] = -21
    post[z["paddy"]] = -20 if r.random() < .7 else -10.5   # post-event frame: paddy is dark again (normal cycle)
    post[z["paddy"]] = -20                                  # worst case for a naive model
    post[z["flood"]] = -21                                  # genuinely new water
    post += speckle(post.shape)
    jrc = np.zeros((n, n)); jrc[z["lake"]] = 98; jrc[z["paddy"]] = 25   # aquaculture absent from JRC on purpose
    return base, post, jrc, z["flood"], z


def main():
    base, post, jrc, truth, z = make_scene()
    naive = naive_water(post)
    res = floodwater(post, base, jrc)
    m = removed_false_floods(naive, res["mask"], truth)
    print("=== W3 hard-negative evidence (synthetic delta tile) ===")
    for k, v in m.items(): print(f"  {k:28s} {v:,.1f}" if isinstance(v, float) else f"  {k:28s} {v:,}")
    print("\nWhat the naive model flagged vs what survived, per zone (% of zone area):")
    for name in ["lake", "paddy", "aqua", "flood"]:
        a = z[name]; print(f"  {name:6s} naive {100*naive[a].mean():5.1f}%   W3 confident {100*res['mask'][a].mean():5.1f}%   -> verify {100*res['ambiguous'][a].mean():5.1f}%"
                           f"   mean sigma {res['sigma'][a].mean():.2f}")
    # Siamese smoke test: shapes + a few steps learning on this scene
    torch.manual_seed(0)
    pre = torch.tensor((np.median(base, 0)[None, None] + 30) / 35, dtype=torch.float32).repeat(1, 2, 1, 1)
    pst = torch.tensor((post[None, None] + 30) / 35, dtype=torch.float32).repeat(1, 2, 1, 1)
    y = torch.tensor(truth[None, None], dtype=torch.float32)
    net = SiameseUNet(2, 8, 3); opt = torch.optim.Adam(net.parameters(), 3e-3)
    for i in range(60):
        opt.zero_grad(); l = torch.nn.functional.binary_cross_entropy_with_logits(net(pre, pst), y); l.backward(); opt.step()
    pred = (torch.sigmoid(net(pre, pst)) > .5)[0, 0].numpy()
    print(f"\nSiamese smoke test (60 steps, overfit one scene): loss {l.item():.3f}, IoU {(pred&truth).sum()/(pred|truth).sum():.2f}")


if __name__ == "__main__":
    main()
