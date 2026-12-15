// The "we have N hours, within X minutes' drive" rule from the spec.
//
// An event fits when drive there + time at the event + drive back <= N hours, and the event is
// happening at some point inside that window. Open-all-day things (markets, exhibitions) count
// if they are open then. Events without a listed time are "maybe" and sorted below confirmed fits.
import { lengthFor } from './store.js';
import { parseYmd } from './util.js';

const H = 3600000;
const ASSUMED_OPEN = [10, 17]; // hours assumed for open events with no hours listed

export function durationHours(ev) {
  if (ev.time_known && ev.end && ev.start && ev.kind !== 'open') {
    const d = (new Date(ev.end) - new Date(ev.start)) / H;
    if (d > 0 && d <= 12) return Math.min(d, lengthFor(ev.category) * 2);
  }
  return lengthFor(ev.category);
}

// Returns {fit: 'yes'|'maybe'|'no', reason}
export function checkFit(ev, { day, startHour, hours }) {
  const drive = (ev.venue?.drive_min ?? 0) / 60; // hours one way
  const dur = durationHours(ev);
  const w0 = +parseYmd(day) + startHour * H;
  const w1 = w0 + hours * H;
  if (2 * drive + dur > hours + 1e-9) return { fit: 'no', reason: 'too long with travel' };

  const open = ev.kind === 'open' || (ev.time_known && ev.end && (new Date(ev.end) - new Date(ev.start)) / H > dur * 1.5);
  if (open) {
    let a, b, assumed = false;
    if (ev.kind === 'open' || !ev.time_known) {
      a = +parseYmd(day) + ASSUMED_OPEN[0] * H;
      b = +parseYmd(day) + ASSUMED_OPEN[1] * H;
      assumed = true;
      // Multi-day event that lists daily times on its start (e.g. 10am–4pm every day).
      if (ev.time_known && ev.start?.length > 10 && ev.end?.length > 10) {
        const s = new Date(ev.start), e = new Date(ev.end);
        const sh = s.getHours() + s.getMinutes() / 60, eh = e.getHours() + e.getMinutes() / 60;
        if (eh > sh) { a = +parseYmd(day) + sh * H; b = +parseYmd(day) + eh * H; assumed = false; }
      }
    } else {
      a = +new Date(ev.start);
      b = +new Date(ev.end);
    }
    const from = Math.max(a, w0 + drive * H);
    const to = Math.min(b, w1 - drive * H);
    if (to - from >= dur * H - 1) return assumed ? { fit: 'maybe', reason: 'opening hours not listed' } : { fit: 'yes' };
    return { fit: 'no', reason: 'not open then' };
  }
  if (!ev.time_known) return { fit: 'maybe', reason: 'time not listed' };
  const t = +new Date(ev.start);
  if (t - drive * H >= w0 && t + dur * H + drive * H <= w1) return { fit: 'yes' };
  return { fit: 'no', reason: 'starts outside your time' };
}
