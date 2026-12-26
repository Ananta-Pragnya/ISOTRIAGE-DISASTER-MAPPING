/* Isochrone workstation — canvas map.

   139,479 road segments are far too many to re-path every frame, so the
   geometry is baked once into Path2D objects held in WORLD coordinates and
   re-stroked under a canvas transform. Panning and zooming therefore cost
   twelve stroke calls, not a hundred thousand lineTo calls; only a change of
   scenario hour rebuilds the failure-state buckets. */

(() => {
  'use strict';

  const cv = document.getElementById('map');
  const ctx = cv.getContext('2d', { alpha: false });
  const stage = document.getElementById('stage');

  /* The base network is deliberately quiet. At t+0 roughly 97% of edges are
     passable, so "passable" is the ground colour of the whole map; only
     failure and imminent failure are allowed to carry saturation. */
  const COL = {
    bg:     '#0A0E13',
    never:  '#1E2730',
    open:   '#24454F',
    soon:   '#C08E42',
    failed: '#C8584C',
    safe:   'rgba(91,156,128,0.16)',
    river:  '#27485E',
    care:   '#5B9C80',
    standin:'rgba(200,88,76,0.45)',
    route:  '#8FE2F2',
    sel:    '#FFFFFF',
  };
  const WIDTH = [1.5, 0.95, 0.45];                // screen px by road tier
  const ELEV_RAMP = ['#17222B', '#1C2B35', '#22343D', '#2A3E45',
                     '#33494C', '#3E5553', '#4A625B', '#586F64'];

  const net = ISO.net, st = ISO.state;

  /* tier per edge: 0 arterial, 1 distributor, 2 local */
  const TIER = (() => {
    const map = { 0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 8: 1, 6: 2, 7: 2, 9: 2 };
    const t = new Uint8Array(net.m);
    for (let i = 0; i < net.m; i++) t[i] = map[net.cls[i]];
    return t;
  })();

  /* ---------- static geometry, built once -------------------------- */

  let pathSafe = null, pathRiver = null, pathsElev = null, pathStandin = null;

  function buildStatic() {
    const { e, elev, safeElev, elevLo, elevHi } = net;
    const safeQ = Math.round((safeElev - elevLo) / (elevHi - elevLo) * 255);

    pathSafe = new Path2D();
    pathsElev = Array.from({ length: 8 }, () => new Path2D());
    for (let i = 0; i < net.m; i++) {
      const u = e[i * 2], v = e[i * 2 + 1];
      if (elev[u] >= safeQ && elev[v] >= safeQ) {
        pathSafe.moveTo(ISO.wx[u], ISO.wy[u]);
        pathSafe.lineTo(ISO.wx[v], ISO.wy[v]);
      }
      const band = Math.min(7, Math.floor((elev[u] + elev[v]) / 2 / 256 * 8));
      pathsElev[band].moveTo(ISO.wx[u], ISO.wy[u]);
      pathsElev[band].lineTo(ISO.wx[v], ISO.wy[v]);
    }

    pathRiver = new Path2D();
    for (const line of ISO.context.rivers) {
      for (let k = 0; k < line.length; k++) {
        const x = ISO.projX(line[k][1]), y = ISO.projY(line[k][0]);
        if (k === 0) pathRiver.moveTo(x, y); else pathRiver.lineTo(x, y);
      }
    }

    pathStandin = new Path2D();
    for (const [la, lo] of ISO.context.standin_wet) {
      const x = ISO.projX(lo), y = ISO.projY(la);
      pathStandin.moveTo(x, y);
      pathStandin.lineTo(x, y);
    }
  }

  /* ---------- failure-state geometry, rebuilt per hour ------------- */

  let pathsState = null, stateCounts = [0, 0, 0, 0], builtHour = -1;

  function buildState(t) {
    if (t === builtHour) return;
    builtHour = t;
    const limit = t * 100;                       // tau is stored in centi-hours
    const soon = (t + 6) * 100;
    pathsState = [0, 1, 2, 3].map(() => [new Path2D(), new Path2D(), new Path2D()]);
    stateCounts = [0, 0, 0, 0];

    const { e, tau } = net, wx = ISO.wx, wy = ISO.wy;
    for (let i = 0; i < net.m; i++) {
      const tv = tau[i];
      let s;
      if (tv === ISO.NEVER) s = 3;
      else if (tv <= limit) s = 0;
      else if (tv <= soon) s = 1;
      else s = 2;
      stateCounts[s]++;
      const p = pathsState[s][TIER[i]];
      const u = e[i * 2], v = e[i * 2 + 1];
      p.moveTo(wx[u], wy[u]);
      p.lineTo(wx[v], wy[v]);
    }

    ISO.bind('leg_failed', ISO.fmtInt(stateCounts[0]));
    ISO.bind('leg_soon', ISO.fmtInt(stateCounts[1]));
    ISO.bind('leg_open', ISO.fmtInt(stateCounts[2]));
    ISO.bind('leg_never', ISO.fmtInt(stateCounts[3]));
  }

  /* ---------- view ------------------------------------------------- */

  const view = { cx: 0.5, cy: 0.5, scale: 1000 };
  let W = 0, H = 0, dpr = 1;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = stage.clientWidth;
    H = stage.clientHeight;
    cv.width = Math.round(W * dpr);
    cv.height = Math.round(H * dpr);
    render();
  }

  function fit() {
    const pad = 26;
    view.scale = Math.min((W - pad * 2) / ISO.WORLD.w, (H - pad * 2) / ISO.WORLD.h);
    view.cx = ISO.WORLD.w / 2;
    view.cy = ISO.WORLD.h / 2;
    render();
  }

  const sx = x => (x - view.cx) * view.scale + W / 2;
  const sy = y => (y - view.cy) * view.scale + H / 2;
  const ux = px => (px - W / 2) / view.scale + view.cx;
  const uy = py => (py - H / 2) / view.scale + view.cy;

  /* ---------- render ------------------------------------------------ */

  function render() {
    if (!W || !H) return;
    buildState(st.t);

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = COL.bg;
    ctx.fillRect(0, 0, W, H);

    ctx.save();
    ctx.setTransform(dpr * view.scale, 0, 0, dpr * view.scale,
                     dpr * (W / 2 - view.cx * view.scale),
                     dpr * (H / 2 - view.cy * view.scale));
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    const px = 1 / view.scale;

    if (st.layers.safe) {
      ctx.strokeStyle = COL.safe;
      ctx.lineWidth = 3.4 * px;
      ctx.stroke(pathSafe);
    }

    if (st.layers.terrain) {
      for (let b = 0; b < 8; b++) {
        ctx.strokeStyle = ELEV_RAMP[b];
        ctx.lineWidth = 0.8 * px;
        ctx.stroke(pathsElev[b]);
      }
    }

    if (st.layers.roads) {
      // draw quiet states first so failures sit on top
      for (const s of [3, 2, 1, 0]) {
        ctx.strokeStyle = [COL.failed, COL.soon, COL.open, COL.never][s];
        for (let tier = 2; tier >= 0; tier--) {
          ctx.lineWidth = WIDTH[tier] * px;
          ctx.stroke(pathsState[s][tier]);
        }
      }
    }

    if (st.layers.rivers) {
      ctx.strokeStyle = COL.river;
      ctx.lineWidth = 2.2 * px;
      ctx.stroke(pathRiver);
    }

    if (st.layers.standin) {
      ctx.strokeStyle = COL.standin;
      ctx.lineWidth = 2.6 * px;
      ctx.lineCap = 'round';
      ctx.stroke(pathStandin);
    }

    ctx.restore();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    if (st.layers.route) drawRoute();
    if (st.layers.care) drawCare();
    if (st.layers.places) drawPlaces();

    drawScalebar();
  }

  function drawCare() {
    ctx.fillStyle = COL.care;
    for (const h of ISO.context.hospitals) {
      const x = sx(ISO.projX(h.lon)), y = sy(ISO.projY(h.lat));
      if (x < -4 || y < -4 || x > W + 4 || y > H + 4) continue;
      ctx.fillRect(x - 1.4, y - 1.4, 2.8, 2.8);
    }
    ctx.strokeStyle = COL.care;
    ctx.lineWidth = 1.3;
    for (const s of ISO.context.shelters) {
      const x = sx(ISO.projX(s.lon)), y = sy(ISO.projY(s.lat));
      ctx.beginPath();
      ctx.moveTo(x, y - 4.5); ctx.lineTo(x + 4.5, y); ctx.lineTo(x, y + 4.5); ctx.lineTo(x - 4.5, y);
      ctx.closePath();
      ctx.stroke();
    }
  }

  function radiusFor(pop) {
    if (!pop) return 1.6;
    return Math.max(1.6, Math.min(5, Math.sqrt(pop) / 55));
  }

  function drawPlaces() {
    const t = st.t;
    // Settlements that are still connected stay faint: with 387 of them a
    // full-strength ring each would out-shout the road network behind.
    for (const p of ISO.places) {
      const x = sx(ISO.projX(p.lon)), y = sy(ISO.projY(p.lat));
      if (x < -12 || y < -12 || x > W + 12 || y > H + 12) continue;
      const r = radiusFor(p.pop);
      const cut = ISO.isCut(p, t);
      const unsure = (p.conf ?? 1) < 0.5;

      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      if (cut) {
        ctx.fillStyle = 'rgba(200,88,76,0.8)';
        ctx.fill();
        ctx.strokeStyle = '#E08478';
        ctx.lineWidth = 1;
      } else {
        ctx.fillStyle = 'rgba(10,14,19,0.75)';
        ctx.fill();
        ctx.strokeStyle = p.action === 'verify'
          ? 'rgba(201,154,74,0.62)' : 'rgba(53,194,222,0.5)';
        ctx.lineWidth = 0.9;
      }
      ctx.setLineDash(unsure ? [1.6, 1.6] : []);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    const sel = st.selected == null ? null : ISO.places[st.selected];
    if (sel) {
      const x = sx(ISO.projX(sel.lon)), y = sy(ISO.projY(sel.lat));
      const r = radiusFor(sel.pop);
      ctx.strokeStyle = COL.sel;
      ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.arc(x, y, r + 5, 0, Math.PI * 2); ctx.stroke();

      ctx.font = '600 11.5px "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif';
      const label = sel.name;
      const w = ctx.measureText(label).width;
      ctx.fillStyle = 'rgba(10,14,19,0.88)';
      ctx.fillRect(x + r + 9, y - 9, w + 10, 18);
      ctx.fillStyle = '#E3EAF0';
      ctx.fillText(label, x + r + 14, y + 4);
    }
  }

  function drawRoute() {
    if (st.selected == null) return;
    const p = ISO.places[st.selected];
    if (p.route < 0) return;
    const pts = ISO.routePoints(p.route);

    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (const pass of [0, 1]) {
      ctx.beginPath();
      for (let k = 0; k < pts.length; k += 2) {
        const x = sx(pts[k]), y = sy(pts[k + 1]);
        if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = pass === 0 ? 'rgba(53,194,222,0.22)' : COL.route;
      ctx.lineWidth = pass === 0 ? 7 : 1.8;
      ctx.stroke();
    }

    if (p.bneck) {
      const x = sx(ISO.projX(p.bneck.lon)), y = sy(ISO.projY(p.bneck.lat));
      ctx.beginPath();
      ctx.moveTo(x, y - 6); ctx.lineTo(x + 6, y); ctx.lineTo(x, y + 6); ctx.lineTo(x - 6, y);
      ctx.closePath();
      ctx.fillStyle = '#C8584C';
      ctx.fill();
      ctx.strokeStyle = '#0A0E13';
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
  }

  function drawScalebar() {
    const line = document.getElementById('scalebar-line');
    const label = document.getElementById('scalebar-label');
    if (!line) return;
    const mPerPx = ISO.metresPerWorld / view.scale;
    const target = 90 * mPerPx;
    const pow = Math.pow(10, Math.floor(Math.log10(target)));
    const nice = [1, 2, 5, 10].map(k => k * pow).find(v => v >= target * 0.55) || pow * 10;
    line.style.width = Math.round(nice / mPerPx) + 'px';
    label.textContent = nice >= 1000 ? (nice / 1000) + ' km' : nice + ' m';
  }

  /* ---------- interaction -------------------------------------------- */

  function pick(px, py) {
    const wxp = ux(px), wyp = uy(py);
    let best = null, bestD = (14 / view.scale) ** 2;
    for (const p of ISO.places) {
      const dx = ISO.projX(p.lon) - wxp, dy = ISO.projY(p.lat) - wyp;
      const d = dx * dx + dy * dy;
      if (d < bestD) { bestD = d; best = p.i; }
    }
    return best;
  }

  let drag = null;

  cv.addEventListener('pointerdown', ev => {
    cv.setPointerCapture(ev.pointerId);
    drag = { x: ev.offsetX, y: ev.offsetY, cx: view.cx, cy: view.cy, moved: 0 };
    cv.classList.add('is-drag');
  });

  cv.addEventListener('pointermove', ev => {
    if (drag) {
      const dx = ev.offsetX - drag.x, dy = ev.offsetY - drag.y;
      drag.moved = Math.max(drag.moved, Math.abs(dx) + Math.abs(dy));
      view.cx = drag.cx - dx / view.scale;
      view.cy = drag.cy - dy / view.scale;
      render();
    }
    const ll = document.getElementById('cursor-ll');
    if (ll) {
      ll.textContent = ISO.unprojLat(uy(ev.offsetY)).toFixed(4) + '° N  ' +
                       ISO.unprojLon(ux(ev.offsetX)).toFixed(4) + '° E';
    }
  });

  function endDrag(ev) {
    if (drag && drag.moved < 4) {
      const hit = pick(ev.offsetX, ev.offsetY);
      if (hit != null) ISO.emit('select', hit);
    }
    drag = null;
    cv.classList.remove('is-drag');
  }
  cv.addEventListener('pointerup', endDrag);
  cv.addEventListener('pointercancel', () => { drag = null; cv.classList.remove('is-drag'); });

  cv.addEventListener('wheel', ev => {
    ev.preventDefault();
    const k = Math.exp(-ev.deltaY * 0.0014);
    zoomAt(ev.offsetX, ev.offsetY, k);
  }, { passive: false });

  function zoomAt(px, py, k) {
    const bx = ux(px), by = uy(py);
    view.scale = Math.max(60, Math.min(260000, view.scale * k));
    view.cx = bx - (px - W / 2) / view.scale;
    view.cy = by - (py - H / 2) / view.scale;
    render();
  }

  document.getElementById('zoom-in').onclick = () => zoomAt(W / 2, H / 2, 1.5);
  document.getElementById('zoom-out').onclick = () => zoomAt(W / 2, H / 2, 1 / 1.5);
  document.getElementById('zoom-fit').onclick = fit;

  function flyTo(p) {
    view.cx = ISO.projX(p.lon);
    view.cy = ISO.projY(p.lat);
    view.scale = Math.max(view.scale, 5200);
    render();
  }

  /* ---------- wiring --------------------------------------------------- */

  buildStatic();
  new ResizeObserver(resize).observe(stage);

  ISO.on('time', render);
  ISO.on('layers', render);
  ISO.on('select', i => {
    st.selected = i;
    render();
  });
  ISO.on('locate', i => { flyTo(ISO.places[i]); });
  ISO.on('shown', v => { if (v !== 'map') return; resize(); requestAnimationFrame(resize); });

  ISO.map = { render, fit, resize, flyTo };

  /* Size and frame the map now, not only in a frame callback. A page opened in
     a background tab is never given a frame, so requestAnimationFrame alone
     left the canvas at its default 300x150 with nothing drawn until the tab
     was focused. The second pass catches layout that settles after this one. */
  resize(); fit();
  requestAnimationFrame(() => { resize(); fit(); });
  ISO.onDprChange(resize);
})();
