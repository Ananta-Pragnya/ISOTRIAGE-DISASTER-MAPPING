/* Isochrone workstation — the four analysis views.
   Every number here is read from the generated bundle; none is written by hand. */

(() => {
  'use strict';

  const A = ISO.analysis;
  const esc = s => String(s).replace(/[&<>"]/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  /* ================================================================
     1. BASELINE — does the graph step change the answer?
     ================================================================ */

  function rankdata(values) {
    const order = values.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
    const r = new Array(values.length);
    let i = 0;
    while (i < order.length) {
      let j = i;
      while (j + 1 < order.length && order[j + 1][0] === order[i][0]) j++;
      const avg = (i + j) / 2 + 1;            // average rank over the tie block
      for (let k = i; k <= j; k++) r[order[k][1]] = avg;
      i = j + 1;
    }
    return r;
  }

  const bScatter = document.getElementById('b-scatter');

  function drawScatter() {
    if (!bScatter) return;
    const rows = A.baseline.table;
    const ctx = bScatter.getContext('2d');
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = bScatter.clientWidth, H = bScatter.clientHeight;
    if (!W || !H) return;
    bScatter.width = Math.round(W * dpr);
    bScatter.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const tti = rows.map(r => (r.never_isolated || r.tti_h == null) ? Infinity : r.tti_h);
    const area = rows.map(r => -(r.area_inund_now ?? 0));
    const rT = rankdata(tti), rA = rankdata(area);
    const n = rows.length;

    const netOnly = new Set(A.baseline.metrics.network_only_urgent.places.map(p => p.name));
    const extOnly = new Set(A.baseline.metrics.extent_only_flooded.places.map(p => p.name));

    const L = 46, R = 14, T = 14, B = 36;
    // Rank 1 is "most urgent" and "most flooded". Put both at the far end of
    // their axis so agreement reads as a rising diagonal, not a falling one.
    const px = r => L + ((n - r) / n) * (W - L - R);
    const py = r => T + (r / n) * (H - T - B);

    ctx.strokeStyle = '#1C2630';
    ctx.lineWidth = 1;
    ctx.strokeRect(L + 0.5, T + 0.5, W - L - R, H - T - B);
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = '#26343F';
    ctx.beginPath(); ctx.moveTo(px(n), py(n)); ctx.lineTo(px(0), py(0)); ctx.stroke();
    ctx.setLineDash([]);

    /* The two big tie blocks are a real property of the comparison, not noise:
       settlements with no water in the buffer at 12 h all share one extent rank,
       and settlements never isolated inside the horizon all share one TTI rank.
       Name them rather than leaving two unexplained stripes. */
    const dryN = rows.filter(r => !(r.area_inund_now > 0)).length;
    const neverN = rows.filter(r => r.never_isolated || r.tti_h == null).length;
    const dryRank = n - (dryN - 1) / 2;
    const neverRank = n - (neverN - 1) / 2;

    ctx.strokeStyle = 'rgba(71,88,104,0.5)';
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(px(dryRank), T); ctx.lineTo(px(dryRank), H - B);
    ctx.moveTo(L, py(neverRank)); ctx.lineTo(W - R, py(neverRank));
    ctx.stroke();
    ctx.setLineDash([]);

    for (const hot of [false, true]) {
      for (let i = 0; i < n; i++) {
        const nm = rows[i].name;
        const isHot = netOnly.has(nm) || extOnly.has(nm);
        if (isHot !== hot) continue;
        ctx.fillStyle = hot ? (netOnly.has(nm) ? '#35C2DE' : '#C99A4A')
                            : 'rgba(159,176,190,0.45)';
        ctx.beginPath();
        ctx.arc(px(rA[i]), py(rT[i]), hot ? 3.6 : 2, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    ctx.font = '10px "Cascadia Mono",ui-monospace,Consolas,monospace';
    ctx.fillStyle = '#8496A6';
    ctx.textAlign = 'center';
    ctx.fillText('inundation-extent rank at 12 h  →  most flooded', (L + W - R) / 2, H - 11);
    ctx.save();
    ctx.translate(13, (T + H - B) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillText('isolation rank  →  soonest cut off', 0, 0);
    ctx.restore();

    ctx.textAlign = 'left';
    ctx.fillStyle = '#9FB0BE';
    ctx.fillText(`${dryN} dry at 12 h (tied)`, px(dryRank) + 6, H - B - 8);
    ctx.fillText(`${neverN} never isolated (tied)`, L + 7, py(neverRank) - 6);

    const lx = L + 10, ly = H - B - 34;
    ctx.fillStyle = '#35C2DE';
    ctx.fillText('● urgent by network only', lx, ly);
    ctx.fillStyle = '#C99A4A';
    ctx.fillText('● flooded by extent only', lx, ly + 14);
  }

  function fillBaseline() {
    const m = A.baseline.metrics;
    ISO.bind('b_n', ISO.fmtInt(m.cohort_n));
    ISO.bind('b_sp_now', ISO.fmt3(m.spearman_tti_urgency_vs.area_inund_now));
    ISO.bind('b_sp_hor', ISO.fmt3(m.spearman_tti_urgency_vs.area_inund_horizon));
    ISO.bind('b_jac', ISO.fmt2(m.topk_jaccard_vs_tti.area_inund_now));
    ISO.bind('b_sp_hosp', ISO.fmt3(m.spearman_tti_urgency_vs.neg_dist_hospital));

    const sweep = document.querySelector('#b-sweep tbody');
    sweep.innerHTML = m.decision_time_sweep.rows.map(r => `<tr>
      <td>t+${r.decision_h} h</td>
      <td class="num">${r.water_level_m.toFixed(1)} m</td>
      <td class="num">${r.auc_vs_isolation_label.toFixed(3)}</td>
      <td class="num">${r.spearman_vs_tti_urgency.toFixed(3)}</td>
      <td class="num">${ISO.fmtPct(r.mean_inund_fraction)}</td>
    </tr>`).join('');

    const caseRow = p => `<li>
      <span class="cs__n">${esc(p.name)}</span>
      <span class="cs__d">TTI ${p.tti_h.toFixed(1)} h · ${ISO.fmtPct(p.area_inund_now)} inundated · ${p.node_elev.toFixed(1)} m · isolation rank ${p.tti_rank} vs extent rank ${p.area_now_rank}</span>
    </li>`;
    document.getElementById('b-netonly').innerHTML =
      m.network_only_urgent.places.map(caseRow).join('');
    document.getElementById('b-extonly').innerHTML =
      m.extent_only_flooded.places.map(caseRow).join('');
  }

  /* ================================================================
     2. ALGORITHM — the widest-path explorer
     ================================================================ */

  const NEVER = Infinity;
  const NODES = {
    WardA:    { x: 0.13, y: 0.30, kind: 'ward' },
    WardB:    { x: 0.13, y: 0.68, kind: 'ward' },
    WardC:    { x: 0.47, y: 0.90, kind: 'ward' },
    WardD:    { x: 0.52, y: 0.08, kind: 'ward' },
    J1:       { x: 0.50, y: 0.50, kind: 'junction' },
    Hospital: { x: 0.88, y: 0.22, kind: 'safe' },
    Shelter:  { x: 0.88, y: 0.76, kind: 'safe' },
  };
  const EDGES = [
    { u: 'WardA', v: 'Hospital', t: 4 },
    { u: 'WardA', v: 'J1', t: 1 },
    { u: 'J1', v: 'Shelter', t: 9 },
    { u: 'WardB', v: 'J1', t: 2 },
    { u: 'WardC', v: 'Shelter', t: 0 },
    { u: 'WardD', v: 'Hospital', t: NEVER },
  ];
  const WARDS = ['WardA', 'WardB', 'WardC', 'WardD'];
  const SAFE = new Set(['Hospital', 'Shelter']);
  const SLIDER_MAX = 13;                    // the top notch means "never fails"

  let stepIdx = 0;

  /* The same reverse-time union-find as widest_path_exercise.py. */
  function solve(edges) {
    const parent = {}, safe = {};
    Object.keys(NODES).forEach(n => { parent[n] = n; safe[n] = SAFE.has(n); });
    const find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
    const union = (a, b) => {
      const ra = find(a), rb = find(b);
      if (ra === rb) return;
      parent[ra] = rb;
      safe[rb] = safe[rb] || safe[ra];
    };

    const tti = {}, pending = new Set();
    WARDS.forEach(w => (SAFE.has(w) ? (tti[w] = NEVER) : pending.add(w)));

    const sorted = edges.slice().sort((a, b) => b.t - a.t);
    const steps = [];
    let i = 0;
    while (i < sorted.length) {
      const t = sorted[i].t;
      const added = [];
      while (i < sorted.length && sorted[i].t === t) { union(sorted[i].u, sorted[i].v); added.push(sorted[i]); i++; }
      const newly = [...pending].filter(w => safe[find(w)]);
      newly.forEach(w => { tti[w] = t; pending.delete(w); });
      steps.push({ t, added, newly });
    }
    pending.forEach(w => (tti[w] = 0));
    return { tti, steps, sorted };
  }

  /* Enumerate simple paths on a seven-node graph and keep the widest. */
  function widestPath(edges, from) {
    const adj = {};
    Object.keys(NODES).forEach(n => (adj[n] = []));
    edges.forEach(e => { adj[e.u].push([e.v, e.t]); adj[e.v].push([e.u, e.t]); });

    let best = { cap: -1, path: null };
    (function walk(node, seen, cap, path) {
      if (SAFE.has(node)) {
        if (cap > best.cap) best = { cap, path: path.slice() };
        return;
      }
      for (const [nxt, t] of adj[node]) {
        if (seen.has(nxt)) continue;
        seen.add(nxt); path.push(nxt);
        walk(nxt, seen, Math.min(cap, t), path);
        path.pop(); seen.delete(nxt);
      }
    })(from, new Set([from]), NEVER, [from]);
    return best;
  }

  const aCanvas = document.getElementById('a-graph');

  function drawGraph() {
    if (!aCanvas) return;
    const ctx = aCanvas.getContext('2d');
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = aCanvas.clientWidth, H = aCanvas.clientHeight;
    if (!W || !H) return;
    aCanvas.width = Math.round(W * dpr);
    aCanvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    const PAD = 46;
    const X = f => PAD + f * (W - PAD * 2);
    const Y = f => PAD + f * (H - PAD * 2);

    const { steps } = solve(EDGES);
    const appliedEdges = new Set();
    for (let s = 0; s < stepIdx && s < steps.length; s++) {
      steps[s].added.forEach(e => appliedEdges.add(e));
    }

    // components under the edges applied so far
    const parent = {};
    Object.keys(NODES).forEach(n => (parent[n] = n));
    const find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
    appliedEdges.forEach(e => { const a = find(e.u), b = find(e.v); if (a !== b) parent[a] = b; });
    const safeRoots = new Set([...SAFE].map(find));

    // edges
    EDGES.forEach(e => {
      const a = NODES[e.u], b = NODES[e.v];
      const on = appliedEdges.has(e);
      ctx.beginPath();
      ctx.moveTo(X(a.x), Y(a.y));
      ctx.lineTo(X(b.x), Y(b.y));
      ctx.strokeStyle = on ? '#35C2DE' : '#26343F';
      ctx.lineWidth = on ? 2 : 1.3;
      ctx.setLineDash(on ? [] : [4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);

      const mx = (X(a.x) + X(b.x)) / 2, my = (Y(a.y) + Y(b.y)) / 2;
      const label = e.t === NEVER ? 'never' : 'τ ' + e.t;
      ctx.font = '11px "Cascadia Mono",ui-monospace,Consolas,monospace';
      const w = ctx.measureText(label).width;
      ctx.fillStyle = '#0D1319';
      ctx.fillRect(mx - w / 2 - 5, my - 9, w + 10, 17);
      ctx.strokeStyle = '#1C2630';
      ctx.lineWidth = 1;
      ctx.strokeRect(mx - w / 2 - 5.5, my - 9.5, w + 11, 18);
      ctx.fillStyle = on ? '#8FE2F2' : '#9FB0BE';
      ctx.textAlign = 'center';
      ctx.fillText(label, mx, my + 4);
    });

    // nodes
    Object.entries(NODES).forEach(([name, p]) => {
      const x = X(p.x), y = Y(p.y);
      const joined = safeRoots.has(find(name));
      const r = p.kind === 'junction' ? 7 : 13;

      ctx.beginPath();
      if (p.kind === 'safe') {
        ctx.moveTo(x, y - r); ctx.lineTo(x + r, y); ctx.lineTo(x, y + r); ctx.lineTo(x - r, y);
        ctx.closePath();
      } else {
        ctx.arc(x, y, r, 0, Math.PI * 2);
      }
      ctx.fillStyle = p.kind === 'safe' ? '#2B4A3C' : (joined ? '#1A6E80' : '#16202B');
      ctx.fill();
      ctx.strokeStyle = p.kind === 'safe' ? '#5B9C80' : (joined ? '#35C2DE' : '#33434F');
      ctx.lineWidth = 1.6;
      ctx.stroke();

      ctx.font = '600 11.5px "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif';
      ctx.fillStyle = joined || p.kind === 'safe' ? '#E3EAF0' : '#C2CED8';
      ctx.textAlign = 'center';
      const dy = p.y > 0.5 ? r + 16 : -r - 8;
      ctx.fillText(name, x, y + dy);
    });

    ctx.textAlign = 'left';
    ctx.font = '10.5px "Cascadia Mono",ui-monospace,Consolas,monospace';
    ctx.fillStyle = '#8496A6';
    ctx.fillText(stepIdx === 0
      ? 'no edges added yet — every ward is its own component'
      : `${appliedEdges.size} of ${EDGES.length} edges added, latest-failing first`, 10, H - 8);
  }

  function renderAlgo() {
    const { tti, steps } = solve(EDGES);

    const tb = document.querySelector('#a-result tbody');
    tb.innerHTML = WARDS.map(w => {
      const best = widestPath(EDGES, w);
      const path = best.path ? best.path.join(' → ') : 'no route to safe ground';
      const v = tti[w];
      return `<tr>
        <td>${w}</td>
        <td class="num">${v === NEVER ? 'never' : v}</td>
        <td class="faint" style="font-size:11px">${esc(path)}</td>
      </tr>`;
    }).join('');

    const ol = document.getElementById('a-steps');
    ol.innerHTML = steps.map((s, i) => {
      const cls = i < stepIdx ? 'is-done' : (i === stepIdx ? 'is-now' : '');
      const added = s.added.map(e => `${e.u}–${e.v}`).join(', ');
      const got = s.newly.length
        ? ` → <i>${s.newly.join(', ')} reach safe ground, TTI ${s.t === NEVER ? 'never' : s.t}</i>`
        : '';
      return `<li class="${cls}"><b>τ ${s.t === NEVER ? '∞' : s.t}</b><span>add ${esc(added)}${got}</span></li>`;
    }).join('');

    document.getElementById('a-prev').disabled = stepIdx === 0;
    document.getElementById('a-next').disabled = stepIdx >= steps.length;
    drawGraph();
  }

  function buildSliders() {
    const host = document.getElementById('a-sliders');
    if (!host) return;
    host.innerHTML = EDGES.map((e, i) => {
      const val = e.t === NEVER ? SLIDER_MAX : e.t;
      return `<div class="sl">
        <span class="sl__n">${e.u}–${e.v}</span>
        <input type="range" min="0" max="${SLIDER_MAX}" step="1" value="${val}"
               data-e="${i}" aria-label="Failure time for the ${e.u} to ${e.v} road">
        <span class="sl__v" data-ev="${i}">${e.t === NEVER ? 'never' : e.t}</span>
      </div>`;
    }).join('');

    host.addEventListener('input', ev => {
      const idx = Number(ev.target.dataset.e);
      const raw = Number(ev.target.value);
      EDGES[idx].t = raw >= SLIDER_MAX ? NEVER : raw;
      host.querySelector(`[data-ev="${idx}"]`).textContent = raw >= SLIDER_MAX ? 'never' : raw;
      stepIdx = 0;
      renderAlgo();
    });
  }

  /* ================================================================
     3. VALIDATION
     ================================================================ */

  function fillValidation() {
    const s = A.sensitivity;
    const cc = ISO.crosscheck;
    const cfg = ISO.context.config;
    const ov = ISO.context.observed_variant;

    ISO.bind('v_cross', ISO.fmtInt(cc.agree));
    ISO.bind('v_crosstot', ISO.fmtInt(cc.total));
    ISO.bind('v_edges', ISO.fmtInt(cfg.n_edges));
    ISO.bind('v_mc', ISO.fmtInt(s.mc));

    const counts = s.safe_elev_sweep.map(r => r.n_isolated_within_48h);
    ISO.bind('v_isolo', ISO.fmtInt(Math.min(...counts)));
    ISO.bind('v_isohi', ISO.fmtInt(Math.max(...counts)));

    // State what the stand-in raster actually does, rather than asserting it.
    ISO.bind('v_wet', ISO.fmtInt(ov.nodes_wet));
    const same = ov.wards_go === cfg.wards_go && ov.wards_verify === cfg.wards_verify;
    ISO.bind('v_standin_effect', same
      ? `leaves the Go / Verify split unchanged at ${cfg.wards_go} / ${cfg.wards_verify}.`
      : `moves the Go / Verify split from ${cfg.wards_go} / ${cfg.wards_verify} to ${ov.wards_go} / ${ov.wards_verify}.`);

    document.querySelector('#v-safe tbody').innerHTML = s.safe_elev_sweep.map(r => `<tr>
      <td>${r.safe_elev.toFixed(1)} m${r.safe_elev === cfg.safe_elev_m ? ' <span class="faint">(base)</span>' : ''}</td>
      <td class="num">${r.spearman_vs_base.toFixed(3)}</td>
      <td class="num">${r.topk_jaccard_vs_base.toFixed(3)}</td>
      <td class="num">${r.n_isolated_within_48h}</td>
    </tr>`).join('');

    const ens = s.dem_error_ensemble;
    ISO.bind('v_always', ISO.fmtInt(ens.places_always_topk));
    ISO.bind('v_some', ISO.fmtInt(ens.places_sometimes_topk));
    ISO.bind('v_never', ISO.fmtInt(ens.places_never_topk));

    document.getElementById('v-ens').innerHTML = ens.unstable_top_places
      .slice()
      .sort((a, b) => b.incl_freq - a.incl_freq)
      .map(p => `<div class="bar">
        <span class="bar__n" title="${esc(p.name)}">${esc(p.name)}</span>
        <span class="bar__t"><span class="bar__f" style="width:${(p.incl_freq * 100).toFixed(0)}%"></span></span>
        <span class="bar__v">${ISO.fmtPct(p.incl_freq)}</span>
      </div>`).join('');
  }

  /* ================================================================
     4. METHOD + topbar
     ================================================================ */

  function fillStatic() {
    const c = ISO.context.config;
    ISO.bind('n_nodes', ISO.fmtInt(c.n_nodes));
    ISO.bind('n_edges', ISO.fmtInt(c.n_edges));
    ISO.bind('n_places', ISO.fmtInt(c.wards_total));

    ISO.bind('p_rate', c.rate_m_per_h);
    ISO.bind('p_safe', c.safe_elev_m);
    ISO.bind('p_hor', c.horizon_h);
    ISO.bind('p_mc', c.mc_samples);
    ISO.bind('p_sigma', c.dem_sigma_m);
    ISO.bind('p_range', c.rate_range.join('–'));
    ISO.bind('p_src', ISO.fmtInt(c.n_flood_sources));

    ISO.bind('m_nodes', ISO.fmtInt(c.n_nodes));
    ISO.bind('m_edges', ISO.fmtInt(c.n_edges));
    ISO.bind('m_src', ISO.fmtInt(c.n_flood_sources));
    ISO.bind('m_safe', c.safe_elev_m);
    ISO.bind('m_mc', c.mc_samples);
    ISO.bind('m_sigma', c.dem_sigma_m);
    ISO.bind('m_range', c.rate_range.join('–'));
  }

  /* ---------- wiring ------------------------------------------------- */

  fillStatic();
  fillBaseline();
  fillValidation();
  buildSliders();
  renderAlgo();

  document.getElementById('a-next').onclick = () => {
    stepIdx = Math.min(stepIdx + 1, solve(EDGES).steps.length);
    renderAlgo();
  };
  document.getElementById('a-prev').onclick = () => {
    stepIdx = Math.max(stepIdx - 1, 0);
    renderAlgo();
  };
  document.getElementById('a-reset').onclick = () => { stepIdx = 0; renderAlgo(); };

  ISO.on('shown', v => {
    /* draw at once, then again next frame in case layout is still settling */
    if (v === 'baseline') { drawScatter(); requestAnimationFrame(drawScatter); }
    if (v === 'algorithm') { drawGraph(); requestAnimationFrame(drawGraph); }
  });
  window.addEventListener('resize', () => {
    if (ISO.state.view === 'baseline') drawScatter();
    if (ISO.state.view === 'algorithm') drawGraph();
  });
})();
