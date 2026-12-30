"""Siamese change-detection U-Net: shared encoder on (pre, post), decoder sees |f_pre - f_post| + f_post.

Needs bi-temporal labelled data to train (Kuro Siwo / UrbanSARFloods provide pre/post pairs;
Sen1Floods11 hand-labelled chips are single-date). Use it to REFINE the statistical detector in hardneg.py.
"""
import torch, torch.nn as nn, torch.nn.functional as F
from .model import _block


class SiameseUNet(nn.Module):
    def __init__(self, in_ch=2, base=16, depth=3, p_drop=0.0):
        super().__init__()
        chs = [base * 2 ** i for i in range(depth + 1)]
        self.enc = nn.ModuleList([_block(in_ch if i == 0 else chs[i - 1], chs[i]) for i in range(depth + 1)])
        self.up = nn.ModuleList([nn.ConvTranspose2d(chs[i + 1], chs[i], 2, stride=2) for i in range(depth)])
        # skip = concat(|pre-post|, post) -> 2*c channels, plus upsampled decoder -> c
        self.dec = nn.ModuleList([_block(chs[i] * 3, chs[i], p_drop) for i in range(depth)])
        self.head = nn.Conv2d(chs[0], 1, 1)

    def _encode(self, x):
        feats = []
        for i, b in enumerate(self.enc):
            x = b(x); feats.append(x)
            if i < len(self.enc) - 1: x = F.max_pool2d(x, 2)
        return feats

    def forward(self, pre, post):
        fa, fb = self._encode(pre), self._encode(post)  # shared weights
        x = fb[-1] - fa[-1]
        x = x.abs()
        for i in reversed(range(len(self.dec))):
            x = self.up[i](x)
            skip = torch.cat([(fa[i] - fb[i]).abs(), fb[i]], 1)
            if x.shape[-2:] != skip.shape[-2:]:
                x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
            x = self.dec[i](torch.cat([skip, x], 1))
        return self.head(x)
