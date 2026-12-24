// "This weekend" tab: date tabs, the "free for N hours" control, filters, and a day-by-day list or map.
import { checkFit } from './fit.js';
import { openDetail, closeDetail } from './detail.js';
import { icon } from './icons.js';
import { showMap } from './map.js';
import { isOutdoors, pickShortlist } from './picks.js';
import { state, isFollowed, isHidden, saveSettings, inMaybe } from './store.js';
import { $, h, dateRange, ymd, addDays, fmtDay, fmtTime, driveText, parseYmd, timeAgo, mount } from './util.js';

const f = {
  range: 'weekend',
  picked: '',
  timeOn: false,
  timeDay: '',
  startHour: null,
  hours: 3,
  drive: null, // null = settings default
  cats: new Set(),
  freeOnly: false,
  indoorOnly: false,
  view: 'list',
};

const RANGE_TITLES = { today: 'Today', tomorrow: 'Tomorrow', weekend: 'This weekend', 'next-weekend': 'Next weekend' };
const DAYNAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// ---------- weather (Open-Meteo, free, no key) ----------
let weather = null;
async function loadWeather() {
  const home = state.data?.meta?.home;
  if (!home || weather) return;
  try {
    const u = `https://api.open-meteo.com/v1/forecast?latitude=${home.lat}&longitude=${home.lon}&daily=weather_code,temperature_2m_max,precipitation_probability_max&timezone=Europe%2FLondon&forecast_days=16`;
    const d = (await (await fetch(u)).json()).daily;
    weather = {};
    d.time.forEach((t, i) => { weather[t] = { code: d.weather_code[i], tmax: d.temperature_2m_max[i], rain: d.precipitation_probability_max[i] }; });
  } catch { weather = {}; }
}
function wxWord(code) {
  if (code === 0) return ['sun', 'Sunny'];
  if (code <= 2) return ['sun', 'Bright'];
  if (code === 3) return ['cloud', 'Cloudy'];
  if (code <= 48) return ['cloud', 'Fog'];
  if (code <= 67 || (code >= 80 && code <= 82)) return ['rain', 'Rain'];
  if (code <= 77 || code === 85 || code === 86) return ['cloud', 'Snow'];
  return ['rain', 'Storms'];
}
function wxFor(day) {
  const w = weather?.[day];
  if (!w) return null;
  const [ic, word] = wxWord(w.code);
  return h('span', { class: 'wx' }, icon(ic, 16), `${Math.round(w.tmax)}° · ${word}${w.rain >= 30 ? ` ${w.rain}%` : ''}`);
}
const wetDays = (ds) => ds.some((d) => (weather?.[d]?.rain ?? 0) >= 60);

// ---------- filtering ----------
function days() {
  const [a, b] = dateRange(f.range, f.picked);
  const out = [];
  for (let d = a; d <= b; d = addDays(d, 1)) out.push(ymd(d));
  return out;
}
function defaultStartHour(day) {
  const now = new Date();
  if (day === ymd(now)) return Math.min(22, now.getHours() + (now.getMinutes() > 15 ? 1 : 0));
  return 10;
}
const driveLimit = () => f.drive ?? state.settings.driveMin;

export function filtered() {
  const ds = days();
  const first = ds[0], last = ds[ds.length - 1];
  const drive = driveLimit();
  const out = [];
  for (const ev of state.data.events) {
    if (ev.status === 'cancelled') continue;
    if (ev.date > last || (ev.end_date || ev.date) < first) continue;
    if (isHidden(ev)) continue;
    if (drive !== 'any' && (ev.venue?.drive_min === undefined || ev.venue.drive_min > drive)) continue;
    if (f.cats.size && !f.cats.has(ev.category)) continue;
    if (f.freeOnly && ev.free !== true) continue;
    if (state.settings.kidFriendly && ev.kid_friendly === false) continue;
    if (f.indoorOnly && isOutdoors(ev)) continue;
    let fit = null;
    if (f.timeOn) {
      const day = f.timeDay || first;
      if (ev.date > day || (ev.end_date || ev.date) < day) continue;
      fit = checkFit(ev, { day, startHour: f.startHour ?? defaultStartHour(day), hours: f.hours });
      if (fit.fit === 'no') continue;
    }
    out.push({ ev, fit });
  }
  return out;
}

const filterCount = () => f.cats.size + (f.freeOnly ? 1 : 0) + (f.indoorOnly ? 1 : 0) + (state.settings.kidFriendly ? 1 : 0);

// ---------- rows ----------
export function row(ev, { fit, showDate = false, why = [] } = {}) {
  const isNew = Boolean(state.prevVisit && ev.first_seen && +new Date(ev.first_seen) > state.prevVisit);
  const open = ev.kind === 'open' && ev.end_date && ev.end_date !== ev.date;
  let t;
  if (open) t = h('div', { class: 't' }, 'Daily', h('small', {}, `until ${parseYmd(ev.end_date).getDate()} ${MONTHS[parseYmd(ev.end_date).getMonth()]}`));
  else if (ev.time_known) t = h('div', { class: 't' }, fmtTime(new Date(ev.start)), showDate ? h('small', {}, fmtDay(new Date(ev.start))) : null);
  else t = h('div', { class: 't' }, h('span', { class: 'muted' }, '—'), h('small', {}, showDate ? fmtDay(parseYmd(ev.date)) : 'time tbc'));
  const venue = [ev.venue?.name, ev.venue?.town && !ev.venue?.name?.includes(ev.venue.town) ? ev.venue.town : ''].filter(Boolean).join(', ');
  const tags = [
    ev.free === true ? h('span', { class: 'acc' }, 'Free') : ev.price_text ? h('span', {}, ev.price_text) : null,
    h('span', {}, driveText(ev)),
    ev.kid_friendly === true ? h('span', {}, 'Family') : null,
    isOutdoors(ev) ? h('span', {}, 'Outdoors') : null,
    fit?.fit === 'maybe' ? h('span', { class: 'acc' }, fit.reason === 'time not listed' ? 'Might fit · time tbc' : 'Might fit · hours tbc') : null,
    why.map((w) => h('span', {}, w)),
    inMaybe(ev.id) ? h('span', {}, 'On Maybe list') : null,
    ev.status && ev.status !== 'scheduled' ? h('span', { class: 'acc' }, ev.status) : null,
  ];
  return h('article', { class: `row${isFollowed(ev) ? ' followed' : ''}`, onclick: () => openDetail(ev) },
    t,
    h('div', {},
      h('h3', {}, isNew ? h('span', { class: 'dot', title: 'New since your last visit' }) : null, ev.title),
      venue && h('div', { class: 'sub' }, venue),
      h('div', { class: 'tags' }, tags)),
    ev.image ? h('div', { class: 'img', style: `background-image:url('${ev.image.replace(/'/g, '%27')}')` }) : h('div'));
}
// Used by other tabs that show an event in a list.
export const card = (ev, fit) => row(ev, { fit, showDate: true });

function sortTimed(a, b) {
  const ra = a.fit?.fit === 'maybe' ? 1 : 0, rb = b.fit?.fit === 'maybe' ? 1 : 0;
  if (ra !== rb) return ra - rb;
  const ta = a.ev.time_known ? a.ev.start.slice(11, 16) : '99', tb = b.ev.time_known ? b.ev.start.slice(11, 16) : '99';
  return (isFollowed(b.ev) - isFollowed(a.ev)) || ta.localeCompare(tb) || a.ev.title.localeCompare(b.ev.title);
}

// ---------- shortlist ----------
const SHORTLIST_FROM = 8; // with fewer things than this, the list is already short
function shortlist(results, ds) {
  // Choosing a kind of thing is already narrowing down, so the mix would only get in the way.
  if (f.range !== 'weekend' || f.cats.size || results.length < SHORTLIST_FROM) return null;
  const picks = pickShortlist(results.map((r) => r.ev), {
    days: f.timeOn ? [f.timeDay] : ds, kids: state.settings.kidFriendly, weather, votes: state.votes, isFollowed,
  });
  if (picks.length < 2) return null;
  const fits = new Map(results.map((r) => [r.ev.id, r.fit]));
  return h('section', { class: 'day picks' },
    h('div', { class: 'dayhead' }, h('h2', {}, 'Shortlist', h('span', {}, `${picks.length} to start with`))),
    picks.map((p) => row(p.ev, { fit: fits.get(p.ev.id), showDate: true, why: p.why })));
}

// ---------- render ----------
export function renderWeekend(root) {
  if (!weather) loadWeather().then(() => { if (root.classList.contains('v-weekend') && !$('#sheet')) renderWeekend(root); });
  const ds = days();
  if (f.timeOn && !ds.includes(f.timeDay)) f.timeDay = ds[0];
  const results = filtered();
  const meta = state.data.meta || {};
  const drive = driveLimit();
  const isOpen = (r) => r.ev.kind === 'open' && r.ev.end_date !== r.ev.date;
  const single = results.filter((r) => !isOpen(r));
  const ongoing = results.filter(isOpen);

  const title = f.range === 'pick' && f.picked ? fmtDay(parseYmd(f.picked), { long: true }) : RANGE_TITLES[f.range];
  const header = h('header', { class: 'top' },
    h('div', {}, h('div', { class: 'eyebrow' }, meta.generated_at ? `Belfast · updated ${timeAgo(meta.generated_at)}` : 'Belfast'), h('h1', {}, title)),
    h('button', { class: 'iconbtn', 'aria-label': f.view === 'list' ? 'Show map' : 'Show list', onclick: () => { f.view = f.view === 'list' ? 'map' : 'list'; renderWeekend(root); } }, icon(f.view === 'list' ? 'map' : 'list')));

  const dates = h('div', { class: 'dates' },
    [['today', 'Today'], ['tomorrow', 'Tomorrow'], ['weekend', 'Weekend'], ['next-weekend', 'Next weekend']].map(([k, l]) =>
      h('button', { class: f.range === k ? 'on' : '', onclick: () => { f.range = k; renderWeekend(root); } }, l)),
    h('label', { class: `datepick${f.range === 'pick' ? ' on' : ''}` }, f.range === 'pick' && f.picked ? fmtDay(parseYmd(f.picked)) : 'Pick a date',
      h('input', { type: 'date', min: ymd(new Date()), value: f.picked, onchange: (e) => { if (!e.target.value) return; f.picked = e.target.value; f.range = 'pick'; renderWeekend(root); } })));

  const controls = h('div', { class: 'controls' },
    h('button', { class: `ctl${f.timeOn ? ' on' : ''}`, onclick: () => { f.timeOn = !f.timeOn; if (f.timeOn && !f.timeDay) f.timeDay = ds[0]; renderWeekend(root); } },
      icon('clock', 16), f.timeOn ? `Free for ${f.hours}h` : 'Free for…'),
    h('button', { class: 'ctl', onclick: () => openFilters(root) }, icon('car', 16), drive === 'any' ? 'Any distance' : `${drive} min`),
    h('button', { class: `ctl${filterCount() ? ' on' : ''}`, onclick: () => openFilters(root) }, icon('sliders', 16), 'Filters', filterCount() ? h('span', { class: 'n' }, String(filterCount())) : null));

  const timePanel = f.timeOn && h('div', { class: 'timepanel' },
    ds.length > 1 && h('div', { class: 'trow' }, h('span', { class: 'lbl' }, 'Day'),
      h('div', { class: 'seg' }, ds.map((d) => h('button', { class: f.timeDay === d ? 'on' : '', onclick: () => { f.timeDay = d; f.startHour = null; renderWeekend(root); } }, DAYNAMES[parseYmd(d).getDay()].slice(0, 3))))),
    h('div', { class: 'trow' }, h('span', { class: 'lbl' }, 'Hours'),
      h('div', { class: 'seg' }, [1, 2, 3, 4, 5, 6, 8].map((n) => h('button', { class: f.hours === n ? 'on' : '', onclick: () => { f.hours = n; renderWeekend(root); } }, String(n))))),
    h('div', { class: 'trow' }, h('span', { class: 'lbl' }, 'From'),
      h('select', { class: 'plain', onchange: (e) => { f.startHour = Number(e.target.value); renderWeekend(root); } },
        Array.from({ length: 17 }, (_, i) => i + 7).map((hr) => h('option', { value: hr, selected: hr === (f.startHour ?? defaultStartHour(f.timeDay)) }, `${String(hr).padStart(2, '0')}:00`))),
      h('span', { class: 'small muted' }, 'includes the drive there and back')));

  const wet = weather && wetDays(ds) && !f.indoorOnly;
  const summary = h('div', { class: 'summary' },
    results.length ? [h('b', {}, `${results.length} ${results.length === 1 ? 'thing' : 'things'}`), ` within ${drive === 'any' ? 'any distance' : `${drive} min`} of home`] : null,
    wet ? h('span', {}, ' · rain likely, ', h('button', { class: 'hint', style: 'padding:0', onclick: () => { f.indoorOnly = true; renderWeekend(root); } }, 'indoor only?')) : null);

  let body;
  if (f.view === 'map') body = h('div', { id: 'map', class: 'map' });
  else if (!results.length) {
    body = h('div', { class: 'empty' }, h('p', {}, 'Nothing matches'),
      drive !== 'any' && drive < 60
        ? h('button', { class: 'hint', onclick: () => { f.drive = drive === 15 ? 30 : 60; renderWeekend(root); } }, `Try ${drive === 15 ? 30 : 60} minutes away`)
        : h('p', {}, 'Try fewer filters'));
  } else {
    const groupDays = f.timeOn ? [f.timeDay] : ds;
    body = h('div', {},
      shortlist(results, ds),
      groupDays.map((d) => {
        const items = single.filter((r) => r.ev.date === d).sort(sortTimed);
        const dt = parseYmd(d);
        return h('section', { class: 'day' },
          h('div', { class: 'dayhead' }, h('h2', {}, DAYNAMES[dt.getDay()], h('span', {}, `${dt.getDate()} ${MONTHS[dt.getMonth()]}`)), wxFor(d)),
          items.length ? items.map((r) => row(r.ev, { fit: r.fit })) : h('p', { class: 'hint' }, 'Nothing at a set time. See what’s on all day below.'));
      }),
      ongoing.length > 0 && h('section', {},
        h('div', { class: 'group-label' }, h('span', {}, `On all ${ds.length > 1 ? 'weekend' : 'day'}`), h('span', {}, String(ongoing.length))),
        ongoing.sort(sortTimed).map((r) => row(r.ev, { fit: r.fit }))));
  }

  mount(root, header, dates, controls, timePanel, summary, body);
  if (f.view === 'map') showMap($('#map', root), results.map((r) => r.ev), meta.home);
}

// ---------- filter sheet ----------
function openFilters(root) {
  closeDetail();
  const cats = state.data.meta.categories || {};
  const redraw = () => { closeDetail(); renderWeekend(root); openFilters(root); };
  const drive = driveLimit();
  const toggle = (label, on, fn) => h('button', { class: 'opt', onclick: () => { fn(); redraw(); } }, label, h('span', { class: `switch${on ? ' on' : ''}` }));
  const sheet = h('div', { id: 'sheet', class: 'sheet-wrap', onclick: (e) => { if (e.target.id === 'sheet') closeDetail(); } },
    h('div', { class: 'sheet fsheet' },
      h('div', { class: 'grab' }),
      h('div', { class: 'pad' },
        h('h2', {}, 'Filters'),
        h('div', { class: 'section-title' }, 'Drive from home'),
        h('div', { class: 'seg' }, [15, 30, 45, 60, 'any'].map((m) => h('button', { class: drive === m ? 'on' : '', onclick: () => { f.drive = m; redraw(); } }, m === 'any' ? 'Any' : `${m} min`))),
        h('div', { class: 'section-title' }, 'Show'),
        toggle('Kid-friendly only', state.settings.kidFriendly, () => { state.settings.kidFriendly = !state.settings.kidFriendly; saveSettings(); }),
        toggle('Free only', f.freeOnly, () => { f.freeOnly = !f.freeOnly; }),
        toggle('Indoor only', f.indoorOnly, () => { f.indoorOnly = !f.indoorOnly; }),
        h('div', { class: 'section-title' }, 'Kind of thing'),
        Object.entries(cats).filter(([k]) => k !== 'other').map(([k, label]) =>
          h('button', { class: 'opt', onclick: () => { f.cats.has(k) ? f.cats.delete(k) : f.cats.add(k); redraw(); } }, label, icon('check', 18, f.cats.has(k) ? '' : 'off'))),
        h('div', { class: 'btnrow', style: 'margin-top:20px' },
          h('button', { class: 'btn', onclick: () => { f.cats.clear(); f.freeOnly = false; f.indoorOnly = false; f.drive = null; redraw(); } }, 'Reset'),
          h('button', { class: 'btn primary', onclick: closeDetail }, `Show ${filtered().length}`)))));
  document.body.append(sheet);
  document.body.classList.add('noscroll');
}
