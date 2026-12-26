"""One command to reproduce the whole Chennai pipeline end-to-end (no login needed).

If chennai_real/observed_flood.tif exists (produced by flood_seg.observed from Sentinel-1 SAR via the
trained U-Net), it is used as the t=0 flood; otherwise the pipeline runs on the terrain scenario alone.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flood_seg import chennai_real, chennai_pipeline, build_dashboard

if __name__ == "__main__":
    if not os.path.exists("chennai_real/graph.npz"):
        print("== fetching real Chennai data (OSM + AWS DEM, no login) =="); chennai_real.build()
    obs = "chennai_real/observed_flood.tif"
    obs = obs if os.path.exists(obs) else None
    print(f"== running triage (W4/W5/W6/W9){' with OBSERVED SAR flood' if obs else ' — terrain scenario'} ==")
    chennai_pipeline.run(observed=obs)
    print("== building dashboard (W7) =="); build_dashboard.build()
    print("\nDONE -> open chennai_triage_dashboard.html")
