# M1 — Sen1Floods11 SAR flood segmentation (Colab T4, 40 epochs, single seed 0)

| Model | Params | Val IoU | Val P / R | **Bolivia (held-out event)** IoU | Bolivia P / R |
|---|---|---|---|---|---|
| U-Net | 7.76 M | 0.627 | 0.754 / 0.788 | **0.598** | 0.786 / 0.714 |
| Attention U-Net | 7.85 M | 0.629 | 0.779 / 0.766 | 0.588 | 0.795 / 0.692 |

Reading: attention gates give no measurable gain (differences ~0.01, one seed, within noise) -> supports ADR-02 (lean baseline).
Held-out drop of ~0.03-0.04 IoU vs val is modest = reasonable cross-event generalisation.
Safety note: recall on Bolivia is 0.69-0.71, i.e. ~30% of flooded pixels missed. Missed flood = potentially stranded people,
so W6 should calibrate the threshold for recall, not default 0.5. Foundation-model benchmark (Prithvi/Clay) still to do.
