"""Fetch REAL Chennai geography with NO login (OSM + AWS open elevation).

Sources:
  - OpenStreetMap via a public Overpass mirror: roads, hospitals, shelters, rivers, neighbourhoods.
  - AWS 'elevation-tiles-prod' open terrain tiles: a DEM, mosaicked + sampled onto graph nodes.
Outputs to chennai_real/: graph.gpkg-free (plain JSON + npz), dem.tif, places.json, safe.json, rivers.json.

This is what makes the isolation engine (W5) run on real streets with real topography, independent of
the Earth Engine SAR step (which only replaces the *flood input*, and needs the user's Google login).
"""
from __future__ import annotations
import json, math, os, time
import numpy as np
import requests

OVERPASS_MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
# Chennai city + Adyar/Cooum + coast (lat_s, lon_w, lat_n, lon_e)
BBOX = (12.95, 80.18, 13.18, 80.30)
OUT = "chennai_real"
UA = {"User-Agent": "noncommercial-flood-triage-research/0.1"}
ROAD_CLASSES = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|motorway_link|trunk_link|primary_link|secondary_link"


def _overpass(q, cache=None, rounds=3):
    """Try each mirror; cache raw JSON to disk so a rerun never refetches (and survives rate limits)."""
    if cache:
        os.makedirs(f"{OUT}/cache", exist_ok=True)
        cp = f"{OUT}/cache/{cache}.json"
        if os.path.exists(cp):
            return json.load(open(cp, encoding="utf-8"))
    last = None
    for rnd in range(rounds):
        for m in OVERPASS_MIRRORS:
            try:
                r = requests.post(m, data={"data": q}, timeout=240, headers=UA)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    j = r.json()
                    if cache: json.dump(j, open(cp, "w"))
                    return j
                last = f"{m} -> {r.status_code}"
            except Exception as e:
                last = f"{m} -> {type(e).__name__}"
            time.sleep(2)
        time.sleep(8 * (rnd + 1))
    raise RuntimeError(f"overpass failed (all mirrors): {last}")


def _hav(a, b):
    R = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = math.radians(b[0] - a[0]); dl = math.radians(b[1] - a[1])
    h = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(h))


def fetch_roads():
    s, w, n, e = BBOX
    q = f'[out:json][timeout:180];way["highway"~"{ROAD_CLASSES}"]({s},{w},{n},{e});(._;>;);out body;'
    j = _overpass(q, cache="roads")
    nodes = {el["id"]: (el["lat"], el["lon"]) for el in j["elements"] if el["type"] == "node"}
    ways = [el for el in j["elements"] if el["type"] == "way"]
    print(f"roads: {len(ways)} ways, {len(nodes)} osm-nodes")
    return nodes, ways


def fetch_points():
    s, w, n, e = BBOX
    q = f'''[out:json][timeout:120];
(node["amenity"="hospital"]({s},{w},{n},{e});way["amenity"="hospital"]({s},{w},{n},{e});
 node["amenity"="shelter"]({s},{w},{n},{e});node["emergency"="shelter"]({s},{w},{n},{e}););out center tags;'''
    hosp, shel = [], []
    for el in _overpass(q, cache="points")["elements"]:
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None: continue
        name = el.get("tags", {}).get("name", "unnamed")
        (shel if el.get("tags", {}).get("amenity") == "shelter" or el.get("tags", {}).get("emergency") == "shelter" else hosp).append(
            {"name": name, "lat": lat, "lon": lon})
    q2 = f'[out:json][timeout:120];node["place"~"suburb|neighbourhood|quarter|town|village"]({s},{w},{n},{e});out;'
    places = []
    for el in _overpass(q2, cache="places")["elements"]:
        if "lat" not in el: continue
        t = el.get("tags", {})
        pop = t.get("population", "")
        places.append({"name": t.get("name", "unnamed"), "lat": el["lat"], "lon": el["lon"],
                       "population": int(pop) if pop.isdigit() else None, "place": t.get("place")})
    print(f"points: {len(hosp)} hospitals, {len(shel)} shelters, {len(places)} neighbourhoods")
    return hosp, shel, places


def fetch_rivers():
    s, w, n, e = BBOX
    q = f'[out:json][timeout:120];way["waterway"~"river|canal|stream"]({s},{w},{n},{e});(._;>;);out body;'
    j = _overpass(q, cache="rivers")
    nodes = {el["id"]: (el["lat"], el["lon"]) for el in j["elements"] if el["type"] == "node"}
    lines = [[nodes[r] for r in el["nodes"] if r in nodes] for el in j["elements"] if el["type"] == "way"]
    pts = [p for ln in lines for p in ln]
    print(f"rivers: {len(lines)} waterways, {len(pts)} vertices")
    return lines


# ---------- DEM from AWS open terrain tiles ----------
def _deg2tile(lat, lon, z):
    nn = 2**z
    x = (lon + 180)/360*nn
    y = (1 - math.log(math.tan(math.radians(lat)) + 1/math.cos(math.radians(lat)))/math.pi)/2*nn
    return x, y


def fetch_dem(z=13):
    import rasterio
    from rasterio.merge import merge
    s, w, n, e = BBOX
    os.makedirs(f"{OUT}/cache", exist_ok=True)
    x0, y1 = _deg2tile(n, w, z); x1, y0 = _deg2tile(s, e, z)
    xs = range(int(math.floor(x0)), int(math.floor(x1)) + 1)
    ys = range(int(math.floor(y1)), int(math.floor(y0)) + 1)
    paths = []
    for x in xs:
        for y in ys:
            tp = f"{OUT}/cache/dem_{z}_{x}_{y}.tif"
            if not os.path.exists(tp):
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/geotiff/{z}/{x}/{y}.tif"
                ok = False
                for _ in range(5):
                    try:
                        r = requests.get(url, timeout=90, headers=UA)
                        if r.status_code == 200 and r.content[:2] in (b"II", b"MM"):
                            open(tp, "wb").write(r.content); ok = True; break
                    except Exception:
                        time.sleep(2)
                if not ok: continue
            paths.append(tp)
    dss = [rasterio.open(p) for p in paths]
    mosaic, transform = merge(dss, nodata=-32768)  # tile nodata -3.4e38 breaks float32 merge
    prof = dss[0].profile; [d.close() for d in dss]
    prof.update(height=mosaic.shape[1], width=mosaic.shape[2], transform=transform, count=1, driver="GTiff", nodata=-32768)
    path = f"{OUT}/dem.tif"
    with rasterio.open(path, "w", **prof) as d:
        d.write(mosaic[0], 1)
    print(f"dem: {len(paths)} tiles -> {mosaic.shape[2]}x{mosaic.shape[1]} px  {path}")
    return path


def sample_dem(path, latlons):
    import rasterio
    from rasterio.warp import transform as warp
    with rasterio.open(path) as d:
        band = d.read(1).astype("float32")
        inv = ~d.transform
        lats = [p[0] for p in latlons]; lons = [p[1] for p in latlons]
        xs, ys = warp("EPSG:4326", d.crs, lons, lats)  # tiles are Web Mercator
        out = []
        for x, y in zip(xs, ys):
            col, row = inv * (x, y)
            r, c = int(row), int(col)
            out.append(float(band[r, c]) if 0 <= r < band.shape[0] and 0 <= c < band.shape[1] else np.nan)
    return np.array(out, np.float32)


def build(out=OUT):
    os.makedirs(out, exist_ok=True)
    osm_nodes, ways = fetch_roads()
    hosp, shel, places = fetch_points()
    rivers = fetch_rivers()
    dem_path = fetch_dem()
    # compress node set to those used by ways; reindex 0..N-1
    used = {}
    edges = []
    for way in ways:
        seq = [r for r in way["nodes"] if r in osm_nodes]
        oneway = way.get("tags", {}).get("oneway") in ("yes", "true", "1")
        hw = way.get("tags", {}).get("highway")
        for a, b in zip(seq, seq[1:]):
            for nid in (a, b):
                if nid not in used:
                    used[nid] = len(used)
            edges.append((used[a], used[b], hw, oneway))
    coords = np.zeros((len(used), 2), np.float32)
    for oid, idx in used.items():
        coords[idx] = osm_nodes[oid]
    elev = sample_dem(dem_path, coords.tolist())
    E = [(u, v, _hav(coords[u], coords[v]), hw, bool(ow)) for (u, v, hw, ow) in edges]
    json.dump({"n_nodes": len(used)}, open(f"{out}/meta.json", "w"))
    np.savez(f"{out}/graph.npz", coords=coords, elev=elev,
             edges=np.array([(u, v, L) for u, v, L, hw, ow in E], np.float64),
             edge_oneway=np.array([ow for *_, ow in E], bool),
             edge_class=np.array([hw for *_, hw, ow in E], object))
    json.dump({"hospitals": hosp, "shelters": shel, "places": places}, open(f"{out}/features.json", "w"), indent=1)
    json.dump(rivers, open(f"{out}/rivers.json", "w"))
    print(f"\nBUILD OK -> {out}/  nodes={len(used)} edges={len(E)} elev[min/med/max]="
          f"{np.nanmin(elev):.0f}/{np.nanmedian(elev):.0f}/{np.nanmax(elev):.0f} m")
    return out


if __name__ == "__main__":
    build()
