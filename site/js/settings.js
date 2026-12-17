// "Settings" tab: drive time, event lengths, follows, hidden things, look, sign-in, and source health.
import { backend, firebaseOn, lengthFor, saveSettings, state } from './store.js';
import { h, timeAgo, mount } from './util.js';

const MODES = [['auto', 'Automatic'], ['light', 'Light'], ['dark', 'Dark']];

export function renderSettings(root) {
  const s = state.settings;
  const meta = state.data?.meta || {};
  const cats = meta.categories || {};
  mount(root, 
    h('header', { class: 'top' }, h('div', {}, h('div', { class: 'eyebrow' }, 'Belfast Life'), h('h1', {}, 'Settings'))),

    h('section', { class: 'panel' },
      h('h3', {}, 'Account'),
      !firebaseOn ? h('p', { class: 'note' }, 'Logins aren’t set up yet. Together data stays on this phone.')
        : state.user ? h('div', { class: 'field' }, h('span', {}, `Signed in as ${state.user.email}`), h('button', { class: 'pill', onclick: async () => { await backend.signOut(); } }, 'Sign out'))
          : h('p', { class: 'note' }, 'Not signed in. Sign in on the Together tab.')),

    h('section', { class: 'panel' },
      h('h3', {}, 'Home and travel'),
      h('div', { class: 'field' }, h('span', {}, 'Home'), h('b', {}, meta.home?.postcode || 'BT6 0GA')),
      h('div', { class: 'field' }, h('span', {}, 'Default drive time'),
        h('select', { class: 'plain', onchange: (e) => { s.driveMin = e.target.value === 'any' ? 'any' : Number(e.target.value); saveSettings(); } },
          [15, 30, 45, 60, 'any'].map((m) => h('option', { value: m, selected: s.driveMin === m }, m === 'any' ? 'Any' : `${m} min`)))),
      h('div', { class: 'field' }, h('span', {}, 'Kid-friendly filter on by default'),
        h('input', { type: 'checkbox', checked: s.kidFriendly, onchange: (e) => { s.kidFriendly = e.target.checked; saveSettings(); } })),
      h('p', { class: 'note' }, 'Drive times are worked out from home once a day. Changing home needs a code change, so just ask.')),

    h('section', { class: 'panel' },
      h('h3', {}, 'Time spent at each kind of event'),
      h('p', { class: 'note' }, 'Used by “We have N hours” when a listing doesn’t give an end time.'),
      Object.entries(cats).filter(([k]) => k !== 'other').map(([k, label]) => h('div', { class: 'field' }, h('span', {}, label),
        h('span', { class: 'muted' }, h('input', { type: 'number', min: 0.5, max: 12, step: 0.5, value: lengthFor(k), onchange: (e) => {
          s.lengths = { ...(s.lengths || {}), [k]: Number(e.target.value) || meta.default_lengths?.[k] || 2 };
          saveSettings();
        } }), ' h')))),

    listPanel('Following', 'Highlighted and pinned to the top of the On sale tab.', [
      ['Artists', s.follows.artists, 'Add an artist'],
      ['Venues', s.follows.venues, 'Add a venue'],
    ], root),
    listPanel('Hidden', 'Never shown.', [
      ['Venues', s.hidden.venues, null],
      ['Categories', s.hidden.categories, null, (k) => cats[k] || k],
    ], root),

    h('section', { class: 'panel' },
      h('h3', {}, 'Appearance'),
      h('div', { class: 'seg', style: 'margin-top:12px' }, MODES.map(([k, l]) => h('button', {
        class: (localStorage.getItem('bl.mode') || 'auto') === k ? 'on' : '',
        onclick: () => { if (k === 'auto') { delete document.documentElement.dataset.mode; localStorage.removeItem('bl.mode'); } else { document.documentElement.dataset.mode = k; localStorage.setItem('bl.mode', k); } renderSettings(root); },
      }, l)))),

    sourcesPanel(),

    h('section', { class: 'panel' },
      h('h3', {}, 'Add to your home screen'),
      h('p', { class: 'note' }, 'iPhone: in Safari tap Share, then “Add to Home Screen”. Android: in Chrome tap ⋮, then “Add to Home screen” or “Install app”.')),
  );
}

function listPanel(title, help, groups, root) {
  return h('section', { class: 'panel' },
    h('h3', {}, title), h('p', { class: 'note' }, help),
    groups.map(([label, list, placeholder, fmt]) => {
      const input = placeholder && h('input', { class: 'input', placeholder, onkeydown: (e) => { if (e.key === 'Enter') add(); } });
      const add = () => { const v = input.value.trim(); if (v && !list.some((x) => x.toLowerCase() === v.toLowerCase())) { list.push(v); saveSettings(); renderSettings(root); } };
      return h('div', { style: 'margin:8px 0' },
        h('div', { class: 'note' }, label),
        list.length ? list.map((x) => h('span', { class: 'tag' }, fmt ? fmt(x) : x, h('button', { 'aria-label': `Remove ${x}`, onclick: () => { list.splice(list.indexOf(x), 1); saveSettings(); renderSettings(root); } }, '×'))) : h('div', { class: 'note' }, 'None'),
        input && h('div', { style: 'display:flex;gap:6px;margin-top:6px' }, input, h('button', { class: 'pill', onclick: add }, 'Add')));
    }));
}

function sourcesPanel() {
  const st = state.status;
  if (!st) return h('section', { class: 'panel' }, h('h3', {}, 'Sources'), h('p', { class: 'note' }, 'No source report yet.'));
  return h('section', { class: 'panel' },
    h('h3', {}, 'Sources'),
    h('p', { class: 'note' }, `Last refresh ${timeAgo(st.generated_at)}. ${state.data?.meta?.count ?? 0} events after merging duplicates.`),
    st.sources.map((x) => h('div', { class: 'src' },
      h('span', {}, x.name),
      h('span', { class: x.ok && !x.warning ? 'ok' : 'bad' }, x.ok ? `${x.count} events${x.warning ? ` · ${x.warning}` : ''}` : (x.stale ? `not updated today · showing last good ${x.count} events` : 'failed')))),
    st.news_feeds && h('div', { class: 'note', style: 'margin-top:10px' }, 'News feeds'),
    (st.news_feeds || []).map((x) => h('div', { class: 'src' }, h('span', {}, x.name), h('span', { class: x.ok ? 'ok' : 'bad' }, x.ok ? `${x.count} headlines` : 'failed'))),
    st.suggestions?.length > 0 && h('div', {},
      h('div', { class: 'note', style: 'margin-top:12px' }, 'Suggested new sources'),
      h('p', { class: 'note' }, 'Venues that keep coming up on the big listing sites but that we don’t read directly. Ask Claude to add any you like.'),
      st.suggestions.map((x) => h('div', { class: 'src' }, h('span', {}, `${x.venue}${x.town ? `, ${x.town}` : ''}`), h('span', { class: 'note' }, `${x.events} events`)))),
  );
}
