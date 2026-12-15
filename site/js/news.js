// "News" tab: local headlines from public news feeds, each linking to the full story.
import { state } from './store.js';
import { h, timeAgo, mount } from './util.js';

let source = 'all';

export function renderNews(root) {
  const items = state.news?.items || [];
  const sources = [...new Set(items.map((i) => i.source))];
  const shown = items.filter((i) => source === 'all' || i.source === source);
  mount(root,
    h('header', { class: 'top' }, h('div', {},
      h('div', { class: 'eyebrow' }, state.news?.generated_at ? `Last 2 days · updated ${timeAgo(state.news.generated_at)}` : 'Northern Ireland'),
      h('h1', {}, 'Local news'))),
    h('div', { class: 'dates' },
      h('button', { class: source === 'all' ? 'on' : '', onclick: () => { source = 'all'; renderNews(root); } }, 'All'),
      sources.map((s) => h('button', { class: source === s ? 'on' : '', onclick: () => { source = s; renderNews(root); } }, s))),
    shown.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'No headlines yet')),
    shown.map((i) => h('a', { class: 'news-item', href: i.url, target: '_blank', rel: 'noopener' },
      h('div', { class: 'nsrc' }, i.source, i.published ? ` · ${timeAgo(i.published)}` : ''),
      h('h3', {}, i.title),
      i.teaser && h('p', {}, i.teaser))),
  );
}
