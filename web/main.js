import { act, h, loading, say, show, useKeys } from './core.js';
import * as kid from './kid.js';
import { parent } from './parent.js';

async function route() {
  useKeys(null);
  const p = location.hash.replace(/^#\/?/, '').split('/');
  try {
    if (p[0] === 'quiz' && /^\d+$/.test(p[1])) await kid.quiz(p[1]);
    else if (p[0] === 'cards') await kid.cards();
    else if (p[0] === 'p') await parent(p.slice(1));
    else await kid.home();
  } catch (e) {
    show(h('h1', {}, '没有打开'), say('r', e.message), act('再试一次', route, 'go'), h('p', {}, h('a', { href: '#/' }, '回首页')));
  }
  scrollTo({ top: 0 });
}
addEventListener('hashchange', route);
show(loading());
route();
