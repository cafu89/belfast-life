// "On sale" tab: tickets whose sale opens soon (when a source gives on-sale dates),
// plus "Just announced": events any date ahead that first appeared in the last N days.
import { openDetail } from './detail.js';
import { icon } from './icons.js';
import { state, isFollowed, isHidden } from './store.js';
import { h, downloadIcs, fmtDay, fmtTime, eventStart, mount } from './util.js';

let days = 7;

function upcomingSales() {
  const now = Date.now();
  const until = now + days * 86400000;
  const rows = [];
  for (const ev of state.data?.events || []) {
    if (isHidden(ev) || ev.status === 'cancelled') continue;
    for (const o of ev.on_sale || []) {
      const t = +new Date(o.start);
      if (t >= now - 3600000 && t <= until) rows.push({ ev, sale: o, t });
    }
  }
  rows.sort((a, b) => (isFollowed(b.ev) - isFollowed(a.ev)) || a.t - b.t);
  return rows;
}

function justAnnounced() {
  const evs = state.data?.events || [];
  if (!evs.length) return [];
  // The first import marks everything as new at once; ignore that batch.
  const firstImport = evs.reduce((m, e) => (e.first_seen && e.first_seen < m ? e.first_seen : m), '9999').slice(0, 10);
  const since = Date.now() - days * 86400000;
  const now = Date.now();
  return evs
    .filter((ev) => !isHidden(ev) && ev.status !== 'cancelled' && ev.first_seen
      && ev.first_seen.slice(0, 10) !== firstImport && +new Date(ev.first_seen) >= since
      && +(eventStart(ev) || 0) >= now)
    .sort((a, b) => (isFollowed(b) - isFollowed(a)) || (b.first_seen > a.first_seen ? 1 : -1));
}

export function onSaleCount() {
  if (!state.data) return 0;
  const now = Date.now();
  return upcomingSales().filter((r) => isFollowed(r.ev) && r.t - now < 3 * 86400000).length;
}

export function renderOnSale(root) {
  const rows = upcomingSales();
  const fresh = justAnnounced();
  mount(root,
    h('header', { class: 'top' }, h('div', {}, h('div', { class: 'eyebrow' }, 'Tickets for any date'), h('h1', {}, 'On sale & new'))),
    h('div', { class: 'dates' },
      h('button', { class: days === 7 ? 'on' : '', onclick: () => { days = 7; renderOnSale(root); } }, '7 days'),
      h('button', { class: days === 14 ? 'on' : '', onclick: () => { days = 14; renderOnSale(root); } }, '14 days')),
    rows.length > 0 && h('div', { class: 'group-label' }, h('span', {}, 'Tickets opening'), h('span', {}, String(rows.length))),
    rows.map(saleRow),
    fresh.length > 0 && h('div', { class: 'group-label' }, h('span', {}, 'Just announced'), h('span', {}, String(fresh.length))),
    fresh.map(newRow),
    rows.length === 0 && fresh.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'Nothing new yet'),
      h('p', {}, 'Events that newly appear on the listing sites show up here, whatever date they are on.')),
    h('p', { class: 'note', style: 'padding-bottom:20px' }, 'Follow an artist or venue from any event to pin it to the top.'),
  );
}

function newRow(ev) {
  const evStart = eventStart(ev);
  const added = new Date(ev.first_seen);
  return h('article', { class: 'sale' },
    h('div', { class: 'when' }, `${isFollowed(ev) ? 'Following · ' : ''}Added ${fmtDay(added)}`),
    h('h3', { onclick: () => openDetail(ev) }, ev.title),
    h('div', { class: 'sub' }, [evStart ? fmtDay(evStart, { long: true }) : '', ev.venue?.name].filter(Boolean).join(' · ')),
    h('div', { class: 'btnrow' },
      h('button', { class: 'btn', onclick: () => openDetail(ev) }, 'Details'),
      ev.url && h('a', { class: 'btn primary', href: ev.url, target: '_blank', rel: 'noopener' }, 'Tickets', icon('arrow', 18))));
}

function saleRow({ ev, sale, t }) {
  const when = new Date(t);
  const live = t <= Date.now();
  const evStart = eventStart(ev);
  return h('article', { class: 'sale' },
    h('div', { class: 'when' }, live ? `${sale.name} · on sale now` : `${sale.name} · ${fmtDay(when)}, ${fmtTime(when)}`),
    h('h3', { onclick: () => openDetail(ev) }, ev.title),
    h('div', { class: 'sub' }, [evStart ? fmtDay(evStart, { long: true }) : '', ev.venue?.name].filter(Boolean).join(' · ')),
    h('div', { class: 'btnrow' },
      live ? h('span') : h('button', { class: 'btn', onclick: () => downloadIcs({ uid: `${ev.id}-sale-${t}`, title: `Tickets: ${ev.title} (${sale.name})`, start: when, end: new Date(t + 30 * 60000), url: ev.url, description: `${sale.name} opens for ${ev.title}`, alarmMinutes: 15 }) }, icon('bell', 18), 'Remind me'),
      h('a', { class: 'btn primary', href: ev.url, target: '_blank', rel: 'noopener' }, 'Tickets', icon('arrow', 18))));
}
