/* Isochrone workstation — view switching, layer toggles, first selection. */

(() => {
  'use strict';

  const tabs = [...document.querySelectorAll('.tab')];
  const views = Object.fromEntries(
    tabs.map(t => [t.dataset.go, document.getElementById('view-' + t.dataset.go)]));

  function show(name) {
    if (!views[name]) return;
    ISO.state.view = name;
    document.documentElement.dataset.view = name;
    tabs.forEach(t => {
      const on = t.dataset.go === name;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      views[t.dataset.go].hidden = !on;
    });
    ISO.emit('shown', name);
  }

  tabs.forEach(t => t.addEventListener('click', () => show(t.dataset.go)));

  // left/right move between tabs, as a tablist should
  document.querySelector('.tabs').addEventListener('keydown', ev => {
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    let j = null;
    if (ev.key === 'ArrowRight') j = (i + 1) % tabs.length;
    if (ev.key === 'ArrowLeft') j = (i - 1 + tabs.length) % tabs.length;
    if (ev.key === 'Home') j = 0;
    if (ev.key === 'End') j = tabs.length - 1;
    if (j === null) return;
    ev.preventDefault();
    tabs[j].focus();
    show(tabs[j].dataset.go);
  });

  /* ---------- layers ------------------------------------------------- */

  const LAYER_IDS = {
    'lay-terrain': 'terrain', 'lay-safe': 'safe', 'lay-roads': 'roads',
    'lay-rivers': 'rivers', 'lay-places': 'places', 'lay-route': 'route',
    'lay-care': 'care', 'lay-standin': 'standin',
  };
  Object.entries(LAYER_IDS).forEach(([id, key]) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.checked = ISO.state.layers[key];
    el.addEventListener('change', () => {
      ISO.state.layers[key] = el.checked;
      ISO.emit('layers', key);
    });
  });

  /* ---------- open on the highest-ranked settlement ------------------ */

  // Open on the highest-ranked settlement that actually has a route to draw,
  // so the last-accessible-route layer is visible on arrival.
  const ranked = ISO.places.filter(p => p.action === 'go' && p.score)
    .sort((a, b) => b.score - a.score);
  const first = ranked.find(p => p.route >= 0 && p.bneck) || ranked[0];
  if (first) ISO.emit('select', first.i);

  show('map');
})();
