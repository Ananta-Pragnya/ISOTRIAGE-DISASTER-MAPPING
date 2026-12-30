"""Sen1Floods11 HandLabeled loader.

Layout (gs://sen1floods11, v1.1):
  data/flood_events/HandLabeled/S1Hand/<Region>_<id>_S1Hand.tif     2 bands VV,VH (dB)
  data/flood_events/HandLabeled/LabelHand/<Region>_<id>_LabelHand.tif   -1/0/1
  splits/flood_handlabeled/flood_{train,valid,test,bolivia}_data.csv   (s1_file,label_file)
Bolivia is a fully held-out event: the honest out-of-region test (no spatial leakage).
"""
from __future__ import annotations
import csv, os
import numpy as np
import torch
from torch.utils.data import Dataset

DB_MIN, DB_MAX = -30.0, 5.0


def normalise(x):
    x = np.nan_to_num(x, nan=DB_MIN, neginf=DB_MIN, posinf=DB_MAX)
    return ((np.clip(x, DB_MIN, DB_MAX) - DB_MIN) / (DB_MAX - DB_MIN)).astype(np.float32)


def add_ratio_channel(x):
    """Optional 3rd channel VV-VH (in normalised units), tends to help urban/vegetation separation."""
    return np.concatenate([x, (x[:1] - x[1:2])], 0)


class Sen1Floods11(Dataset):
    def __init__(self, root, split="train", crop=256, ratio=False, augment=None):
        self.root, self.crop, self.ratio = root, crop, ratio
        self.augment = (split == "train") if augment is None else augment
        csv_path = os.path.join(root, "splits", "flood_handlabeled", f"flood_{split}_data.csv")
        with open(csv_path, newline="") as f:
            self.items = [tuple(r[:2]) for r in csv.reader(f) if r]
        self.s1 = os.path.join(root, "data", "flood_events", "HandLabeled", "S1Hand")
        self.lab = os.path.join(root, "data", "flood_events", "HandLabeled", "LabelHand")

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        import rasterio
        s1, lb = self.items[i]
        with rasterio.open(os.path.join(self.s1, s1)) as a:
            x = normalise(a.read())
        with rasterio.open(os.path.join(self.lab, lb)) as a:
            y = a.read(1).astype(np.int64)
        if self.ratio:
            x = add_ratio_channel(x)
        H, W = y.shape
        if self.crop and self.crop < min(H, W):
            r, c = (np.random.randint(0, H - self.crop + 1), np.random.randint(0, W - self.crop + 1)) \
                if self.augment else ((H - self.crop) // 2, (W - self.crop) // 2)
            x, y = x[:, r:r + self.crop, c:c + self.crop], y[r:r + self.crop, c:c + self.crop]
        if self.augment:  # geometric only: radiometric jitter would corrupt backscatter physics
            k = np.random.randint(4)
            x, y = np.rot90(x, k, (1, 2)), np.rot90(y, k, (0, 1))
            if np.random.rand() < .5:
                x, y = x[:, :, ::-1], y[:, ::-1]
        return torch.from_numpy(x.copy()), torch.from_numpy(y.copy()).unsqueeze(0)


class SyntheticSAR(Dataset):
    """Offline smoke-test data: dark (low-backscatter) blobs = flood, speckle everywhere."""
    def __init__(self, n=64, size=128, seed=0):
        rng = np.random.default_rng(seed)
        self.x, self.y = [], []
        yy, xx = np.mgrid[:size, :size]
        for _ in range(n):
            m = np.zeros((size, size), bool)
            for _ in range(rng.integers(1, 4)):
                cy, cx, r = rng.integers(0, size, 2).tolist() + [rng.integers(10, 30)]
                m |= (yy - cy) ** 2 + (xx - cx) ** 2 < r ** 2
            base = np.where(m, -22.0, -9.0)
            vv = base + rng.gamma(4, 1, (size, size)) * 0.8 - 3.2
            vh = base - 6 + rng.gamma(4, 1, (size, size)) * 0.8 - 3.2
            self.x.append(normalise(np.stack([vv, vh])))
            self.y.append(m.astype(np.int64))
    def __len__(self): return len(self.x)
    def __getitem__(self, i):
        return torch.from_numpy(self.x[i]), torch.from_numpy(self.y[i]).unsqueeze(0)
