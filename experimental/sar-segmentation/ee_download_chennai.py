"""Chennai 2015 data pull WITHOUT Drive/batch-export (no extra OAuth scopes needed).

Tiles the AOI on a fixed UTM-44N grid, pulls each tile with getDownloadURL, stitches to GeoTIFFs in /content/chennai_ee.
Layers (all aligned on the same 20 m grid; nodata = -9999):
  post_vv_vh.tif        2 bands  VV, VH (dB) post-event
  baseline_stats.tif    3 bands  median VV, robust sd VV, water-frequency  (computed server-side)
  jrc_occurrence.tif    1 band   % time water
  dem.tif               1 band   m
  worldpop.tif          1 band   people / 100 m cell
"""
import os, io, time, glob, zipfile
import numpy as np
import requests
import ee

AOI_LL = [79.90, 12.80, 80.45, 13.30]                       # lon/lat box: Chennai + delta
BASE_START, BASE_END = "2014-10-01", "2015-10-31"
POST_START, POST_END = "2015-12-01", "2015-12-12"
CRS, SCALE, TILE_M = "EPSG:32644", 20, 11000                # tile = 550 px at 20 m
WATER_DB = -16.0
NODATA = -9999
OUT = "/content/chennai_ee"
VERSION = "v3-probe"


def _s1(a, b, orbit=None):
    c = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(ee.Geometry.Rectangle(AOI_LL)).filterDate(a, b)
         .filter(ee.Filter.eq("instrumentMode", "IW"))
         .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
         .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")))
    if orbit is not None:
        c = c.filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
    return c.map(lambda i: i.select(["VV", "VH"]).focal_median(30, "circle", "meters")
                 .copyProperties(i, ["system:time_start"]))


def list_scenes():
    for name, (a, b) in {"baseline": (BASE_START, BASE_END), "post": (POST_START, POST_END)}.items():
        c = _s1(a, b)
        d = sorted(set(c.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYY-MM-dd")).getInfo()))
        o = c.aggregate_array("relativeOrbitNumber_start").getInfo()
        print(f"{name}: {len(d)} dates, orbit counts { {k: o.count(k) for k in sorted(set(o))} }\n  {d}")


def layers(orbit=None):
    base, post = _s1(BASE_START, BASE_END, orbit), _s1(POST_START, POST_END, orbit)
    vv = base.select("VV")
    p25, p75 = vv.reduce(ee.Reducer.percentile([25])), vv.reduce(ee.Reducer.percentile([75]))
    stats = ee.Image.cat([vv.median().rename("mu"), p75.subtract(p25).divide(1.349).rename("sd"),
                          vv.map(lambda i: i.lt(WATER_DB)).mean().rename("freq")])
    wp = (ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "IND"))
          .filter(ee.Filter.eq("year", 2015)).mosaic())
    return {
        "post_vv_vh": post.mosaic(),
        "baseline_stats": stats,
        "jrc_occurrence": ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence"),
        "dem": ee.ImageCollection("COPERNICUS/DEM/GLO30").select("DEM").mosaic(),
        "worldpop": wp,
    }


def _utm44(lon, lat):
    """WGS84 lon/lat -> UTM zone 44N metres (Krueger series; no external dependency)."""
    import math
    a, f = 6378137.0, 1 / 298.257223563
    n = f / (2 - f); k0, lon0 = 0.9996, math.radians(81.0)
    A = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    al = [n/2 - 2*n**2/3 + 5*n**3/16, 13*n**2/48 - 3*n**3/5, 61*n**3/240]
    phi, lam = math.radians(lat), math.radians(lon) - lon0
    e = math.sqrt(f * (2 - f))
    t = math.sinh(math.atanh(math.sin(phi)) - e * math.atanh(e * math.sin(phi)))
    xi = math.atan2(t, math.cos(lam)); eta = math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    x = eta + sum(al[j] * math.cos(2 * (j + 1) * xi) * math.sinh(2 * (j + 1) * eta) for j in range(3))
    y = xi + sum(al[j] * math.sin(2 * (j + 1) * xi) * math.cosh(2 * (j + 1) * eta) for j in range(3))
    return 500000.0 + k0 * A * x, k0 * A * y


def aoi_grid():
    """AOI bounds in UTM-44N metres, snapped outward to whole tiles (so every layer shares one grid)."""
    w, s_, e, n = AOI_LL
    pts = [_utm44(lo, la) for lo in (w, e) for la in (s_, n)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    fl = lambda v: float(np.floor(v / TILE_M) * TILE_M)
    ce = lambda v: float(np.ceil(v / TILE_M) * TILE_M)
    return fl(min(xs)), fl(min(ys)), ce(max(xs)), ce(max(ys))


def _fetch_tile(img, x0, y0, x1, y1, tries=4):
    region = ee.Geometry.Rectangle([x0, y0, x1, y1], CRS, False)
    for k in range(tries):
        try:
            url = img.unmask(NODATA).toFloat().getDownloadURL(
                {"region": region, "crs": CRS, "crs_transform": [SCALE, 0, x0, 0, -SCALE, y1],
                 "format": "GEO_TIFF", "filePerBand": False})
            r = requests.get(url, timeout=300); r.raise_for_status()
            if r.content[:4] in (b"II*\x00", b"MM\x00*"):
                return r.content
            if r.content[:2] == b"PK":      # multi-band downloads arrive as a zip of single-band tifs
                return r.content
        except Exception as e:
            err = e
        time.sleep(2 * (k + 1))
    raise RuntimeError(f"tile {x0},{y0} failed after {tries} tries: {type(err).__name__}: {err}")


def _tile_to_array(blob, nbands):
    import rasterio
    from rasterio.io import MemoryFile
    if blob[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(blob)); names = sorted(n for n in z.namelist() if n.endswith(".tif"))
        arrs = []
        for n in names:
            with MemoryFile(z.read(n)) as m, m.open() as d: arrs.append(d.read(1))
        return np.stack(arrs)
    with MemoryFile(blob) as m, m.open() as d:
        return d.read()


def stitch(name, tiles, bounds, nbands, band_names):
    import rasterio
    from rasterio.transform import from_origin
    x0, y0, x1, y1 = bounds
    W, H = int((x1 - x0) // SCALE), int((y1 - y0) // SCALE)
    mosaic = np.full((nbands, H, W), NODATA, np.float32)
    for (tx0, ty0, tx1, ty1), arr in tiles:
        c0, r0 = int((tx0 - x0) // SCALE), int((y1 - ty1) // SCALE)
        mosaic[:, r0:r0 + arr.shape[1], c0:c0 + arr.shape[2]] = arr
    os.makedirs(OUT, exist_ok=True)
    path = f"{OUT}/{name}.tif"
    with rasterio.open(path, "w", driver="GTiff", height=H, width=W, count=nbands, dtype="float32", crs=CRS,
                       transform=from_origin(x0, y1, SCALE, SCALE), nodata=NODATA, compress="deflate") as dst:
        dst.write(mosaic); dst.descriptions = tuple(band_names)
    return path


def download_all(orbit=None, workers=6):
    from concurrent.futures import ThreadPoolExecutor
    b = aoi_grid(); x0, y0, x1, y1 = b
    boxes = [(x, y, x + TILE_M, y + TILE_M) for x in np.arange(x0, x1, TILE_M) for y in np.arange(y0, y1, TILE_M)]
    print(f"AOI {int((x1-x0)//SCALE)}x{int((y1-y0)//SCALE)} px @ {SCALE} m, {len(boxes)} tiles/layer")
    names = {"post_vv_vh": ["VV", "VH"], "baseline_stats": ["mu", "sd", "freq"], "jrc_occurrence": ["occurrence"],
             "dem": ["DEM"], "worldpop": ["pop"]}
    for name, img in layers(orbit).items():
        if os.path.exists(f"{OUT}/{name}.tif"): print("skip (exists)", name); continue
        n = len(names[name])
        def one(bx): return bx, _tile_to_array(_fetch_tile(img, *[float(v) for v in bx]), n)
        with ThreadPoolExecutor(workers) as ex: tiles = list(ex.map(one, boxes))
        print("stitched", stitch(name, tiles, b, n, names[name]))
    z = "/content/chennai_ee.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for p in glob.glob(f"{OUT}/*.tif"): f.write(p, os.path.basename(p))
    print("zip ready:", z, f"{os.path.getsize(z)/1e6:.0f} MB")
    return z


def probe():
    """Tiny step-by-step self-test: tells you EXACTLY which Earth Engine step fails (prints OK/FAIL per step)."""
    def step(name, fn):
        try:
            r = fn(); print(f"OK    {name}", "" if r is None else f"-> {r}"); return True
        except Exception as e:
            print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:300]}"); return False
    ok = step("AOI grid (python)", lambda: aoi_grid())
    ok &= step("S1 scene count baseline", lambda: _s1(BASE_START, BASE_END).size().getInfo())
    ok &= step("S1 scene count post", lambda: _s1(POST_START, POST_END).size().getInfo())
    L = {}
    ok &= step("build layers", lambda: L.update(layers()))
    if L:
        x0, y0, _, _ = aoi_grid()
        for n, img in L.items():
            ok &= step(f"download 1 tile: {n}", lambda img=img, n=n: f"{len(_fetch_tile(img, x0 + 22000, y0 + 22000, x0 + 33000, y0 + 33000))/1e6:.2f} MB")
    print("\nPROBE", "PASSED" if ok else "FAILED - send me the FAIL lines")
    return ok
