/* Isochrone workstation — shared state, decoding, projection, formatting.
   No build step, no dependencies. Loaded before every other module. */

const ISO = (() => {
  'use strict';

  /* ---------- typed-array decoding -------------------------------- */

  function decode(b64, Type) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Type(bytes.buffer);
  }

  /* ---------- network ---------------------------------------------- */

  const N = window.ISO_NETWORK;
  const S = window.ISO_SETTLEMENTS;
  const C = window.ISO_CONTEXT;
  const A = window.ISO_ANALYSIS;

  const Q = 65535;
  const [LAT0, LON0, LAT1, LON1] = N.bbox;

  const net = {
    n: N.n,
    m: N.m,
    xy: decode(N.xy, Uint16Array),
    elev: decode(N.elev, Uint8Array),
    e: decode(N.e, Uint32Array),
    tau: decode(N.tau, Uint16Array),       // centi-hours; 65535 = never
    cls: decode(N.cls, Uint8Array),
    classes: N.classes,
    safeElev: N.safe_elev,
    rate: N.rate,
    elevLo: N.elev_lo,
    elevHi: N.elev_hi,
  };

  const NEVER = 65535;

  /* Decode a quantised node index back to geographic degrees. */
  const lat = i => LAT0 + (net.xy[i * 2] / Q) * (LAT1 - LAT0);
  const lon = i => LON0 + (net.xy[i * 2 + 1] / Q) * (LON1 - LON0);
  const elevM = i => net.elevLo + (net.elev[i] / 255) * (net.elevHi - net.elevLo);

  /* ---------- Web Mercator ----------------------------------------- */

  const D2R = Math.PI / 180;
  const mercY = latDeg => Math.log(Math.tan(Math.PI / 4 + (latDeg * D2R) / 2));

  /* Project every node once into a normalised world box where the data
     fills [0,1] on its longer axis, y growing downward (screen sense). */
  const wx = new Float32Array(net.n);
  const wy = new Float32Array(net.n);
  const WORLD = (() => {
    // Both axes must be in the SAME unit. Web Mercator puts x in radians of
    // longitude and y in ln(tan(pi/4 + phi/2)); mixing degrees into x would
    // stretch the map by 180/pi. y is also flipped here, once, because
    // Mercator grows northward while screen coordinates grow downward.
    const x0 = LON0 * D2R;
    const yN = mercY(LAT1);
    const spanX = (LON1 - LON0) * D2R;
    const spanY = yN - mercY(LAT0);
    const s = 1 / Math.max(spanX, spanY);
    for (let i = 0; i < net.n; i++) {
      wx[i] = ((LON0 + (net.xy[i * 2 + 1] / Q) * (LON1 - LON0)) * D2R - x0) * s;
      wy[i] = (yN - mercY(LAT0 + (net.xy[i * 2] / Q) * (LAT1 - LAT0))) * s;
    }
    return { x0, yN, s, w: spanX * s, h: spanY * s };
  })();

  /* Project arbitrary degrees into the same world box. */
  const projX = lonDeg => (lonDeg * D2R - WORLD.x0) * WORLD.s;
  const projY = latDeg => (WORLD.yN - mercY(latDeg)) * WORLD.s;
  const unprojLon = x => (x / WORLD.s + WORLD.x0) / D2R;
  const unprojLat = y =>
    (Math.atan(Math.exp(WORLD.yN - y / WORLD.s)) - Math.PI / 4) * 2 / D2R;

  /* Metres per world unit at Chennai's latitude. One world unit is 1/s radians
     of longitude, which on the ground is R * cos(phi) * that angle. */
  const MID_LAT = (LAT0 + LAT1) / 2;
  const metresPerWorld = (6378137 * Math.cos(MID_LAT * D2R)) / WORLD.s;

  /* ---------- settlements ------------------------------------------ */

  const places = S.places.map((p, i) => Object.assign({ i }, p));
  const routes = S.routes.map(r => decode(r, Uint16Array));

  function routePoints(idx) {
    const a = routes[idx];
    const out = new Float32Array(a.length);
    for (let k = 0; k < a.length; k += 2) {
      const la = LAT0 + (a[k] / Q) * (LAT1 - LAT0);
      const lo = LON0 + (a[k + 1] / Q) * (LON1 - LON0);
      out[k] = projX(lo);
      out[k + 1] = projY(la);
    }
    return out;
  }

  /* ---------- state + tiny pub/sub --------------------------------- */

  const state = {
    view: 'map',
    t: 0,                      // scenario hour
    selected: null,            // place index
    filter: 'all',
    sort: 'score',
    sortDir: -1,
    query: '',
    layers: {
      terrain: false, safe: true, roads: true, rivers: true,
      places: true, route: true, care: false, standin: false,
    },
  };

  const subs = {};
  function on(evt, fn) { (subs[evt] || (subs[evt] = [])).push(fn); }
  function emit(evt, arg) { (subs[evt] || []).forEach(fn => fn(arg)); }

  /* ---------- formatting -------------------------------------------- */

  const nf = new Intl.NumberFormat('en-GB');
  const fmtInt = v => (v == null ? '—' : nf.format(Math.round(v)));
  const fmtH = v => (v == null ? 'never' : v.toFixed(1));
  const fmt2 = v => (v == null ? '—' : Number(v).toFixed(2));
  const fmt3 = v => (v == null ? '—' : Number(v).toFixed(3));
  const fmtPct = v => (v == null ? '—' : Math.round(v * 100) + '%');

  function fmtPeople(v) {
    if (v == null) return '—';
    if (v >= 1e6) return (v / 1e6).toFixed(2) + 'M';
    if (v >= 1e3) return Math.round(v / 1e3) + 'k';
    return String(v);
  }

  function bind(key, value) {
    document.querySelectorAll(`[data-bind="${key}"]`)
      .forEach(el => { el.textContent = value; });
  }

  /* ---------- derived helpers --------------------------------------- */

  /* Isolated by hour t. This must use the SAME quantity the pipeline's timeline
     counts -- the Monte-Carlo median TTI, for places with a defined route to
     safe ground -- or the map and the hour counter would disagree. The single
     deterministic solve is a different number and is shown separately. */
  function isCut(p, t) {
    return p.tti != null && p.tti <= t && p.status === 'ok';
  }

  function timelineAt(t) {
    if (t <= 0) return { h: 0, wards_isolated: 0, people: 0, flooded_node_frac: 0 };
    return C.timeline[Math.min(t, C.timeline.length) - 1];
  }

  /* Call fn whenever devicePixelRatio changes: moving the window to a monitor
     of a different density, or zooming the page. A ResizeObserver does not
     catch this, because the element's CSS box never changes size -- only the
     number of device pixels behind it does, so a canvas built for the old
     ratio goes soft until it is rebuilt. The media query matches only the
     current ratio, so it is re-armed after each change. */
  function onDprChange(fn) {
    matchMedia(`(resolution: ${devicePixelRatio}dppx)`)
      .addEventListener('change', () => { fn(); onDprChange(fn); }, { once: true });
  }

  return {
    net, places, routes, routePoints, NEVER,
    context: C, analysis: A, crosscheck: S.crosscheck,
    lat, lon, elevM, wx, wy, WORLD, projX, projY, unprojLat, unprojLon, metresPerWorld,
    state, on, emit,
    fmtInt, fmtH, fmt2, fmt3, fmtPct, fmtPeople, bind,
    isCut, timelineAt, decode, onDprChange,
  };
})();
