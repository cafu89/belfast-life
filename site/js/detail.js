// Event detail sheet: the facts, then the actions.
import { durationHours } from './fit.js';
import { icon } from './icons.js';
import { backend, emit, inMaybe, myVote, state, toggleList } from './store.js';
import { $, h, downloadIcs, driveText, eventStart, parseYmd, shareWhatsApp, toast, whenText } from './util.js';

let afterClose = null;
export function onSheetClosed(fn) { afterClose = fn; }
export function closeDetail() {
  $('#sheet')?.remove();
  document.body.classList.remove('noscroll');
  // Sheets redraw by closing and reopening, so wait to see whether this one really went.
  requestAnimationFrame(() => { if (!$('#sheet')) afterClose?.(); });
}

function fmtH(x) {
  return x % 1 ? `${x} hours` : `${x} hour${x === 1 ? '' : 's'}`;
}

export function openDetail(ev) {
  const scroll = $('#sheet .sheet')?.scrollTop || 0;
  closeDetail();
  const v = ev.venue || {};
  const where = [v.name, v.address, v.town].filter(Boolean).join(', ');
  const mapsUrl = v.lat ? `https://www.google.com/maps/search/?api=1&query=${v.lat},${v.lon}` : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where)}`;
  const vote = myVote(ev.id);
  const others = state.votes.filter((x) => x.eventId === ev.id && x.uid !== state.user?.uid);
  const rerender = () => openDetail(state.byId?.get(ev.id) || ev);
  const catLabel = (state.data.meta.categories?.[ev.category] || ev.category || '').split(' / ')[0];

  const sheet = h('div', { id: 'sheet', class: 'sheet-wrap', onclick: (e) => { if (e.target.id === 'sheet') closeDetail(); } },
    h('div', { class: 'sheet' },
      h('button', { class: 'close', onclick: closeDetail, 'aria-label': 'Close' }, icon('close', 18)),
      ev.image ? h('img', { class: 'hero', src: ev.image, alt: '', loading: 'lazy', onerror: (e) => e.target.remove() }) : h('div', { class: 'grab' }),
      h('div', { class: 'pad' },
        ev.status && ev.status !== 'scheduled' && h('p', { class: 'alert' }, `Marked ${ev.status}. Check the listing before you go.`),
        h('div', { class: 'eyebrow' }, catLabel),
        h('h2', {}, ev.title),
        h('div', { class: 'facts' },
          h('div', { class: 'fact' }, icon('calendar', 18), h('span', {}, whenText(ev),
            ev.time_known && ev.kind !== 'open' ? h('span', { class: 'muted' }, ` · about ${fmtH(durationHours(ev))}`) : null)),
          h('div', { class: 'fact' }, icon('pin', 18), h('a', { href: mapsUrl, target: '_blank', rel: 'noopener' }, where || 'Location not listed')),
          h('div', { class: 'fact' }, icon('car', 18), h('span', {}, driveText(ev), v.drive_estimated ? h('span', { class: 'muted' }, ' (estimate)') : null)),
          (ev.price_text || ev.free) && h('div', { class: 'fact' }, icon('ticket', 18), h('span', {}, ev.free ? 'Free' : ev.price_text))),
        ev.description && h('p', { class: 'desc' }, ev.description),

        h('div', { class: 'vote' },
          h('button', { class: `btn${vote === 'yes' ? ' on' : ''}`, onclick: async () => { await backend.vote(ev, vote === 'yes' ? null : 'yes'); rerender(); } }, icon('thumbUp', 18), 'Yes'),
          h('button', { class: `btn${vote === 'no' ? ' on' : ''}`, onclick: async () => { await backend.vote(ev, vote === 'no' ? null : 'no'); rerender(); } }, icon('thumbDown', 18), 'No'),
          h('button', { class: `btn${inMaybe(ev.id) ? ' on' : ''}`, onclick: async () => { const added = await backend.toggleMaybe(ev); toast(added ? 'Added to Maybe' : 'Removed from Maybe'); rerender(); } }, icon('star', 18), 'Maybe')),
        others.length > 0 && h('p', { class: 'note', style: 'margin-top:8px' }, others.map((p) => `${p.name} said ${p.vote}`).join(' · ')),
        h('div', { class: 'btnrow' },
          h('button', { class: 'btn', onclick: () => addToCalendar(ev) }, icon('calendar', 18), 'Calendar'),
          h('button', { class: 'btn', onclick: () => shareWhatsApp(ev) }, icon('share', 18), 'WhatsApp')),

        h('div', { class: 'section-title' }, 'Book or read more'),
        h('div', { class: 'links' }, (ev.sources?.length ? ev.sources : [{ name: 'Listing', url: ev.url }]).map((s) =>
          h('a', { href: s.url, target: '_blank', rel: 'noopener' }, s.name, icon('arrow', 18)))),

        h('div', { class: 'section-title' }, 'Follow or hide'),
        h('div', { class: 'textbtns' },
          v.name && followPill('venues', v.name, rerender),
          (ev.artists || []).slice(0, 4).map((a) => followPill('artists', a, rerender)),
          v.name && h('button', { class: 'pill', onclick: () => { toggleList(state.settings.hidden.venues, v.name); toast(`Hiding ${v.name}`); closeDetail(); emit(); } }, `Hide ${v.name}`),
          ev.category && h('button', { class: 'pill', onclick: () => { toggleList(state.settings.hidden.categories, ev.category); toast('Hidden'); closeDetail(); emit(); } }, `Hide all ${catLabel.toLowerCase()}`)),
        h('p', { class: 'note' }, `Listed by ${(ev.sources || []).map((s) => s.name).join(', ') || 'the source site'}. Details can change, so check before you go.`),
      )));
  document.body.append(sheet);
  document.body.classList.add('noscroll');
  if (scroll) $('#sheet .sheet').scrollTop = scroll;
}

function followPill(kind, name, rerender) {
  const on = state.settings.follows[kind].some((x) => x.toLowerCase() === name.toLowerCase());
  return h('button', { class: `pill${on ? ' on' : ''}`, onclick: () => { const added = toggleList(state.settings.follows[kind], name); toast(added ? `Following ${name}` : `Unfollowed ${name}`); rerender(); } },
    on ? icon('check', 14) : icon('plus', 14), name);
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
