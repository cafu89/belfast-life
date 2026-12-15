// "This weekend" tab: date buttons, the time filter, other filters, weather, list or map.
import { checkFit } from './fit.js';
import { openDetail } from './detail.js';
import { showMap } from './map.js';
import { state, isFollowed, isHidden, saveSettings, inMaybe } from './store.js';
import { $, h, dateRange, ymd, addDays, fmtDay, whenText, driveText, parseYmd, timeAgo, mount } from './util.js';

const CAT_ICON = { gig: '🎸', theatre: '🎭', sport: '🏟️', family: '🧸', outdoor: '🌳', market: '🛍️', exhibition: '🖼️', talk: '🎤', other: '✨' };
export { CAT_ICON };

const f = {
  range: 'weekend',
  picked: '',
  timeOn: false,
  timeDay: '',
  startHour: null,
  hours: 3,
  drive: null, // null = use settings default
  cats: new Set(),
  freeOnly: false,
  indoorOnly: false,
  view: 'list',
};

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
function wxIcon(code) {
  if (code === 0) return '☀️';
  if (code <= 2) return '🌤️';
  if (code === 3) return '☁️';
  if (code <= 48) return '🌫️';
  if (code <= 67 || (code >= 80 && code <= 82)) return '🌧️';
  if (code <= 77 || code === 85 || code === 86) return '🌨️';
  return '⛈️';
}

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

export function filtered() {
  const ds = days();
  const first = ds[0], last = ds[ds.length - 1];
  const drive = f.drive ?? state.settings.driveMin;
  const out = [];
  for (const ev of state.data.events) {
    if (ev.status === 'cancelled') continue;
    if (ev.date > last || (ev.end_date || ev.date) < first) continue;
    if (isHidden(ev)) continue;
    if (drive !== 'any') {
      if (ev.venue?.drive_min === undefined || ev.venue.drive_min > drive) continue;
    }
    if (f.cats.size && !f.cats.has(ev.category)) continue;
    if (f.freeOnly && ev.free !== true) continue;
    if (state.settings.kidFriendly && ev.kid_friendly === false) continue;
    if (f.indoorOnly && ev.indoor === false) continue;
    let fit = null;
    if (f.timeOn) {
      const day = f.timeDay || first;
      if (ev.date > day || (ev.end_date || ev.date) < day) continue;
      fit = checkFit(ev, { day, startHour: f.startHour ?? defaultStartHour(day), hours: f.hours });
      if (fit.fit === 'no') continue;
    }
    out.push({ ev, fit });
  }
  const rank = (x) => (x.fit?.fit === 'maybe' ? 1 : 0);
  out.sort((a, b) => rank(a) - rank(b) || (isFollowed(b.ev) - isFollowed(a.ev)) || a.ev.date.localeCompare(b.ev.date) || (a.ev.start || '').localeCompare(b.ev.start || ''));
  return out;
}

function chip(label, active, onclick, extra = {}) {
  return h('button', { class: `chip${active ? ' on' : ''}`, onclick, ...extra }, label);
}

export function card(ev, fit) {
  const isNew = Boolean(state.prevVisit && ev.first_seen && +new Date(ev.first_seen) > state.prevVisit);
  return h('article', { class: `card${isFollowed(ev) ? ' followed' : ''}`, onclick: () => openDetail(ev) },
    ev.image ? h('div', { class: 'thumb', style: `background-image:url('${ev.image.replace(/'/g, '%27')}')` }) : h('div', { class: `thumb ph cat-${ev.category}` }, CAT_ICON[ev.category] || '✨'),
    h('div', { class: 'body' },
      h('div', { class: 'badges' },
        isNew && h('span', { class: 'badge new' }, 'New'),
        fit?.fit === 'maybe' && h('span', { class: 'badge maybe', title: fit.reason }, 'Might fit'),
        isFollowed(ev) && h('span', { class: 'badge fol' }, '★ Following'),
        inMaybe(ev.id) && h('span', { class: 'badge ml' }, 'On Maybe list'),
        ev.status !== 'scheduled' && ev.status && h('span', { class: 'badge warn' }, ev.status),
      ),
      h('h3', {}, ev.title),
      h('div', { class: 'when' }, whenText(ev)),
      h('div', { class: 'where' }, [ev.venue?.name, ev.venue?.town && !ev.venue?.name?.includes(ev.venue.town) ? ev.venue.town : ''].filter(Boolean).join(', ')),
      h('div', { class: 'meta' },
        h('span', {}, `🚗 ${driveText(ev)}`),
        ev.free === true ? h('span', { class: 'free' }, 'Free') : ev.price_text ? h('span', {}, ev.price_text) : null,
        ev.kid_friendly === true && h('span', {}, '👪 Family'),
        ev.indoor === false && h('span', {}, '🌳 Outdoors'),
      ),
    ));
}

export function renderWeekend(root) {
  loadWeather().then(() => { const w = $('#wx', root); if (w) w.replaceWith(weatherStrip()); });
  const ds = days();
  if (f.timeOn && !ds.includes(f.timeDay)) f.timeDay = ds[0];
  const drive = f.drive ?? state.settings.driveMin;
  const results = filtered();
  const timed = results.filter((r) => !(r.ev.kind === 'open' && !f.timeOn));
  const ongoing = results.filter((r) => r.ev.kind === 'open' && !f.timeOn);

  const meta = state.data.meta || {};
  mount(root, 
    h('header', { class: 'top' },
      h('div', {},
        h('h1', {}, 'What’s on'),
        h('div', { class: 'sub' }, meta.generated_at ? `Updated ${timeAgo(meta.generated_at)}` : 'No data yet'),
      ),
      h('button', { class: `viewtoggle`, onclick: () => { f.view = f.view === 'list' ? 'map' : 'list'; renderWeekend(root); } }, f.view === 'list' ? '🗺️ Map' : '☰ List'),
    ),
    h('div', { class: 'chips scroll' },
      [['today', 'Today'], ['tomorrow', 'Tomorrow'], ['weekend', 'This weekend'], ['next-weekend', 'Next weekend']].map(([k, l]) =>
        chip(l, f.range === k, () => { f.range = k; renderWeekend(root); })),
      h('label', { class: `chip${f.range === 'pick' ? ' on' : ''} datepick` }, f.range === 'pick' && f.picked ? fmtDay(parseYmd(f.picked)) : '📅 Pick',
        h('input', { type: 'date', min: ymd(new Date()), value: f.picked, onchange: (e) => { f.picked = e.target.value; f.range = 'pick'; renderWeekend(root); } })),
    ),
    weatherStrip(),
    h('section', { class: `timebox${f.timeOn ? ' on' : ''}` },
      h('button', { class: 'timetoggle', onclick: () => { f.timeOn = !f.timeOn; if (f.timeOn && !f.timeDay) f.timeDay = ds[0]; renderWeekend(root); } },
        h('span', { class: 'big' }, '⏱️'),
        h('span', {}, f.timeOn ? h('b', {}, `We have ${f.hours} hours`) : 'We have… hours', h('small', {}, f.timeOn ? ` from ${hourLabel(f.startHour ?? defaultStartHour(f.timeDay))}${ds.length > 1 ? ` on ${fmtDay(parseYmd(f.timeDay))}` : ''}` : ' tap to fit plans around your free time')),
        h('span', { class: `switch${f.timeOn ? ' on' : ''}` })),
      f.timeOn && h('div', { class: 'timeopts' },
        ds.length > 1 && h('div', { class: 'row' }, ds.map((d) => chip(fmtDay(parseYmd(d)), f.timeDay === d, () => { f.timeDay = d; f.startHour = null; renderWeekend(root); }))),
        h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'Hours'), [1, 2, 3, 4, 5, 6, 8].map((n) => chip(String(n), f.hours === n, () => { f.hours = n; renderWeekend(root); }))),
        h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'From'),
          h('select', { onchange: (e) => { f.startHour = Number(e.target.value); renderWeekend(root); } },
            Array.from({ length: 17 }, (_, i) => i + 7).map((hr) => h('option', { value: hr, selected: hr === (f.startHour ?? defaultStartHour(f.timeDay)) }, hourLabel(hr))))),
      ),
    ),
    h('div', { class: 'chips scroll' },
      h('span', { class: 'lbl' }, '🚗'),
      [15, 30, 45, 60, 'any'].map((m) => chip(m === 'any' ? 'Any (all NI)' : `${m} min`, drive === m, () => { f.drive = m; renderWeekend(root); })),
    ),
    h('div', { class: 'chips scroll' },
      chip('👪 Kid-friendly', state.settings.kidFriendly, () => { state.settings.kidFriendly = !state.settings.kidFriendly; saveSettings(); renderWeekend(root); }),
      chip('Free', f.freeOnly, () => { f.freeOnly = !f.freeOnly; renderWeekend(root); }),
      chip('☔ Indoor only', f.indoorOnly, () => { f.indoorOnly = !f.indoorOnly; renderWeekend(root); }),
      Object.entries(meta.categories || {}).filter(([k]) => k !== 'other').map(([k, label]) =>
        chip(`${CAT_ICON[k]} ${label.split(' / ')[0]}`, f.cats.has(k), () => { f.cats.has(k) ? f.cats.delete(k) : f.cats.add(k); renderWeekend(root); })),
    ),
    h('div', { class: 'count' }, results.length ? `${results.length} thing${results.length > 1 ? 's' : ''} to do` : ''),
    f.view === 'map'
      ? h('div', { id: 'map', class: 'map' })
      : h('div', { class: 'list' },
        results.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'Nothing matches.'), h('p', { class: 'sub' }, drive !== 'any' ? 'Try a longer drive time or fewer filters.' : 'Try fewer filters.')),
        timed.map((r) => card(r.ev, r.fit)),
        ongoing.length > 0 && h('details', { class: 'ongoing', open: timed.length < 4 },
          h('summary', {}, `On all ${ds.length > 1 ? 'weekend' : 'day'}: exhibitions, markets and more (${ongoing.length})`),
          ongoing.map((r) => card(r.ev, r.fit))),
      ),
  );
  if (f.view === 'map') showMap($('#map', root), results.map((r) => r.ev), state.data.meta.home);
}

function hourLabel(hr) {
  if (hr === 12) return '12 noon';
  return hr < 12 ? `${hr}am` : `${hr - 12}pm`;
}

function weatherStrip() {
  const ds = days();
  if (!weather) return h('div', { id: 'wx', class: 'wx' });
  const items = ds.map((d) => weather[d] && h('div', { class: 'wxday' },
    h('span', { class: 'wxi' }, wxIcon(weather[d].code)),
    h('span', {}, h('b', {}, `${Math.round(weather[d].tmax)}°`), ` ${fmtDay(parseYmd(d))}`),
    h('small', {}, `${weather[d].rain ?? 0}% rain`))).filter(Boolean);
  const wet = ds.some((d) => (weather[d]?.rain ?? 0) >= 60);
  return h('div', { id: 'wx', class: 'wx' }, items,
    wet && !f.indoorOnly && h('button', { class: 'chip small', onclick: (e) => { f.indoorOnly = true; renderWeekend(e.target.closest('.view')); } }, 'Looks wet: indoor only?'));
}
