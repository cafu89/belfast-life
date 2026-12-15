// Event detail sheet: everything about one event plus the actions.
import { durationHours } from './fit.js';
import { backend, emit, inMaybe, isFollowed, myVote, state, toggleList } from './store.js';
import { $, h, downloadIcs, driveText, eventStart, parseYmd, shareWhatsApp, toast, whenText } from './util.js';

export function closeDetail() {
  $('#sheet')?.remove();
  document.body.classList.remove('noscroll');
}

export function openDetail(ev) {
  closeDetail();
  const v = ev.venue || {};
  const where = [v.name, v.address, v.town].filter(Boolean).join(', ');
  const mapsUrl = v.lat ? `https://www.google.com/maps/search/?api=1&query=${v.lat},${v.lon}` : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where)}`;
  const vote = myVote(ev.id);
  const partnerVotes = state.votes.filter((x) => x.eventId === ev.id && x.uid !== state.user?.uid);

  const rerender = () => openDetail(state.byId?.get(ev.id) || ev);
  const sheet = h('div', { id: 'sheet', class: 'sheet-wrap', onclick: (e) => { if (e.target.id === 'sheet') closeDetail(); } },
    h('div', { class: 'sheet' },
      h('button', { class: 'close', onclick: closeDetail, 'aria-label': 'Close' }, '×'),
      ev.image && h('img', { class: 'hero', src: ev.image, alt: '', loading: 'lazy' }),
      h('div', { class: 'pad' },
        ev.status && ev.status !== 'scheduled' && h('div', { class: 'alert' }, `This event is marked ${ev.status}. Check the source link.`),
        h('h2', {}, ev.title),
        h('p', { class: 'when' }, '🗓️ ', whenText(ev), ev.time_known && ev.kind !== 'open' ? ` · allow about ${fmtH(durationHours(ev))}` : ''),
        h('p', {}, '📍 ', h('a', { href: mapsUrl, target: '_blank', rel: 'noopener' }, where || 'Location not listed')),
        h('p', {}, '🚗 ', driveText(ev), v.drive_estimated ? ' (estimate)' : ''),
        (ev.price_text || ev.free) && h('p', {}, '🎟️ ', ev.free ? 'Free' : ev.price_text),
        ev.description && h('p', { class: 'desc' }, ev.description),
        h('div', { class: 'actions' },
          h('button', { class: `btn ${vote === 'yes' ? 'on yes' : ''}`, onclick: async () => { await backend.vote(ev, vote === 'yes' ? null : 'yes'); rerender(); } }, '👍 Yes'),
          h('button', { class: `btn ${vote === 'no' ? 'on no' : ''}`, onclick: async () => { await backend.vote(ev, vote === 'no' ? null : 'no'); rerender(); } }, '👎 No'),
          h('button', { class: `btn ${inMaybe(ev.id) ? 'on' : ''}`, onclick: async () => { const added = await backend.toggleMaybe(ev); toast(added ? 'Added to Maybe list' : 'Removed from Maybe list'); rerender(); } }, inMaybe(ev.id) ? '★ On Maybe list' : '☆ Maybe'),
        ),
        partnerVotes.length > 0 && h('p', { class: 'sub' }, partnerVotes.map((p) => `${p.name} said ${p.vote}`).join(' · ')),
        h('div', { class: 'actions' },
          h('button', { class: 'btn', onclick: () => addToCalendar(ev) }, '📅 Add to calendar'),
          h('button', { class: 'btn', onclick: () => shareWhatsApp(ev) }, '💬 WhatsApp'),
        ),
        h('h4', {}, 'Book or read more'),
        h('ul', { class: 'sources' }, (ev.sources?.length ? ev.sources : [{ name: 'Source', url: ev.url }]).map((s) =>
          h('li', {}, h('a', { href: s.url, target: '_blank', rel: 'noopener' }, `${s.name} ↗`)))),
        h('h4', {}, 'Follow or hide'),
        h('div', { class: 'chips wrap' },
          v.name && followChip('venues', v.name, rerender),
          (ev.artists || []).slice(0, 4).map((a) => followChip('artists', a, rerender)),
          v.name && h('button', { class: 'chip', onclick: () => { toggleList(state.settings.hidden.venues, v.name); toast(`Hiding ${v.name}`); closeDetail(); emit(); } }, `🚫 Hide ${v.name}`),
          ev.category && h('button', { class: 'chip', onclick: () => { toggleList(state.settings.hidden.categories, ev.category); toast('Category hidden'); closeDetail(); emit(); } }, `🚫 Hide ${(state.data.meta.categories?.[ev.category] || ev.category).split(' / ')[0].toLowerCase()}`),
        ),
        h('p', { class: 'sub small' }, `Found on ${(ev.sources || []).map((s) => s.name).join(', ') || 'source site'}. Details can change, so check the source before you go.`),
      )));
  document.body.append(sheet);
  document.body.classList.add('noscroll');
}

function followChip(kind, name, rerender) {
  const on = state.settings.follows[kind].some((x) => x.toLowerCase() === name.toLowerCase());
  return h('button', { class: `chip${on ? ' on' : ''}`, onclick: () => { const added = toggleList(state.settings.follows[kind], name); toast(added ? `Following ${name}` : `Stopped following ${name}`); rerender(); } }, `${on ? '★' : '☆'} ${name}`);
}

function fmtH(x) {
  return x % 1 ? `${x} hours` : `${x} hour${x === 1 ? '' : 's'}`;
}

function addToCalendar(ev) {
  const s = eventStart(ev);
  const location = [ev.venue?.name, ev.venue?.address, ev.venue?.town].filter(Boolean).join(', ');
  if (!ev.time_known || ev.kind === 'open') {
    downloadIcs({ uid: ev.id, title: ev.title, start: s, end: ev.end_date ? parseYmd(ev.end_date) : s, allDay: true, location, url: ev.url, description: ev.time_known ? '' : 'Time not listed: check the link.' });
  } else {
    const end = ev.end ? new Date(ev.end) : new Date(+s + durationHours(ev) * 3600000);
    downloadIcs({ uid: ev.id, title: ev.title, start: s, end, location, url: ev.url, alarmMinutes: 120 });
  }
}

export { isFollowed };
