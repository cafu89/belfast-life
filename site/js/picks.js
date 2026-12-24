// The weekend shortlist: about five things worth a look, chosen by fixed rules (no AI, no network).
//
// It starts from the list the filters already allow (drive time, kid-friendly, hidden venues), drops
// what doesn't suit a family day out, scores the rest, then picks one at a time, marking down kinds
// of thing (and days) already chosen so that theatre can't fill it. Fewer than five is fine: it never pads.
import { norm, parseYmd, ymd, DAY } from './util.js';

const MAX_PICKS = 5;
const MIN_SCORE = 1;
const MAX_THEATRE = 2;
const WET = 60; // % chance of rain, same as the "indoor only?" hint
const DRY = 30;

// Listings rarely say who they're for, so these fill the gap.
const FOR_KIDS = /\b(kids?|child(ren)?s?|toddlers?|family[- ]friendly|(whole|all the) family|fun for all|all ages|pantos?|pantomimes?|santa|grotto|fairy ?tales?|puppets?|story ?(time|telling)|lego|circus|skat(e|ing)|dinosaurs?|goldilocks|mermaid|cinderella|aladdin|snow white|sleeping beauty|peter pan|gruffalo|geppetto|pinocchio)\b/i;
const KIDS_PLACE = /\b(w5|zoo|museum|aquarium|farm|park|castle)\b/i;
const NOT_FOR_KIDS = /\b(adults?|menopause|tribute|raves?|techno|djs?|club night|night party|party night|headline show|singles|dating|whiske?y|gin|cocktails?|wine|beer|pub (tour|crawl)|comedy|comedian|stand[- ]?up|burlesque|addictions?|menace|dread|murder)\b/i;
const PUB = /\b(inn|bar|pub|tavern|club|nightclub)\b/i;
// Things you enrol in or attend for work, not a day out.
const NOT_A_DAY_OUT = /\b(term \d|courses?|training|book launch|conference|seminar|webinar|networking|cpd|auditions?)\b/i;
const STAGE = /\b(theatre|opera house|the mac)\b/i;

const isOpen = (ev) => ev.kind === 'open' && ev.end_date && ev.end_date !== ev.date;
const startHour = (ev) => (ev.time_known && ev.start?.length > 10 ? Number(ev.start.slice(11, 13)) : null);
const text = (ev) => [ev.title, ev.description, ...(ev.tags || [])].filter(Boolean).join(' ');

function kindOf(ev) {
  if (ev.category === 'exhibition') return 'exhibition';
  return ev.category === 'theatre' || STAGE.test(ev.venue?.name || '') ? 'theatre' : ev.category || 'other';
}

function suits(ev, { kids, now }) {
  if (NOT_A_DAY_OUT.test(text(ev)) || (ev.status && ev.status !== 'scheduled')) return false;
  if (!isOpen(ev) && ev.time_known && ev.start && +new Date(ev.start) < +now) return false; // already started
  if (!kids) return true;
  if (startHour(ev) >= 19) return false;
  if (NOT_FOR_KIDS.test(text(ev))) return false;
  if (FOR_KIDS.test(text(ev))) return true;
  // No sign either way: allow it only if it isn't in a pub and we know it isn't an evening do.
  return !PUB.test(ev.venue?.name || '') && (isOpen(ev) || ev.time_known || ev.kid_friendly === true || isOutdoors(ev));
}

// Listings sometimes tag these wrongly: a big top is dry, and a walking tour isn't, wherever it starts.
export function isOutdoors(ev) {
  if (/\bbig top\b/i.test(ev.venue?.name || '')) return false;
  return ev.indoor === false || ev.category === 'outdoor';
}

// Only counts where the forecast is known.
function weatherFit(ev, day, weather) {
  const rain = weather?.[day]?.rain;
  if (rain === undefined || rain === null) return 0;
  const outdoors = isOutdoors(ev);
  if (rain >= WET) return outdoors ? -4 : ev.indoor === true ? 1 : 0;
  return rain <= DRY && outdoors ? 1.5 : 0;
}

function score(ev, day, lastDay, ctx) {
  let s = 1;
  if (ctx.kids) {
    if (FOR_KIDS.test(text(ev))) s += 3;
    else if (ev.kid_friendly === true) s += 2;
    else if (KIDS_PLACE.test(ev.venue?.name || '')) s += 1;
  }
  const drive = ev.venue?.drive_min;
  s += drive === undefined ? -1 : Math.max(-1, 1 - drive / 15);
  if (ev.free === true) s += 1;
  s += weatherFit(ev, day, ctx.weather);
  if (isOpen(ev)) {
    const left = (parseYmd(ev.end_date) - parseYmd(lastDay)) / DAY;
    const run = (parseYmd(ev.end_date) - parseYmd(ev.date)) / DAY;
    if (left <= 7) s += 1; // last chance
    else if (run > 60) s -= 1; // always on, so no reason to go this weekend
  } else if (ev.time_known) s += 0.5;
  if (ctx.isFollowed(ev)) s += 2;
  if (ctx.votes.some((v) => v.eventId === ev.id && v.vote === 'yes')) s += 2;
  return s;
}

function reasons(c, ctx) {
  const { ev, day } = c;
  const out = [];
  if (ctx.kids && ev.kid_friendly !== true && FOR_KIDS.test(text(ev))) out.push('Looks family-friendly');
  const fit = weatherFit(ev, day, ctx.weather);
  if (fit > 0) out.push(isOutdoors(ev) ? 'Dry day for it' : 'Indoors');
  if (c.alsoOn) out.push(`Also ${parseYmd(c.alsoOn).toLocaleDateString('en-GB', { weekday: 'long' })}`);
  return out;
}

/**
 * events: what the current filters allow. days: ['YYYY-MM-DD', …] being shown.
 * Returns [{ev, day, why: [text]}] in the order they happen, all-day things last.
 */
export function pickShortlist(events, { days, kids = true, weather = null, votes = [], isFollowed = () => false, now = new Date() }) {
  const ctx = { kids, weather, votes, isFollowed, now };
  const lastDay = days[days.length - 1];
  const saidNo = new Set(votes.filter((v) => v.vote === 'no').map((v) => v.eventId));

  // One entry per show, however many times it's on over the weekend.
  const shows = new Map();
  for (const ev of events) {
    const key = `${norm(ev.title)}|${norm(ev.venue?.name)}`;
    if (!shows.has(key)) shows.set(key, { options: [], no: false });
    const show = shows.get(key);
    if (saidNo.has(ev.id)) show.no = true;
    if (!suits(ev, ctx)) continue;
    // Nothing open all day is worth suggesting late on its last day.
    const on = isOpen(ev) ? days.filter((d) => d >= ev.date && d <= ev.end_date && !(d === ymd(now) && now.getHours() >= 16)) : [ev.date];
    for (const day of on) show.options.push({ ev, day, score: score(ev, day, lastDay, ctx) });
  }

  const pool = [];
  for (const { options, no } of shows.values()) {
    if (no || !options.length) continue;
    for (const o of options) {
      const other = isOpen(o.ev) ? null : options.find((x) => x.day !== o.day);
      pool.push({ ...o, show: options, kind: kindOf(o.ev), alsoOn: other?.day });
    }
  }

  const picks = [];
  while (picks.length < MAX_PICKS) {
    let best = null, bestScore = -Infinity;
    for (const c of pool) {
      if (picks.some((p) => p.show === c.show)) continue;
      const sameKind = picks.filter((p) => p.kind === c.kind).length;
      if (c.kind === 'theatre' && sameKind >= MAX_THEATRE) continue;
      if (c.ev.venue?.name && picks.some((p) => p.ev.venue?.name === c.ev.venue.name)) continue;
      // Lean towards the emptier day, so one day doesn't take every timed pick.
      const sameDay = isOpen(c.ev) ? 0 : picks.filter((p) => !isOpen(p.ev) && p.day === c.day).length;
      const worth = c.score - 1.5 * sameKind;
      if (worth <= MIN_SCORE) continue;
      const s = worth - 0.5 * sameDay;
      if (s > bestScore || (best && s === bestScore && c.ev.title < best.ev.title)) { best = c; bestScore = s; }
    }
    if (!best) break;
    picks.push(best);
  }

  const order = (c) => (isOpen(c.ev) ? '9' : `${c.day}${c.ev.time_known ? c.ev.start.slice(11, 16) : '99'}`);
  return picks.sort((a, b) => order(a).localeCompare(order(b)) || a.ev.title.localeCompare(b.ev.title))
    .map((c) => ({ ev: c.ev, day: c.day, why: reasons(c, ctx) }));
}
