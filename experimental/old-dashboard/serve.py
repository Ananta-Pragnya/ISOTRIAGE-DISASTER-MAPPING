"""W7 serving layer (optional): FastAPI over the triage output. Run:
    pip install fastapi uvicorn
    uvicorn flood_seg.serve:app --reload
Endpoints: /          -> the dashboard html
           /triage    -> current triage.json
           /recompute?rate=0.5&mc=30 -> rerun the pipeline with new scenario knobs
           /ward/{name}
"""
import json, os
try:
    from fastapi import FastAPI, Query
    from fastapi.responses import JSONResponse, HTMLResponse
except Exception:
    FastAPI = None

DATA = "chennai_real"; DASH = "chennai_triage_dashboard.html"

if FastAPI:
    app = FastAPI(title="Isochrone — Chennai Flood Triage")

    @app.get("/", response_class=HTMLResponse)
    def home():
        return open(DASH, encoding="utf-8").read() if os.path.exists(DASH) else "<h1>Run build_dashboard first</h1>"

    @app.get("/triage")
    def triage():
        return JSONResponse(json.load(open(f"{DATA}/triage.json", encoding="utf-8")))

    @app.get("/recompute")
    def recompute(rate: float = Query(0.5), mc: int = Query(30), safe_elev: float = Query(12.0)):
        from flood_seg.chennai_pipeline import run
        from flood_seg.build_dashboard import build
        out = run(rate=rate, safe_elev=safe_elev, mc=mc)
        build()
        return {"wards_go": out["wards_go"], "wards_verify": out["wards_verify"], "rate": rate, "mc": mc}

    @app.get("/ward/{name}")
    def ward(name: str):
        d = json.load(open(f"{DATA}/triage.json", encoding="utf-8"))
        for r in d["all"]:
            if r["name"].lower() == name.lower():
                return r
        return JSONResponse({"error": "not found"}, status_code=404)
