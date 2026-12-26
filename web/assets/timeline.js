/* Isochrone workstation — scenario timeline.
   Two series over the 48-hour horizon: road nodes under water (area) and
   settlements that have lost every route to safe ground (step line). */

(() => {
  'use strict';

  const cv = document.getElementById('tlchart');
  const ctx = cv.getContext('2d');
  const scrub = document.getElementById('scrub');
  const playBtn = document.getElementById('play');
  const rows = ISO.context.timeline;
  const HOR = rows.length;
  const MAXW = Math.max(...rows.map(r => r.wards_isolated));

  scrub.max = String(HOR);

  let W = 0, H = 0, dpr = 1;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = cv.clientWidth; H = cv.clientHeight;
    cv.width = Math.round(W * dpr);
    cv.height = Math.round(H * dpr);
    draw();
  }

  const PADL = 34, PADR = 8, PADT = 8, PADB = 16;
  const px = h => PADL + (h / HOR) * (W - PADL - PADR);
  const pyFrac = f => PADT + (1 - f) * (H - PADT - PADB);
  const pyWard = w => PADT + (1 - w / MAXW) * (H - PADT - PADB);

  function draw() {
    if (!W || !H) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    // hour grid
    ctx.strokeStyle = '#18222C';
    ctx.fillStyle = '#8496A6';
    ctx.font = '9.5px "Cascadia Mono",ui-monospace,Consolas,monospace';
    ctx.lineWidth = 1;
    for (let h = 0; h <= HOR; h += 6) {
      const x = Math.round(px(h)) + 0.5;
      ctx.beginPath(); ctx.moveTo(x, PADT); ctx.lineTo(x, H - PADB); ctx.stroke();
      ctx.textAlign = h === 0 ? 'left' : (h === HOR ? 'right' : 'center');
      ctx.fillText('t+' + h, x, H - 4);
    }

    // flooded-node fraction, as an area
    ctx.beginPath();
    ctx.moveTo(px(0), pyFrac(0));
    rows.forEach(r => ctx.lineTo(px(r.h), pyFrac(r.flooded_node_frac)));
    ctx.lineTo(px(HOR), pyFrac(0));
    ctx.closePath();
    ctx.fillStyle = 'rgba(47,110,128,0.28)';
    ctx.fill();
    ctx.beginPath();
    rows.forEach((r, i) => {
      const x = px(r.h), y = pyFrac(r.flooded_node_frac);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = '#2F6E80';
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // settlements isolated, as a step line
    ctx.beginPath();
    let prevY = pyWard(0);
    ctx.moveTo(px(0), prevY);
    rows.forEach(r => {
      const x = px(r.h), y = pyWard(r.wards_isolated);
      ctx.lineTo(x, prevY); ctx.lineTo(x, y);
      prevY = y;
    });
    ctx.strokeStyle = '#C8584C';
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // left axis: settlement count
    ctx.fillStyle = '#8496A6';
    ctx.textAlign = 'right';
    ctx.fillText(String(MAXW), PADL - 6, PADT + 8);
    ctx.fillText('0', PADL - 6, H - PADB - 1);

    // playhead
    const x = Math.round(px(ISO.state.t)) + 0.5;
    ctx.beginPath();
    ctx.moveTo(x, PADT - 4); ctx.lineTo(x, H - PADB);
    ctx.strokeStyle = '#35C2DE';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = '#35C2DE';
    ctx.beginPath();
    ctx.moveTo(x, PADT - 5); ctx.lineTo(x + 3.5, PADT - 9); ctx.lineTo(x - 3.5, PADT - 9);
    ctx.closePath();
    ctx.fill();
  }

  /* ---------- time ------------------------------------------------- */

  function setTime(t) {
    const v = Math.max(0, Math.min(HOR, Math.round(t)));
    if (v === ISO.state.t) return;
    ISO.state.t = v;
    syncLabels();
    draw();
    ISO.emit('time', v);
  }

  function syncLabels() {
    const t = ISO.state.t;
    const row = ISO.timelineAt(t);
    const label = 't+' + t + ' h';
    scrub.value = String(t);
    ISO.bind('t_label', label);
    ISO.bind('tl_t', label);
    ISO.bind('hud_time', label);
    ISO.bind('tl_iso', ISO.fmtInt(row.wards_isolated));
    ISO.bind('tl_people', ISO.fmtPeople(row.people));
    ISO.bind('tl_frac', ISO.fmtPct(row.flooded_node_frac));
    ISO.bind('hud_iso', ISO.fmtInt(row.wards_isolated));
    ISO.bind('hud_people', ISO.fmtPeople(row.people));
  }

  scrub.addEventListener('input', () => setTime(Number(scrub.value)));

  /* ---------- play ------------------------------------------------- */

  let timer = null;
  function stop() {
    clearInterval(timer); timer = null;
    playBtn.textContent = '▶';
    playBtn.setAttribute('aria-label', 'Play the scenario');
  }
  function start() {
    if (ISO.state.t >= HOR) setTime(0);
    playBtn.textContent = '❚❚';
    playBtn.setAttribute('aria-label', 'Pause the scenario');
    timer = setInterval(() => {
      if (ISO.state.t >= HOR) { stop(); return; }
      setTime(ISO.state.t + 1);
    }, 420);
  }
  playBtn.addEventListener('click', () => (timer ? stop() : start()));

  document.addEventListener('keydown', ev => {
    if (ISO.state.view !== 'map') return;
    const tag = (ev.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea') return;
    if (ev.key === 'ArrowRight') { stop(); setTime(ISO.state.t + 1); ev.preventDefault(); }
    if (ev.key === 'ArrowLeft') { stop(); setTime(ISO.state.t - 1); ev.preventDefault(); }
    if (ev.key === ' ') { timer ? stop() : start(); ev.preventDefault(); }
  });

  new ResizeObserver(resize).observe(cv.parentElement);
  ISO.on('shown', v => { if (v !== 'map') return; resize(); requestAnimationFrame(resize); });

  syncLabels();
  resize();            /* first paint: a background tab gets no frame */
  requestAnimationFrame(resize);
  ISO.onDprChange(resize);
  ISO.timeline = { setTime, draw, stop };
})();
