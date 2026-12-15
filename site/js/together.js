// "Together" tab: each of us swipes yes/no, events we both say yes to become matches,
// plus one shared Maybe list. Saved events are re-checked against today's data.
import { openDetail } from './detail.js';
import { backend, firebaseOn, isHidden, myVote, state } from './store.js';
import { CAT_ICON, card } from './weekend.js';
import { addDays, fmtDay, fmtTime, h, parseYmd, toast, whenText, ymd, mount } from './util.js';

let section = 'swipe';

function upcoming(ev) {
  return (ev.end_date || ev.date) >= ymd(new Date());
}

function swipeQueue() {
  const me = state.user?.uid;
  const until = ymd(addDays(new Date(), 21));
  const mine = new Set(state.votes.filter((v) => v.uid === me).map((v) => v.eventId));
  const partnerYes = new Set(state.votes.filter((v) => v.uid !== me && v.vote === 'yes').map((v) => v.eventId));
  const maxDrive = Math.max(30, state.settings.driveMin);
  return (state.data?.events || [])
    .filter((ev) => !mine.has(ev.id) && ev.status !== 'cancelled' && upcoming(ev) && ev.date <= until && !isHidden(ev)
      && !(state.settings.kidFriendly && ev.kid_friendly === false)
      && ev.venue?.drive_min !== undefined && ev.venue.drive_min <= maxDrive)
    .sort((a, b) => (partnerYes.has(b.id) - partnerYes.has(a.id)) || a.date.localeCompare(b.date))
    .map((ev) => ({ ev, partnerYes: partnerYes.has(ev.id) }));
}

function matches() {
  const byEvent = new Map();
  for (const v of state.votes) {
    if (!byEvent.has(v.eventId)) byEvent.set(v.eventId, []);
    byEvent.get(v.eventId).push(v);
  }
  const out = [];
  for (const [id, vs] of byEvent) {
    const yes = vs.filter((v) => v.vote === 'yes');
    const people = new Set(vs.map((v) => v.uid));
    const isMatch = backend.shared ? yes.length >= 2 && yes.length === people.size : yes.length >= 1;
    if (isMatch) out.push({ id, snap: yes[0].snap });
  }
  return out;
}

export function togetherBadge() {
  if (!state.user || !state.data) return 0;
  return swipeQueue().filter((x) => x.partnerYes).length;
}

// Compare a saved snapshot with today's data.
function check(id, snap) {
  const cur = state.byId?.get(id);
  if (!cur) {
    if ((snap.end_date || snap.date) < ymd(new Date())) return { past: true };
    return { warn: 'No longer listed. It may be cancelled or sold out, so check the link.' };
  }
  if (cur.status && cur.status !== 'scheduled') return { warn: `Marked ${cur.status}.`, ev: cur };
  if (snap.start && cur.start && snap.start !== cur.start) {
    const d = new Date(cur.start);
    return { warn: `Time changed: now ${fmtDay(d)}${cur.time_known ? ` at ${fmtTime(d)}` : ''}.`, ev: cur };
  }
  return { ev: cur };
}

function savedRow(id, snap, extra) {
  const c = check(id, snap);
  if (c.past) return null;
  const ev = c.ev;
  const body = ev ? card(ev) : h('article', { class: 'card' }, h('div', { class: 'body' }, h('h3', {}, snap.title), h('div', { class: 'where' }, `${fmtDay(parseYmd(snap.date))} · ${snap.venue}`), h('a', { href: snap.url, target: '_blank', rel: 'noopener' }, 'Open source ↗')));
  return h('div', { class: 'saved' }, c.warn && h('div', { class: 'alert' }, '⚠️ ', c.warn), extra, body);
}

export function renderTogether(root) {
  const head = h('header', { class: 'top' }, h('div', {}, h('h1', {}, 'Together'),
    h('div', { class: 'sub' }, state.user && backend.shared ? `Signed in as ${state.user.name}` : 'Pick things you both like')));
  if (firebaseOn && !state.user) {
    mount(root, head, signInForm(root));
    return;
  }
  const m = matches();
  const tabs = h('div', { class: 'chips' },
    [['swipe', 'Swipe'], ['matches', `Matches (${m.length})`], ['maybe', `Maybe list (${state.maybe.length})`]].map(([k, l]) =>
      h('button', { class: `chip${section === k ? ' on' : ''}`, onclick: () => { section = k; renderTogether(root); } }, l)));
  const notice = !firebaseOn && h('div', { class: 'banner' }, 'Logins aren’t set up yet, so swipes and the Maybe list are saved on this phone only.');
  let content;
  if (section === 'swipe') content = swipeView(root);
  else if (section === 'matches') {
    content = m.length ? h('div', { class: 'list' }, m.map((x) => savedRow(x.id, x.snap))) : h('div', { class: 'empty' }, h('p', {}, backend.shared ? 'No matches yet.' : 'No yeses yet.'), h('p', { class: 'sub' }, 'When you both swipe yes on something, it shows up here.'));
  } else {
    content = state.maybe.length
      ? h('div', { class: 'list' }, [...state.maybe].sort((a, b) => a.snap.date.localeCompare(b.snap.date)).map((x) => savedRow(x.eventId, x.snap, backend.shared && h('div', { class: 'sub small' }, `Added by ${x.addedByName}`))))
      : h('div', { class: 'empty' }, h('p', {}, 'The Maybe list is empty.'), h('p', { class: 'sub' }, 'Tap ☆ Maybe on any event to add it.'));
  }
  mount(root, head, notice || '', tabs, content);
}

function swipeView(root) {
  const q = swipeQueue();
  if (!q.length) return h('div', { class: 'empty' }, h('p', {}, 'You’re all caught up 🎉'), h('p', { class: 'sub' }, 'New events arrive every morning.'));
  const { ev, partnerYes } = q[0];
  const vote = async (v) => {
    const el = root.querySelector('.scard');
    if (el) el.style.transform = `translateX(${v === 'yes' ? 120 : -120}%) rotate(${v === 'yes' ? 12 : -12}deg)`;
    await new Promise((r) => setTimeout(r, 180));
    if (v === 'maybe') { await backend.toggleMaybe(ev); await backend.vote(ev, 'yes'); toast('Added to Maybe list'); }
    else await backend.vote(ev, v);
    renderTogether(root);
  };
  const cardEl = h('div', { class: 'scard' },
    h('div', { class: 'img', style: ev.image ? `background-image:url('${ev.image.replace(/'/g, '%27')}')` : '' }, ev.image ? '' : CAT_ICON[ev.category] || '✨'),
    h('div', { class: 'stamp yes' }, 'YES'), h('div', { class: 'stamp no' }, 'NOPE'),
    h('div', { class: 'info', onclick: () => openDetail(ev) },
      partnerYes && h('div', { class: 'badges' }, h('span', { class: 'badge new' }, `${otherName()} said yes`)),
      h('h3', {}, ev.title),
      h('div', { class: 'when' }, whenText(ev)),
      h('div', { class: 'where' }, ev.venue?.name || ''),
    ));
  attachDrag(cardEl, vote);
  return h('div', {},
    h('div', { class: 'swipe' }, cardEl),
    h('div', { class: 'swipebtns' },
      h('button', { onclick: () => vote('no'), 'aria-label': 'No' }, '👎'),
      h('button', { onclick: () => vote('maybe'), 'aria-label': 'Maybe' }, '☆'),
      h('button', { onclick: () => vote('yes'), 'aria-label': 'Yes' }, '👍')),
    h('p', { class: 'sub small', style: 'text-align:center' }, `${q.length} to go · swipe right for yes, left for no`));
}

function otherName() {
  const o = state.votes.find((v) => v.uid !== state.user?.uid);
  return o?.name || 'They';
}

function attachDrag(el, vote) {
  let x0 = null, dx = 0;
  el.addEventListener('pointerdown', (e) => { if (e.target.closest('.info')) return; x0 = e.clientX; el.setPointerCapture(e.pointerId); el.style.transition = 'none'; });
  el.addEventListener('pointermove', (e) => {
    if (x0 === null) return;
    dx = e.clientX - x0;
    el.style.transform = `translateX(${dx}px) rotate(${dx / 20}deg)`;
    el.querySelector('.stamp.yes').style.opacity = Math.max(0, dx / 100);
    el.querySelector('.stamp.no').style.opacity = Math.max(0, -dx / 100);
  });
  const end = () => {
    if (x0 === null) return;
    x0 = null;
    el.style.transition = '';
    if (dx > 90) vote('yes');
    else if (dx < -90) vote('no');
    else { el.style.transform = ''; el.querySelectorAll('.stamp').forEach((s) => { s.style.opacity = 0; }); }
    dx = 0;
  };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
}

function signInForm(root) {
  const email = h('input', { class: 'input', type: 'email', placeholder: 'Email', autocomplete: 'username' });
  const pw = h('input', { class: 'input', type: 'password', placeholder: 'Password', autocomplete: 'current-password' });
  const msg = h('p', { class: 'sub' });
  return h('div', { class: 'panel' },
    h('h3', {}, 'Sign in to share picks'),
    h('p', { class: 'sub' }, 'You each have your own login, so the app knows who said yes.'),
    h('div', { style: 'display:grid;gap:8px;margin:10px 0' }, email, pw),
    h('button', { class: 'btn primary', style: 'width:100%', onclick: async () => {
      msg.textContent = 'Signing in…';
      try { await backend.signIn(email.value.trim(), pw.value); renderTogether(root); } catch (e) { msg.textContent = 'That didn’t work. Check the email and password.'; }
    } }, 'Sign in'),
    h('p', {}, h('a', { href: '#', onclick: async (e) => { e.preventDefault(); if (!email.value) { msg.textContent = 'Type your email first.'; return; } await backend.resetPassword(email.value.trim()).catch(() => {}); msg.textContent = 'If that email has a login, a reset link is on its way.'; } }, 'Forgot password?')),
    msg);
}
