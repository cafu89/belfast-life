// "News" tab: local headlines from public news feeds, each linking to the full story.
import { state } from './store.js';
import { h, timeAgo, mount } from './util.js';

let source = 'all';

export function renderNews(root) {
  const items = state.news?.items || [];
  const sources = [...new Set(items.map((i) => i.source))];
  const shown = items.filter((i) => source === 'all' || i.source === source);
  mount(root, 
    h('header', { class: 'top' }, h('div', {}, h('h1', {}, 'Local news'),
      h('div', { class: 'sub' }, state.news?.generated_at ? `Headlines from the last 2 days · updated ${timeAgo(state.news.generated_at)}` : 'No headlines yet'))),
    h('div', { class: 'chips scroll' },
      h('button', { class: `chip${source === 'all' ? ' on' : ''}`, onclick: () => { source = 'all'; renderNews(root); } }, 'All'),
      sources.map((s) => h('button', { class: `chip${source === s ? ' on' : ''}`, onclick: () => { source = s; renderNews(root); } }, s))),
    shown.length === 0 && h('div', { class: 'empty' }, h('p', {}, 'No headlines to show.')),
    shown.map((i) => h('a', { class: 'news-item', href: i.url, target: '_blank', rel: 'noopener' },
      h('div', { class: 'news-src' }, i.source, i.published ? h('span', { class: 'sub', style: 'text-transform:none;font-weight:400' }, ` · ${timeAgo(i.published)}`) : ''),
      h('h3', {}, i.title),
      i.teaser && h('p', {}, i.teaser))),
  );
}
