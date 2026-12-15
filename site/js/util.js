// Small helpers shared by every tab.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'html') el.innerHTML = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

// ---- dates (the app is used in Northern Ireland, so the phone's local time is Belfast time) ----
export const DAY = 86400000;

export function ymd(d) {
  const z = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}`;
}
export function parseYmd(s) {
  const [y, m, d] = s.split('-').map(Number);
  return new Date(y, m - 1, d);
}
export function addDays(d, n) {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}
export function startOfDay(d) {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  return x;
}
const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export function fmtDay(d, { long = false } = {}) {
  const today = startOfDay(new Date());
  const diff = Math.round((startOfDay(d) - today) / DAY);
  if (!long && diff === 0) return 'Today';
  if (!long && diff === 1) return 'Tomorrow';
  return `${WD[d.getDay()]} ${d.getDate()} ${MO[d.getMonth()]}`;
}
export function fmtTime(d) {
  let hr = d.getHours();
  const m = d.getMinutes();
  const ap = hr >= 12 ? 'pm' : 'am';
  hr = hr % 12 || 12;
  return m ? `${hr}:${String(m).padStart(2, '0')}${ap}` : `${hr}${ap}`;
}
export function timeAgo(iso) {
  const mins = Math.round((Date.now() - new Date(iso)) / 60000);
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} hour${hrs > 1 ? 's' : ''} ago`;
  const days = Math.round(hrs / 24);
  return `${days} day${days > 1 ? 's' : ''} ago`;
}

// Weekend = Saturday and Sunday. On a Sunday "this weekend" is just today.
export function dateRange(kind, picked) {
  const today = startOfDay(new Date());
  const dow = today.getDay();
  if (kind === 'today') return [today, today];
  if (kind === 'tomorrow') { const t = addDays(today, 1); return [t, t]; }
  if (kind === 'weekend' || kind === 'next-weekend') {
    let sat = addDays(today, (6 - dow + 7) % 7);
    if (dow === 0) sat = addDays(today, -1);
    if (kind === 'next-weekend') sat = addDays(sat, 7);
    let from = sat < today ? today : sat;
    return [from, addDays(sat, 1)];
  }
  if (kind === 'pick' && picked) { const p = parseYmd(picked); return [p, p]; }
  return [today, today];
}

export function eventStart(ev) {
  if (!ev.start) return null;
  if (ev.start.length <= 10) return parseYmd(ev.start);
  return new Date(ev.start);
}

export function whenText(ev) {
  const s = eventStart(ev);
  if (!s) return '';
  if (ev.kind === 'open' && ev.end_date && ev.end_date !== ev.date) {
    const end = parseYmd(ev.end_date);
    const started = parseYmd(ev.date) <= startOfDay(new Date());
    return started ? `On until ${fmtDay(end, { long: true })}` : `${fmtDay(parseYmd(ev.date))} – ${fmtDay(end, { long: true })}`;
  }
  if (!ev.time_known) return `${fmtDay(s)} · time not listed`;
  return `${fmtDay(s)} · ${fmtTime(s)}`;
}

export function driveText(ev) {
  const m = ev.venue?.drive_min;
  if (m === undefined || m === null) return 'location unknown';
  return `${ev.venue.drive_estimated ? '≈' : ''}${Math.round(m)} min drive`;
}

// ---- calendar files and sharing ----
function icsDate(d) {
  return d.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
}
function icsEscape(s) {
  return String(s || '').replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/([,;])/g, '\\$1');
}
export function downloadIcs({ uid, title, start, end, allDay, location, url, description, alarmMinutes }) {
  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Belfast Life//EN', 'CALSCALE:GREGORIAN', 'BEGIN:VEVENT',
    `UID:${uid}@belfast-life`, `DTSTAMP:${icsDate(new Date())}`,
  ];
  if (allDay) {
    const d = ymd(start).replace(/-/g, '');
    const e = ymd(addDays(end || start, 1)).replace(/-/g, '');
    lines.push(`DTSTART;VALUE=DATE:${d}`, `DTEND;VALUE=DATE:${e}`);
  } else {
    lines.push(`DTSTART:${icsDate(start)}`, `DTEND:${icsDate(end || new Date(+start + 2 * 3600000))}`);
  }
  lines.push(`SUMMARY:${icsEscape(title)}`);
  if (location) lines.push(`LOCATION:${icsEscape(location)}`);
  if (url) lines.push(`URL:${url}`);
  lines.push(`DESCRIPTION:${icsEscape([description, url].filter(Boolean).join('\n'))}`);
  if (alarmMinutes !== undefined) {
    lines.push('BEGIN:VALARM', 'ACTION:DISPLAY', `DESCRIPTION:${icsEscape(title)}`, `TRIGGER:-PT${alarmMinutes}M`, 'END:VALARM');
  }
  lines.push('END:VEVENT', 'END:VCALENDAR');
  const blob = new Blob([lines.join('\r\n')], { type: 'text/calendar;charset=utf-8' });
  const a = h('a', { href: URL.createObjectURL(blob), download: `${title.replace(/[^\w ]+/g, '').slice(0, 40) || 'event'}.ics` });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
}

export function shareWhatsApp(ev) {
  const where = [ev.venue?.name, ev.venue?.town].filter(Boolean).join(', ');
  const text = `${ev.title}\n${whenText(ev)}${where ? `\n${where}` : ''}\n${ev.url}`;
  window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
}

export function toast(msg) {
  const t = h('div', { class: 'toast' }, msg);
  document.body.append(t);
  setTimeout(() => t.classList.add('show'), 10);
  setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 2500);
}

export function norm(s) {
  return String(s || '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
}

// Replace an element's contents, skipping empty values and flattening lists.
export function mount(root, ...children) {
  root.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false && c !== '')
    .map((c) => (c instanceof Node ? c : document.createTextNode(String(c)))));
}
