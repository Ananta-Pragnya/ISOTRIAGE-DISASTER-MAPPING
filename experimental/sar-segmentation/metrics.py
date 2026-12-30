"""Flood metrics. Label convention: 1 flood, 0 dry, -1 no-data (ignored)."""
import torch
import torch.nn.functional as F

IGNORE = -1


def masked_bce_dice(logits, target, w_dice=1.0, pos_weight=None):
    """BCE + soft Dice over valid pixels only (handles flood/non-flood imbalance)."""
    valid = (target != IGNORE).float()
    t = target.clamp(min=0).float()
    pw = None if pos_weight is None else torch.tensor(pos_weight, device=logits.device)
    bce = (F.binary_cross_entropy_with_logits(logits, t, reduction="none", pos_weight=pw) * valid).sum() \
        / valid.sum().clamp(min=1)
    p = torch.sigmoid(logits) * valid
    inter = (p * t).sum()
    dice = 1 - (2 * inter + 1) / ((p.sum() + (t * valid).sum()) + 1)
    return bce + w_dice * dice


@torch.no_grad()
def confusion(logits, target, thr=0.5):
    valid = target != IGNORE
    pred = (torch.sigmoid(logits) > thr)[valid]
    t = target[valid] == 1
    tp = (pred & t).sum().item(); fp = (pred & ~t).sum().item()
    fn = (~pred & t).sum().item(); tn = (~pred & ~t).sum().item()
    return tp, fp, fn, tn


def scores(tp, fp, fn, tn):
    """IoU == CSI for the flood class; precision/recall reported separately because
    a false flood (wasted sortie) and a missed flood (stranded people) cost differently."""
    d = lambda a, b: a / b if b else 0.0
    return {"IoU_CSI": d(tp, tp + fp + fn), "precision": d(tp, tp + fp), "recall": d(tp, tp + fn),
            "dry_IoU": d(tn, tn + fp + fn)}
