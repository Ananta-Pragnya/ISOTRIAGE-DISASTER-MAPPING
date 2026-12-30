"""Reproduce the whole study from scratch. No login, no API key, no GPU.

    python run_all.py

Fetches the Chennai road graph if it is missing (OSM + AWS DEM), solves
time-to-isolation, then writes the web viewer's data files.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flood_seg import chennai_pipeline, chennai_real

if __name__ == "__main__":
    if not os.path.exists("chennai_real/graph.npz"):
        print("== fetching Chennai roads and elevation (OSM + AWS DEM) ==")
        chennai_real.build()

    print("== solving time-to-isolation ==")
    chennai_pipeline.run()

    print("== building web data ==")
    os.system(f'"{sys.executable}" web/build_data.py')

    print("\nDONE -> open web/index.html")
