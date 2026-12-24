import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// The app's files are browser modules with no package.json, so load them in a way every Node version accepts.
const asUrl = (code) => `data:text/javascript,${encodeURIComponent(code)}`;
const src = (f) => readFileSync(new URL(`../site/js/${f}`, import.meta.url), 'utf8');
const { pickShortlist } = await import(asUrl(src('picks.js').replace("'./util.js'", `'${asUrl(src('util.js')).replace(/'/g, '%27')}'`)));

const SAT = '2027-01-09', SUN = '2027-01-10';
const base = { days: [SAT, SUN], now: new Date(`${SAT}T08:00:00`) };
let n = 0;
const ev = (title, o = {}) => {
  const date = o.date || SAT, time = o.time === undefined ? '14:00' : o.time;
  return { id: `e${++n}`, title, date, end_date: date, kind: 'timed', category: 'other', status: 'scheduled',
    start: time ? `${date}T${time}:00` : date, time_known: Boolean(time), ...o, venue: { name: `Place ${n}`, drive_min: 10, ...o.venue } };
};
const titles = (evs, o = {}) => pickShortlist(evs, { ...base, ...o }).map((p) => p.ev.title);

test('theatre never takes more than two of the five places', () => {
  const shows = Array.from({ length: 8 }, (_, i) => ev(`Panto ${'abcdefgh'[i]}`, { category: 'theatre', kid_friendly: true, free: true }));
  const got = titles([...shows, ev('Craft fair', { category: 'market' }), ev('Art', { category: 'exhibition' }), ev('Match', { category: 'sport' })]);
  assert.equal(got.length, 5);
  assert.equal(got.filter((t) => t.startsWith('Panto')).length, 2);
});

test('leaves out adult nights, evenings, pubs and courses, and does not pad', () => {
  assert.deepEqual(titles([ev('Techno all-dayer'), ev('Drama club Term 2'), ev('Quiz', { venue: { name: 'Errigle Inn' } }), ev('Late show', { time: '20:00' }),
    ev('Some singer', { time: null }), ev('Lego day')]), ['Lego day']);
});

test('evening things are allowed when the kid-friendly filter is off', () => {
  assert.deepEqual(titles([ev('Late show', { time: '20:00' })], { kids: false }), ['Late show']);
});

test('rain drops outdoor things and a dry day favours them', () => {
  const evs = [ev('Forest walk', { category: 'outdoor', indoor: false }), ev('Museum day', { category: 'exhibition', indoor: true })];
  const sky = (rain) => ({ weather: { [SAT]: { rain }, [SUN]: { rain } } });
  assert.deepEqual(titles(evs, sky(90)), ['Museum day']);
  assert.deepEqual(pickShortlist(evs, { ...base, ...sky(5) }).find((p) => p.ev.title === 'Forest walk').why, ['Dry day for it']);
});

test('a show on both days appears once and says so', () => {
  const v = { venue: { name: 'Grand Opera House' } };
  const got = pickShortlist([ev('The Little Mermaid', v), ev('The Little Mermaid', { ...v, date: SUN })], base);
  assert.equal(got.length, 1);
  assert.ok(got[0].why.some((w) => w.startsWith('Also ')));
});

test('things already started, or voted No, drop out', () => {
  const a = ev('Lego morning', { time: '10:00' }), b = ev('Puppet show');
  assert.deepEqual(titles([a, b], { now: new Date(`${SAT}T12:00:00`) }), ['Puppet show']);
  assert.deepEqual(titles([a, b], { votes: [{ eventId: b.id, vote: 'no' }] }), ['Lego morning']);
});
