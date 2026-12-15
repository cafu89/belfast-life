// App state: event data, personal settings (kept on this phone, synced when signed in),
// and the shared "Together" data (votes and the Maybe list) in Firebase.
import { firebaseConfig, allowedEmails } from '../firebase-config.js';

const SETTINGS_KEY = 'bl.settings.v1';
const DEFAULT_SETTINGS = {
  driveMin: 15,
  kidFriendly: true,
  lengths: null, // filled from data defaults
  follows: { artists: [], venues: [] },
  hidden: { venues: [], categories: [] },
};

export const state = {
  data: null, // {meta, events}
  status: null,
  news: null,
  settings: load(),
  prevVisit: Number(localStorage.getItem('bl.lastVisit') || 0),
  user: null, // {uid, email, name}
  votes: [], // [{uid, name, eventId, vote, snap}]
  maybe: [], // [{eventId, addedBy, addedByName, snap}]
  listeners: new Set(),
};

function load() {
  try {
    return { ...structuredClone(DEFAULT_SETTINGS), ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}') };
  } catch {
    return structuredClone(DEFAULT_SETTINGS);
  }
}

export function saveSettings() {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
  if (backend.ready && state.user) backend.savePrefs(state.settings).catch(() => {});
  emit();
}

export function onChange(fn) {
  state.listeners.add(fn);
}
export function emit() {
  for (const fn of state.listeners) fn();
}

export function lengthFor(cat) {
  const l = state.settings.lengths || {};
  return l[cat] ?? state.data?.meta?.default_lengths?.[cat] ?? 2;
}

export async function loadData() {
  const get = (p) => fetch(`${p}?t=${Date.now()}`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const [events, status, news] = await Promise.all([get('data/events.json'), get('data/status.json'), get('data/news.json')]);
  state.data = events || { meta: {}, events: [] };
  state.status = status;
  state.news = news;
  state.byId = new Map(state.data.events.map((e) => [e.id, e]));
  // Remember this visit a little later, so "new" badges survive a quick reload.
  setTimeout(() => localStorage.setItem('bl.lastVisit', String(Date.now())), 8000);
}

// ---------- follows / hidden ----------
export function isFollowed(ev) {
  const f = state.settings.follows;
  const v = (ev.venue?.name || '').toLowerCase();
  if (v && f.venues.some((x) => v.includes(x.toLowerCase()))) return true;
  const arts = (ev.artists || []).map((a) => a.toLowerCase());
  const title = ev.title.toLowerCase();
  return f.artists.some((a) => arts.includes(a.toLowerCase()) || title.includes(a.toLowerCase()));
}
export function isHidden(ev) {
  const hd = state.settings.hidden;
  const v = (ev.venue?.name || '').toLowerCase();
  return hd.categories.includes(ev.category) || (v && hd.venues.some((x) => x.toLowerCase() === v));
}
export function toggleList(list, value) {
  const i = list.findIndex((x) => x.toLowerCase() === value.toLowerCase());
  if (i >= 0) list.splice(i, 1);
  else list.push(value);
  saveSettings();
  return i < 0;
}

// ---------- Together: Firebase when configured, otherwise this phone only ----------
export function snap(ev) {
  return { title: ev.title, date: ev.date, start: ev.start || '', time_known: !!ev.time_known, kind: ev.kind || 'timed',
    end_date: ev.end_date || '', venue: ev.venue?.name || '', town: ev.venue?.town || '', url: ev.url, image: ev.image || '' };
}

const local = {
  ready: true,
  shared: false,
  async init() {
    state.user = { uid: 'me', name: 'Me', email: '' };
    state.votes = JSON.parse(localStorage.getItem('bl.votes') || '[]');
    state.maybe = JSON.parse(localStorage.getItem('bl.maybe') || '[]');
  },
  persist() {
    localStorage.setItem('bl.votes', JSON.stringify(state.votes));
    localStorage.setItem('bl.maybe', JSON.stringify(state.maybe));
    emit();
  },
  async vote(ev, vote) {
    state.votes = state.votes.filter((v) => v.eventId !== ev.id);
    if (vote) state.votes.push({ uid: 'me', name: 'Me', eventId: ev.id, vote, at: Date.now(), snap: snap(ev) });
    this.persist();
  },
  async toggleMaybe(ev) {
    const had = state.maybe.some((m) => m.eventId === ev.id);
    state.maybe = had ? state.maybe.filter((m) => m.eventId !== ev.id) : [...state.maybe, { eventId: ev.id, addedBy: 'me', addedByName: 'Me', at: Date.now(), snap: snap(ev) }];
    this.persist();
    return !had;
  },
  async savePrefs() {},
};

const remote = {
  ready: false,
  shared: true,
  fb: null,
  async init() {
    const v = '13.5.1';
    const base = `https://www.gstatic.com/firebasejs/${v}`;
    const [app, auth, fs] = await Promise.all([
      import(`${base}/firebase-app.js`), import(`${base}/firebase-auth.js`), import(`${base}/firebase-firestore.js`),
    ]);
    const a = app.initializeApp(firebaseConfig);
    this.fb = { auth, fs, authInst: auth.getAuth(a), db: fs.getFirestore(a) };
    this.ready = true;
    auth.onAuthStateChanged(this.fb.authInst, (u) => this.onUser(u));
  },
  onUser(u) {
    this.unsub?.forEach((f) => f());
    this.unsub = [];
    if (!u) { state.user = null; state.votes = []; state.maybe = []; emit(); return; }
    const name = (u.displayName || u.email.split('@')[0]).replace(/^\w/, (c) => c.toUpperCase());
    state.user = { uid: u.uid, email: u.email, name };
    const { fs, db } = this.fb;
    this.unsub.push(fs.onSnapshot(fs.collection(db, 'votes'), (qs) => { state.votes = qs.docs.map((d) => d.data()); emit(); }));
    this.unsub.push(fs.onSnapshot(fs.collection(db, 'maybe'), (qs) => { state.maybe = qs.docs.map((d) => d.data()); emit(); }));
    fs.getDoc(fs.doc(db, 'prefs', u.uid)).then((d) => {
      if (d.exists()) {
        state.settings = { ...state.settings, ...d.data().settings };
        localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
      }
      emit();
    }).catch(() => emit());
  },
  async signIn(email, password) {
    await this.fb.auth.signInWithEmailAndPassword(this.fb.authInst, email, password);
  },
  async signOut() {
    await this.fb.auth.signOut(this.fb.authInst);
  },
  async resetPassword(email) {
    await this.fb.auth.sendPasswordResetEmail(this.fb.authInst, email);
  },
  async vote(ev, vote) {
    const { fs, db } = this.fb;
    const ref = fs.doc(db, 'votes', `${state.user.uid}__${ev.id}`);
    if (!vote) return fs.deleteDoc(ref);
    return fs.setDoc(ref, { uid: state.user.uid, name: state.user.name, eventId: ev.id, vote, at: Date.now(), snap: snap(ev) });
  },
  async toggleMaybe(ev) {
    const { fs, db } = this.fb;
    const ref = fs.doc(db, 'maybe', ev.id);
    if (state.maybe.some((m) => m.eventId === ev.id)) { await fs.deleteDoc(ref); return false; }
    await fs.setDoc(ref, { eventId: ev.id, addedBy: state.user.uid, addedByName: state.user.name, at: Date.now(), snap: snap(ev) });
    return true;
  },
  async savePrefs(settings) {
    const { fs, db } = this.fb;
    return fs.setDoc(fs.doc(db, 'prefs', state.user.uid), { settings });
  },
};

export const firebaseOn = Boolean(firebaseConfig && firebaseConfig.apiKey);
export const backend = firebaseOn ? remote : local;
export { allowedEmails };

export function myVote(eventId) {
  return state.votes.find((v) => v.eventId === eventId && v.uid === state.user?.uid)?.vote || null;
}
export function inMaybe(eventId) {
  return state.maybe.some((m) => m.eventId === eventId);
}
