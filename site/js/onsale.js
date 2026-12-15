// "On sale" tab: tickets whose general sale or presale opens soon, followed artists and venues first.
import { openDetail } from './detail.js';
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
    h('header', { class: 'top' }, h('div', {}, h('h1', {}, 'Going on sale'), h('div', { class: 'sub' }, 'Tickets for any future date, opening soon'))),
    h('div', { class: 'chips' },
      h('button', { class: `chip${days === 7 ? ' on' : ''}`, onclick: () => { days = 7; renderOnSale(root); } }, 'Next 7 days'),
      h('button', { class: `chip${days === 14 ? ' on' : ''}`, onclick: () => { days = 14; renderOnSale(root); } }, 'Next 14 days')),
    rows.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'Nothing going on sale in this period.'), h('p', { class: 'sub' }, 'On-sale dates come from Ticketmaster and venue booking sites.')),
    followed.length > 0 && h('h4', { class: 'section' }, '★ Artists and venues you follow'),
    followed.map(row),
    rest.length > 0 && followed.length > 0 && h('h4', { class: 'section' }, 'Everything else'),
    rest.map(row),
    h('p', { class: 'sub small', style: 'padding:14px 2px' }, 'Follow an artist or venue from any event to pin them to the top here.'),
  );
}

function row({ ev, sale, t }) {
  const when = new Date(t);
  const live = t <= Date.now();
  const evStart = eventStart(ev);
  return h('article', { class: `card${isFollowed(ev) ? ' followed' : ''}` },
    h('div', { class: 'body' },
      h('div', { class: 'badges' }, h('span', { class: `badge${sale.kind === 'presale' ? ' maybe' : ''}` }, sale.kind === 'presale' ? 'Presale' : 'General sale'),
        live && h('span', { class: 'badge new' }, 'On sale now')),
      h('h3', { onclick: () => openDetail(ev), style: 'cursor:pointer' }, ev.title),
      h('div', { class: 'when' }, `${sale.name}: ${fmtDay(when)} at ${fmtTime(when)}`),
      h('div', { class: 'where' }, `Event: ${evStart ? fmtDay(evStart, { long: true }) : ''} · ${ev.venue?.name || ''}`),
      h('div', { class: 'actions' },
        !live && h('button', { class: 'btn', onclick: () => downloadIcs({ uid: `${ev.id}-sale-${t}`, title: `Tickets: ${ev.title} (${sale.name})`, start: when, end: new Date(t + 30 * 60000), url: ev.url, description: `${sale.name} opens for ${ev.title}`, alarmMinutes: 15 }) }, '⏰ Remind me'),
        h('a', { class: 'btn primary', href: ev.url, target: '_blank', rel: 'noopener', style: 'text-align:center;text-decoration:none' }, 'Tickets ↗'))));
}

