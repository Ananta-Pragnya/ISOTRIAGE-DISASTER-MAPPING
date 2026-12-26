/* Isochrone workstation — settlement table and detail card.
   The table is the accessible equivalent of the map: same data, as text. */

(() => {
  'use strict';

  const st = ISO.state;
  const tbody = document.getElementById('tbody');
  const detail = document.getElementById('detail');
  const q = document.getElementById('q');

  const esc = s => String(s).replace(/[&<>"]/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  /* ---------- table -------------------------------------------------- */

  function visible() {
    const needle = st.query.trim().toLowerCase();
    let list = ISO.places.filter(p => {
      if (needle && !p.name.toLowerCase().includes(needle)) return false;
      if (st.filter === 'go') return p.action === 'go';
      if (st.filter === 'verify') return p.action === 'verify';
      if (st.filter === 'cut') return ISO.isCut(p, st.t);
      return true;
    });

    const key = st.sort, dir = st.sortDir;
    list.sort((a, b) => {
      if (key === 'name') return a.name.localeCompare(b.name) * (dir === -1 ? 1 : -1);
      const av = a[key], bv = b[key];
      // nulls last whichever way we are sorting
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return (av - bv) * dir;
    });
    return list;
  }

  function renderTable() {
    const list = visible();
    tbody.innerHTML = list.map(p => {
      const cut = ISO.isCut(p, st.t);
      return `<tr data-i="${p.i}" class="${p.i === st.selected ? 'is-sel' : ''}">
        <td><span class="nm"><i class="dot dot--${p.action === 'go' ? 'go' : p.action === 'verify' ? 'verify' : 'na'}"></i>${esc(p.name)}</span></td>
        <td class="num ${cut ? '' : 'faint'}">${p.tti == null ? '—' : p.tti.toFixed(1)}</td>
        <td class="num ${(p.conf ?? 0) < 0.5 ? 'faint' : ''}">${p.conf == null ? '—' : p.conf.toFixed(2)}</td>
        <td class="num faint">${p.score ? ISO.fmtInt(p.score) : '—'}</td>
      </tr>`;
    }).join('');

    ISO.bind('c_cut', ISO.fmtInt(ISO.places.filter(p => ISO.isCut(p, st.t)).length));
  }

  tbody.addEventListener('click', ev => {
    const tr = ev.target.closest('tr[data-i]');
    if (!tr) return;
    const i = Number(tr.dataset.i);
    ISO.emit('select', i);
    ISO.emit('locate', i);
  });

  document.querySelectorAll('.sortbtn').forEach(btn => {
    btn.addEventListener('click', () => {
      const key = btn.dataset.sort;
      if (st.sort === key) st.sortDir *= -1;
      else { st.sort = key; st.sortDir = key === 'name' ? -1 : (key === 'tti' ? 1 : -1); }
      document.querySelectorAll('.sortbtn').forEach(b => b.classList.toggle('is-on', b === btn));
      renderTable();
    });
  });

  document.querySelectorAll('.seg[data-filter]').forEach(b => {
    b.addEventListener('click', () => {
      st.filter = b.dataset.filter;
      document.querySelectorAll('.seg[data-filter]').forEach(x => x.classList.toggle('is-on', x === b));
      renderTable();
    });
  });

  q.addEventListener('input', () => { st.query = q.value; renderTable(); });

  /* ---------- detail card --------------------------------------------- */

  function renderDetail(i) {
    if (i == null) return;
    const p = ISO.places[i];
    const cut = ISO.isCut(p, st.t);
    const act = p.action === 'go' ? 'go' : p.action === 'verify' ? 'verify' : 'na';
    const actLabel = p.action === 'go' ? 'Go' : p.action === 'verify' ? 'Verify' : 'No call';

    // uncertainty interval, drawn across the 48-hour horizon
    const HOR = ISO.context.timeline.length;
    let iv = '';
    if (p.p10 != null && p.p90 != null) {
      const l = Math.max(0, Math.min(100, p.p10 / HOR * 100));
      const r = Math.max(0, Math.min(100, p.p90 / HOR * 100));
      const m = Math.max(0, Math.min(100, (p.tti ?? p.p10) / HOR * 100));
      iv = `<div class="iv">
        <div class="iv__track">
          <span class="iv__band" style="left:${l}%;width:${Math.max(r - l, 1)}%"></span>
          <span class="iv__med" style="left:calc(${m}% - 1px)"></span>
        </div>
        <div class="iv__lab"><span>t+0</span><span>p10 ${p.p10.toFixed(1)} h · p90 ${p.p90.toFixed(1)} h</span><span>t+${HOR}</span></div>
      </div>`;
    }

    let bneck = '';
    if (p.bneck) {
      bneck = `<div class="dt__bneck">
        Last route out fails on a <b>${esc(p.bneck.cls.replace('_', ' '))}</b> link at
        <b>t+${p.bneck.tau.toFixed(1)} h</b>. That one segment is the bottleneck: every other
        route is already gone by then.</div>`;
    } else if (p.status === 'no_road_to_safe') {
      bneck = `<div class="dt__bneck">No route to ground above ${ISO.net.safeElev} m exists
        in this graph even with every road open, so no isolation time is defined.</div>`;
    } else if (p.route < 0) {
      bneck = `<div class="dt__bneck">Every route out crosses a road the model has under
        water at t+0, so this settlement begins the scenario cut off. There is no last
        route to draw.</div>`;
    }

    const headline = p.tti == null
      ? `<span class="dt__tti">—</span><span class="dt__u">not isolated within ${HOR} h in most draws</span>`
      : `<span class="dt__tti">${p.tti.toFixed(1)}</span><span class="dt__u">hours to isolation (median of ${ISO.context.config.mc_samples} draws)</span>`;

    detail.innerHTML = `
      <div class="dt__top">
        <div>
          <h3 class="dt__name">${esc(p.name)}</h3>
          <span class="dt__kind">${esc(p.kind)} · ${ISO.fmtInt(p.pop)} people (assumed band) · ${p.elev == null ? '—' : p.elev.toFixed(1)} m</span>
        </div>
        <span class="dt__act dt__act--${act}">${actLabel}</span>
      </div>
      <div class="dt__hero">${headline}</div>
      <span class="dt__cap">${cut ? 'Cut off at the current hour' : 'Still connected at the current hour'}</span>
      ${iv}
      <div class="dt__grid">
        <div class="dt__f"><span>P(isolated ≤ ${HOR} h)</span><b>${p.p_iso == null ? '—' : p.p_iso.toFixed(2)}</b></div>
        <div class="dt__f"><span>MC agreement</span><b>${p.conf == null ? '—' : p.conf.toFixed(2)}</b></div>
        <div class="dt__f"><span>Deterministic TTI</span><b>${p.base == null ? 'never' : p.base.toFixed(1) + ' h'}</b></div>
        <div class="dt__f"><span>Widest-path check</span><b>${p.widest == null ? 'never' : p.widest.toFixed(1) + ' h'}</b></div>
        <div class="dt__f"><span>Triage score</span><b>${p.score ? ISO.fmtInt(p.score) : '—'}</b></div>
        <div class="dt__f"><span>Last route out</span><b>${p.route_m == null ? 'none' :
          (p.route_m >= 1000 ? (p.route_m / 1000).toFixed(1) + ' km' : p.route_m + ' m')}</b></div>
      </div>
      ${bneck}`;
  }

  /* ---------- wiring ---------------------------------------------------- */

  ISO.on('select', i => { renderDetail(i); renderTable(); });
  ISO.on('time', () => { renderTable(); if (st.selected != null) renderDetail(st.selected); });

  const cfg = ISO.context.config;
  ISO.bind('c_all', ISO.fmtInt(ISO.places.length));
  ISO.bind('c_go', ISO.fmtInt(cfg.wards_go));
  ISO.bind('c_verify', ISO.fmtInt(cfg.wards_verify));

  renderTable();
  ISO.panels = { renderTable, renderDetail };
})();
