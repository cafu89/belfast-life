// App shell: loads data, draws the bottom tabs and the active tab.
import { backend, loadData, onChange, state } from './store.js';
import { $, h } from './util.js';
import { icon } from './icons.js';
import { onSheetClosed } from './detail.js';
import { renderWeekend } from './weekend.js';
import { renderOnSale, onSaleCount } from './onsale.js';
import { renderTogether, togetherBadge } from './together.js';
import { renderNews } from './news.js';
import { renderSettings } from './settings.js';

const TABS = [
  { id: 'weekend', label: 'What’s on', ic: 'calendar', render: renderWeekend },
  { id: 'onsale', label: 'On sale', ic: 'ticket', render: renderOnSale, badge: onSaleCount },
  { id: 'together', label: 'Together', ic: 'heart', render: renderTogether, badge: togetherBadge },
  { id: 'news', label: 'News', ic: 'news', render: renderNews },
  { id: 'settings', label: 'Settings', ic: 'settings', render: renderSettings },
];

let current = (location.hash.slice(1) || 'weekend');
if (!TABS.some((t) => t.id === current)) current = 'weekend';

function drawTabs() {
  $('#tabs').replaceChildren(h('div', { class: 'inner' }, TABS.map((t) => {
    const n = t.badge ? t.badge() : 0;
    return h('button', { class: current === t.id ? 'on' : '', onclick: () => go(t.id) },
      icon(t.ic, 22), t.label, n ? h('span', { class: 'badge' }, String(n)) : null);
  })));
}

function draw() {
  const tab = TABS.find((t) => t.id === current);
  const view = $('#view');
  view.className = `view v-${tab.id}`;
  tab.render(view);
  drawTabs();
}

function go(id) {
  if (id === current) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
  current = id;
  history.replaceState(null, '', `#${id}`);
  window.scrollTo(0, 0);
  draw();
}

let pending = false;
let stale = false; // something changed while a sheet was open
onChange(() => {
  // Batch redraws from settings and live Firebase updates; don't redraw under an open sheet.
  if (pending) return;
  pending = true;
  requestAnimationFrame(() => { pending = false; if (!$('#sheet')) draw(); else { stale = true; drawTabs(); } });
});
onSheetClosed(() => { if (stale) { stale = false; draw(); } });

(async function start() {
  await Promise.all([loadData(), backend.init().catch((e) => console.warn('Together backend failed', e))]);
  draw();
  if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});
})();

export { state };
