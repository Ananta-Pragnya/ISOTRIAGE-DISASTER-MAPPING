"""W7: standalone triage dashboard (single HTML, data inlined, opens with no server).
Shows the ranked GO queue, the VERIFY queue (uncertain wards), per-ward TTI confidence intervals,
and a time scrubber that rolls the flood forward hour by hour (W9 forecast)."""
import json

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Isochrone — Chennai Flood Triage</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
 :root{--bg:#0f1419;--panel:#1a2029;--ink:#e6edf3;--mut:#8b98a5;--go:#e5484d;--verify:#f5a623;--safe:#2f9e6f;--line:#2a333f;--acc:#4aa3ff}
 *{box-sizing:border-box}html,body{margin:0;height:100%;font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--ink)}
 #wrap{display:flex;height:100vh}#map{flex:1;position:relative}#side{width:400px;background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column}
 header{padding:15px 18px;border-bottom:1px solid var(--line)}h1{margin:0;font-size:16px}.sub{color:var(--mut);font-size:12px;margin-top:3px}
 .kpis{display:flex;gap:8px;padding:12px 18px;border-bottom:1px solid var(--line)}
 .kpi{flex:1}.kpi b{display:block;font-size:19px}.kpi span{color:var(--mut);font-size:11px}
 .scrub{padding:12px 18px;border-bottom:1px solid var(--line)}
 .scrub .lab{display:flex;justify-content:space-between;font-size:12px;color:var(--mut);margin-bottom:6px}
 .scrub b{color:var(--ink)} input[type=range]{width:100%;accent-color:var(--acc)}
 .tabs{display:flex;border-bottom:1px solid var(--line)}
 .tab{flex:1;text-align:center;padding:9px;cursor:pointer;color:var(--mut);font-size:13px;border-bottom:2px solid transparent}
 .tab.on{color:var(--ink);border-bottom-color:var(--go)} .tab.on.v{border-bottom-color:var(--verify)}
 #list{overflow:auto;flex:1;padding:6px 10px}
 .row{display:flex;align-items:center;gap:10px;padding:9px 8px;border-radius:8px;cursor:pointer}.row:hover{background:#222b36}
 .rank{width:20px;color:var(--mut);text-align:right;font-variant-numeric:tabular-nums}
 .nm{flex:1}.nm small{color:var(--mut);display:block;font-size:11px}
 .tti{text-align:right;font-variant-numeric:tabular-nums;min-width:96px}.tti b{color:var(--go)}
 .cbar{height:4px;border-radius:2px;background:#30363f;margin-top:3px;overflow:hidden}.cbar i{display:block;height:100%;background:var(--safe)}
 .foot{padding:9px 18px;border-top:1px solid var(--line);color:var(--mut);font-size:11px}
 .legend{position:absolute;z-index:500;bottom:12px;left:12px;background:rgba(26,32,41,.92);padding:9px 11px;border-radius:8px;font-size:12px;border:1px solid var(--line)}
 .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}.muted{color:var(--mut)}
</style></head><body>
<div id="wrap">
 <div id="map"><div class="legend">
  <div><span class="dot" style="background:#e5484d"></span>cut off now &nbsp;<span class="dot" style="background:#f5a623"></span>soon &nbsp;<span class="dot" style="background:#8b98a5"></span>later</div>
  <div><span class="dot" style="background:#2f9e6f"></span>hospital &nbsp;<span class="dot" style="background:#4aa3ff"></span>shelter</div>
  <div class="muted" style="margin-top:4px">circle size = people · drag the time slider</div>
 </div></div>
 <div id="side">
  <header><h1>Chennai Flood Triage &mdash; Isochrone</h1>
   <div class="sub">Time-to-isolation on the real road network &middot; __NN__ nodes &middot; water rising __RATE__ m/h</div>   <div id="obsnote" class="sub" style="color:#1e90ff;margin-top:4px;display:none"></div></header>
  <div class="kpis">
   <div class="kpi"><b id="k1"></b><span>cut off by <b id="kh">now</b></span></div>
   <div class="kpi"><b id="k2"></b><span>people affected</span></div>
   <div class="kpi"><b id="k3"></b><span>roads underwater</span></div>
  </div>
  <div class="scrub"><div class="lab"><span>Forecast time</span><span><b id="tlab">+6 h</b> after observation</span></div>
   <input type="range" id="t" min="1" max="__HZ__" value="6"></div>
  <div class="tabs"><div class="tab on" id="tabGo" onclick="setTab('go')">GO &mdash; <span id="ng"></span></div>
   <div class="tab v" id="tabV" onclick="setTab('verify')">VERIFY &mdash; <span id="nv"></span></div></div>
  <div id="list"></div>
  <div class="foot">Score = people &times; urgency(TTI) &times; access &divide; confidence. VERIFY = Monte-Carlo
   disagreement (send a drone/human). Flood input is a terrain scenario, not observed SAR. A human decides.</div>
 </div></div>
<script>
const D=__DATA__;
const el=id=>document.getElementById(id);
function col(t){return t==null?'#8b98a5':t<=2?'#e5484d':t<=6?'#f5564a':t<=12?'#f5a623':'#c9a227';}
let tab='go', hour=6, map, marks={}, layer;
function rowsFor(t){return (t==='go'?D.ranked:D.verify_queue);}
function kpis(){
 const iso=D.ranked.filter(r=>r.tti_h!=null&&r.tti_h<=hour);
 el('k1').textContent=iso.length;
 el('k2').textContent=(iso.reduce((a,r)=>a+r.pop,0)/1000).toFixed(0)+'k';
 const tl=D.timeline[hour-1]; el('k3').textContent=(tl?tl.flooded_node_frac*100:0).toFixed(0)+'%';
 el('kh').textContent='+'+hour+'h'; el('tlab').textContent='+'+hour+' h';
}
function renderList(){
 el('ng').textContent=D.ranked.length; el('nv').textContent=D.verify_queue.length;
 const L=el('list'); L.innerHTML=''; const rows=rowsFor(tab);
 rows.forEach((r,i)=>{
  const dim=(r.tti_h!=null&&r.tti_h>hour)?' style="opacity:.45"':'';
  const iv=(r.tti_p10!=null)?`<span class="muted">[${r.tti_p10}–${r.tti_p90}h]</span>`:'';
  const wet=r.observed_wet?' <span style="color:#1e90ff;font-size:10px;border:1px solid #1e90ff;border-radius:3px;padding:0 3px">flooded now</span>':'';
  const d=document.createElement('div'); d.className='row'; d.innerHTML=
   `<div class="rank"${dim}>${i+1}</div><div class="nm"${dim}>${r.name}${wet}`+
   `<small>~${r.pop.toLocaleString()} ppl · ${r.node_elev} m · p(iso) ${r.p_isolated}</small>`+
   `<div class="cbar"><i style="width:${Math.round((r.confidence||0)*100)}%"></i></div></div>`+
   `<div class="tti"${dim}><b>${r.tti_h==null?'—':r.tti_h+'h'}</b> ${iv}<br>`+
   `<span class="muted">conf ${r.confidence} · ${Math.round(r.score).toLocaleString()}</span></div>`;
  d.onclick=()=>{try{map.setView([r.lat,r.lon],15);marks[r.name]&&marks[r.name].openPopup();}catch(e){}};
  L.appendChild(d);
 });
}
function restyle(){Object.entries(marks).forEach(([nm,m])=>{const r=m._r;
 const on=(r.tti_h!=null&&r.tti_h<=hour); try{m.setStyle({opacity:on?1:.25,fillOpacity:on?.5:.08,color:col(on?r.tti_h:null),fillColor:col(on?r.tti_h:null)});}catch(e){}});}
function setTab(t){tab=t;el('tabGo').classList.toggle('on',t==='go');el('tabV').classList.toggle('on',t==='verify');renderList();}
el('t').oninput=e=>{hour=+e.target.value;kpis();renderList();restyle();};
kpis(); renderList();
if(D.observed&&D.observed.enabled){const nb=el('obsnote');nb.style.display='block';
 nb.textContent='Observed flood from '+D.observed.source+' · '+Math.round(D.observed.node_frac*100)+'% of roads wet now (U-Net on SAR) · '+D.all.filter(r=>r.observed_wet).length+' wards flooded now';}
try{
 map=L.map('map',{zoomControl:true}).setView([13.03,80.24],12);
 L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap &copy; CARTO'}).addTo(map);
 layer=L.layerGroup().addTo(map);
 D.ranked.concat(D.verify_queue).forEach(r=>{const rad=6+15*Math.sqrt(r.pop/40000);
  const m=L.circleMarker([r.lat,r.lon],{radius:rad,weight:2,color:col(r.tti_h),fillColor:col(r.tti_h),fillOpacity:.4}).addTo(layer);
  m._r=r; m.bindPopup(`<b>${r.name}</b><br>TTI <b>${r.tti_h==null?'—':r.tti_h+' h'}</b> [${r.tti_p10}–${r.tti_p90}]<br>`+
   `people ~${r.pop.toLocaleString()} · ${r.node_elev} m<br>confidence ${r.confidence} · ${r.action.toUpperCase()}`);
  marks[r.name]=m;});
 (D.hospitals||[]).forEach(h=>L.circleMarker([h.lat,h.lon],{radius:3,color:'#2f9e6f',weight:0,fillOpacity:.9}).addTo(layer).bindPopup('H '+h.name));
 (D.shelters||[]).forEach(h=>L.circleMarker([h.lat,h.lon],{radius:4,color:'#4aa3ff',weight:0,fillOpacity:.9}).addTo(layer).bindPopup('Shelter '+h.name));
 const overlays={'Wards':layer};
 if(D.observed&&D.observed.enabled){
  const obs=L.layerGroup();
  (D.observed.road_points||[]).forEach(pt=>L.circleMarker([pt[0],pt[1]],{radius:2,color:'#1e90ff',weight:0,fillOpacity:.55}).addTo(obs));
  obs.addTo(map); overlays['Observed flood (SAR)']=obs;
 }
 L.control.layers(null,overlays,{collapsed:false}).addTo(map);
 restyle();
}catch(e){el('map').innerHTML='<div style="padding:24px;color:#8b98a5">Map needs internet (Leaflet). The queues + scrubber on the right work offline.</div>';}
</script></body></html>"""


def build(triage="chennai_real/triage.json", out="chennai_triage_dashboard.html"):
    d = json.load(open(triage, encoding="utf-8"))
    html = (TEMPLATE.replace("__DATA__", json.dumps(d, separators=(",", ":")))
            .replace("__RATE__", str(d["rate_m_per_h"])).replace("__HZ__", str(d["horizon_h"]))
            .replace("__NN__", f"{d['n_nodes']:,}"))
    open(out, "w", encoding="utf-8").write(html)
    print(f"dashboard -> {out}  ({len(html)//1024} KB · {len(d['ranked'])} GO · {len(d['verify_queue'])} VERIFY · scrub 1-{d['horizon_h']}h)")
    return out


if __name__ == "__main__":
    build()
