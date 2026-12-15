// Map view with Leaflet + OpenStreetMap tiles (no key needed). Leaflet loads only when first used.
import { openDetail } from './detail.js';
import { h, whenText } from './util.js';

let leafletReady = null;
function loadLeaflet() {
  if (window.L) return Promise.resolve();
  if (leafletReady) return leafletReady;
  leafletReady = new Promise((resolve, reject) => {
    document.head.append(h('link', { rel: 'stylesheet', href: 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css' }));
    const s = h('script', { src: 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js' });
    s.onload = resolve;
    s.onerror = reject;
    document.head.append(s);
  });
  return leafletReady;
}

export async function showMap(el, events, home) {
  await loadLeaflet();
  const L = window.L;
  const map = L.map(el, { zoomControl: false }).setView([home?.lat || 54.597, home?.lon || -5.93], 12);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(map);
  const pts = [];
  if (home) {
    L.marker([home.lat, home.lon], { icon: L.divIcon({ className: 'pin home', html: '🏠', iconSize: [28, 28] }) }).addTo(map).bindPopup('Home');
    pts.push([home.lat, home.lon]);
  }
  // Group events at the same venue into one pin.
  const groups = new Map();
  for (const ev of events) {
    if (ev.venue?.lat == null) continue;
    const k = `${ev.venue.lat.toFixed(4)},${ev.venue.lon.toFixed(4)}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(ev);
  }
  for (const evs of groups.values()) {
    const { lat, lon } = evs[0].venue;
    pts.push([lat, lon]);
    const popup = h('div', { class: 'popup' }, h('b', {}, evs[0].venue.name || ''),
      evs.slice(0, 6).map((ev) => h('a', { href: '#', onclick: (e) => { e.preventDefault(); openDetail(ev); } }, h('div', {}, ev.title), h('small', {}, whenText(ev)))),
      evs.length > 6 ? h('small', {}, `+${evs.length - 6} more`) : null);
    L.marker([lat, lon], { icon: L.divIcon({ className: 'pin', html: `<span>${evs.length}</span>`, iconSize: [26, 26] }) }).addTo(map).bindPopup(popup);
  }
  if (pts.length > 1) map.fitBounds(pts, { padding: [30, 30], maxZoom: 14 });
}
