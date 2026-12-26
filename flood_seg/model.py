"""Compact U-Net / attention U-Net in plain PyTorch (no external model zoo)."""
from __future__ import annotations
import torch
import torch.nn as nn
import torch.nn.functional as F


def _block(cin, cout, p_drop=0.0):
    layers = [nn.Conv2d(cin, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
              nn.Conv2d(cout, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True)]
    if p_drop:
        layers.append(nn.Dropout2d(p_drop))  # kept active at inference for MC-dropout (W6)
    return nn.Sequential(*layers)


class AttentionGate(nn.Module):
    """Additive attention gate (Oktay et al.): skip features are re-weighted by the decoder signal."""
    def __init__(self, c_skip, c_gate, c_mid):
        super().__init__()
        self.ws = nn.Conv2d(c_skip, c_mid, 1, bias=False)
        self.wg = nn.Conv2d(c_gate, c_mid, 1, bias=False)
        self.psi = nn.Sequential(nn.ReLU(inplace=True), nn.Conv2d(c_mid, 1, 1), nn.Sigmoid())

    def forward(self, skip, gate):
        return skip * self.psi(self.ws(skip) + self.wg(gate))


class UNet(nn.Module):
    def __init__(self, in_ch=2, base=32, depth=4, attention=False, p_drop=0.0):
        super().__init__()
        chs = [base * 2 ** i for i in range(depth + 1)]
        self.enc = nn.ModuleList([_block(in_ch if i == 0 else chs[i - 1], chs[i]) for i in range(depth + 1)])
        self.up = nn.ModuleList([nn.ConvTranspose2d(chs[i + 1], chs[i], 2, stride=2) for i in range(depth)])
        self.att = nn.ModuleList([AttentionGate(chs[i], chs[i], chs[i] // 2) if attention else nn.Identity()
                                  for i in range(depth)])
        self.dec = nn.ModuleList([_block(chs[i] * 2, chs[i], p_drop) for i in range(depth)])
        self.head = nn.Conv2d(chs[0], 1, 1)
        self.attention = attention

    def forward(self, x):
        skips = []
        for i, blk in enumerate(self.enc):
            x = blk(x)
            if i < len(self.enc) - 1:
                skips.append(x)
                x = F.max_pool2d(x, 2)
        for i in reversed(range(len(self.dec))):
            x = self.up[i](x)
            s = skips[i]
            if x.shape[-2:] != s.shape[-2:]:
                x = F.interpolate(x, size=s.shape[-2:], mode="bilinear", align_corners=False)
            if self.attention:
                s = self.att[i](s, x)
            x = self.dec[i](torch.cat([s, x], 1))
        return self.head(x)  # logits, shape (B,1,H,W)


def n_params(m):
    return sum(p.numel() for p in m.parameters())
