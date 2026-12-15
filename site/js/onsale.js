// "On sale" tab: tickets whose general sale or presale opens soon, followed artists and venues first.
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

export function onSaleCount() {
  if (!state.data) return 0;
  const now = Date.now();
  return upcomingSales().filter((r) => isFollowed(r.ev) && r.t - now < 3 * 86400000).length;
}

export function renderOnSale(root) {
  const rows = upcomingSales();
  const followed = rows.filter((r) => isFollowed(r.ev));
  const rest = rows.filter((r) => !isFollowed(r.ev));
  mount(root,
    h('header', { class: 'top' }, h('div', {}, h('div', { class: 'eyebrow' }, 'Tickets for any date'), h('h1', {}, 'On sale soon'))),
    h('div', { class: 'dates' },
      h('button', { class: days === 7 ? 'on' : '', onclick: () => { days = 7; renderOnSale(root); } }, 'Next 7 days'),
      h('button', { class: days === 14 ? 'on' : '', onclick: () => { days = 14; renderOnSale(root); } }, 'Next 14 days')),
    rows.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'Nothing going on sale yet'), h('p', {}, 'On-sale dates come from Ticketmaster.')),
    followed.length > 0 && h('div', { class: 'group-label' }, h('span', {}, 'Following'), h('span', {}, String(followed.length))),
    followed.map(saleRow),
    rest.length > 0 && h('div', { class: 'group-label' }, h('span', {}, followed.length ? 'Everything else' : 'Opening soon'), h('span', {}, String(rest.length))),
    rest.map(saleRow),
    h('p', { class: 'note', style: 'padding-bottom:20px' }, 'Follow an artist or venue from any event to pin it to the top.'),
  );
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
