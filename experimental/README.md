# experimental/ — parked work, not part of any reported result

Nothing in this folder is imported by the pipeline, the research scripts or the web
viewer. It is kept because it was built and it may be useful later, not because the
study depends on it. Every number in `research/` and `web/` is produced without it.

| folder | what it is | why it is parked |
|---|---|---|
| `sar-segmentation/` | PyTorch U-Net / Siamese U-Net for SAR flood segmentation, trained on Sen1Floods11, plus the Earth Engine downloader | The only Chennai raster available to feed it is a **stand-in**, not real December 2015 Sentinel-1. Seeding the pipeline with it changed nothing: the Go / Verify split was 176 / 69 with it and 176 / 69 without. So it earns no claim. |
| `old-dashboard/` | The first dashboard (`build_dashboard.py`) and a FastAPI server (`serve.py`) | Replaced by `web/`, which needs no server and runs from `file://`. |

## Bringing the SAR path back

It needs one thing that does not exist yet: a georeferenced Sentinel-1 GRD scene of
Chennai from early December 2015, exported via Earth Engine (which needs a Google
login this project cannot script). `research/historical_evidence.md` section 6 lists
it as missing item 1. With that raster, `sar-segmentation/observed.py` produces a
flood mask, and the pipeline would need its `observed=` argument restored — see the
commit that removed it.
