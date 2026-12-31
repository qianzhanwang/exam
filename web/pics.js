/** 六步里的“画图”：点格子选份数，点数字再点图上的虚线框贴上去。 */
import { h } from './core.js';

const NS = 'http://www.w3.org/2000/svg';
function s(tag, a = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(a)) if (v != null) k.startsWith('on') ? el.addEventListener(k.slice(2), v) : el.setAttribute(k, v);
  el.append(...kids.flat().filter(x => x != null));
  return el;
}
const T = (x, y, t, anchor = 'middle') => s('text', { x, y, 'text-anchor': anchor }, t);
const R = (x, y, w, hh, c = 'cell') => s('rect', { x, y, width: w, height: hh, class: c });
const L = (x1, y1, x2, y2, c = 'ln') => s('line', { x1, y1, x2, y2, class: c });
const brace = (x1, x2, y) => [L(x1, y, x2, y), L(x1, y - 5, x1, y + 5), L(x2, y - 5, x2, y + 5)];
const press = fn => ({ onclick: fn, onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fn(); } }, tabindex: 0, role: 'button' });

const NAMES = { unit: '1 份的数', tail: '多或少的数', total: '总数', known: '知道的一块', unknown: '不知道的一块', avg: '平均数', h: '高', s: '斜边', t: '上面的边', b: '下面的边', e: '增加的长', x: '增加的面积', l: '左边一段', r: '右边一段' };

/** m 小问，lock 为真时只展示。返回 { el, value, set } */
export function picture(m, { lock = false, value = null, small = false } = {}) {
  const v = value ? JSON.parse(JSON.stringify(value)) : { labels: {} };
  if (!value) {
    if (m.shape === 'bar') Object.assign(v, { n: 1, tail: 'none' });
    if (m.shape === 'days') v.n = 1;
    if (['trap', 'rect', 'road'].includes(m.shape)) v.edges = [];
  }
  let pick = null;
  const stage = h('div.draw' + (small ? '.small' : '')), ctl = h('div.row'), chips = h('div.chips');
  const el = h('div', {}, stage, lock ? null : ctl, lock ? null : chips);

  const slot = (k, x, y, w = 62) => {
    const t = v.labels[k], ph = NAMES[k] || (/^d\d$/.test(k) ? '第 ' + k[1] + ' 天' : k);
    if (lock) return t ? s('g', { class: 'slot full' }, R(x - w / 2, y - 14, w, 28, 'bg'), s('text', { x, y: y + 5 }, t)) : null;
    const g = s('g', { class: 'slot' + (t ? ' full' : ''), 'aria-label': ph + (t ? '：' + t : '，还没贴'), ...press(() => {
      if (pick != null) { v.labels[k] = pick; pick = null; } else delete v.labels[k];
      draw();
    }) }, s('rect', { x: x - w / 2, y: y - 15, width: w, height: 30, rx: 5, class: 'bg' }), s('text', { x, y: y + 5 }, t || ''), s('rect', { x: x - w / 2 - 4, y: y - 23, width: w + 8, height: 46, class: 'pad-hit' }));
    return g;
  };
  const edge = (k, name, ...p) => {
    const on = v.edges.includes(k);
    return [s('polyline', { points: p.join(' '), class: 'edge' + (on ? ' on' : '') }), lock ? null : s('polyline', { points: p.join(' '), class: 'hit', 'aria-label': name + (on ? '，已选' : ''), ...press(() => {
      v.edges = on ? v.edges.filter(x => x !== k) : [...v.edges, k];
      draw();
    }) })];
  };
  const point = (k, x, y, dx, dy) => {
    const on = v.edges.includes(k);
    return s('g', lock ? {} : { style: 'cursor:pointer', 'aria-label': k + (on ? '，装灯' : ''), ...press(() => { v.edges = on ? v.edges.filter(e => e !== k) : [...v.edges, k]; draw(); }) },
      s('circle', { cx: x, cy: y, r: 22, fill: 'transparent' }), s('circle', { cx: x, cy: y, r: 9, fill: on ? '#b9401a' : '#fff', stroke: '#1c2733', 'stroke-width': 2 }), T(x + dx, y + dy, k));
  };

  const SHAPES = {
    bar() {
      const n = v.n, w = Math.min(64, 236 / (n + (v.tail === 'more' ? .7 : 0))), x0 = 74, e = x0 + n * w;
      const cells = Array.from({ length: n }, (_, i) => (v.tail === 'less' && i === n - 1 ? [R(x0 + i * w, 84, w * .4, 34), R(x0 + (i + .4) * w, 84, w * .6, 34, 'less')] : R(x0 + i * w, 84, w, 34)));
      const end = v.tail === 'more' ? e + w * .7 : v.tail === 'less' ? e - w * .6 : e;
      return [[360, 186], T(66, 37, m.a, 'end'), R(x0, 14, w, 34), slot('unit', x0 + w + 44, 31), T(66, 106, m.b, 'end'), cells,
        v.tail === 'more' ? R(e, 84, w * .7, 34, 'more') : null, v.tail !== 'none' ? [slot('tail', Math.min(e - (v.tail === 'less' ? w * .3 : -w * .35), 326), 64, 56)] : null,
        brace(x0, end, 130), slot('total', (x0 + end) / 2, 158, 76)];
    },
    split: () => [[360, 160], R(20, 40, 190, 42), R(210, 40, 130, 42, 'more'), T(115, 28, m.a), T(275, 28, m.b), slot('known', 115, 61, 96), slot('unknown', 275, 61, 96), brace(20, 340, 98), slot('total', 180, 130, 86)],
    days() {
      const n = v.n, g = 340 / n, w = Math.min(84, g - 14), names = n === 3 ? ['周五', '周六', '周日'] : null;
      return [[360, 200], Array.from({ length: n }, (_, i) => { const x = 10 + g * i + g / 2; return [R(x - w / 2, 62, w, 108), slot('d' + (i + 1), x, 128, Math.min(w - 6, 74)), T(x, 190, names ? names[i] : '第 ' + (i + 1) + ' 天')]; }), L(6, 84, 354, 84, 'dash'), T(6, 40, '每天平均', 'start'), slot('avg', 116, 34, 76)];
    },
    trap: () => [[360, 190], L(70, 14, 70, 176, 'wall'), T(38, 100, '墙'), edge('wall', '靠墙的边', '78,30', '78,156'), edge('top', '上底', '78,30', '200,30'), edge('slant', '斜边', '200,30', '290,156'), edge('bottom', '下底', '78,156', '290,156'),
      L(110, 34, 110, 152, 'dash'), T(122, 76, '高', 'start'), slot('h', 146, 104, 56), slot('s', 296, 84, 56), T(296, 56, '斜边')],
    rect: () => [[360, 190], L(70, 14, 70, 176, 'wall'), T(38, 100, '墙'), edge('wall', '靠墙的边', '78,46', '78,144'), edge('top', '上面的边', '78,46', '270,46'), edge('side', '和墙平行的边', '270,46', '270,144'), edge('bottom', '下面的边', '78,144', '270,144'), slot('t', 174, 22, 60), slot('b', 174, 170, 60)],
    grow: () => [[360, 190], s('polygon', { points: '110,40 210,40 250,146 60,146', class: 'cell' }), s('polygon', { points: '210,40 300,40 250,146', class: 'more' }), slot('e', 255, 20, 60), T(155, 32, '上底'), slot('x', 254, 74, 56), slot('b', 155, 170, 70), T(155, 100, '原来的梯形')],
    road: () => [[360, 190], L(40, 40, 180, 140), L(180, 140, 330, 140), point('A', 40, 40, 0, -16), point('M', 180, 140, 0, 32), point('B', 330, 140, 0, 32), slot('l', 150, 76, 66), slot('r', 258, 116, 66)],
  };

  function draw() {
    const [[w, hh], ...kids] = SHAPES[m.shape]();
    stage.replaceChildren(s('svg', { viewBox: '0 0 ' + w + ' ' + hh, role: 'group', 'aria-label': '题目的图' }, kids.flat(4)));
    if (lock) return;
    const step = (label, lo, hi) => h('div.step-n', {}, label, h('button', { type: 'button', 'aria-label': '少一个', disabled: v.n <= lo, onclick: () => { v.n--; delete v.labels['d' + (v.n + 1)]; draw(); } }, '−'), h('b', {}, v.n), h('button', { type: 'button', 'aria-label': '多一个', disabled: v.n >= hi, onclick: () => { v.n++; draw(); } }, '＋'));
    if (m.shape === 'bar') {
      ctl.replaceChildren(step(m.b + '画几格：', 1, 8), h('div.row', {}, [['none', '正好'], ['more', '再多一块'], ['less', '少一块']].map(([k, t]) => h('button', { type: 'button', class: v.tail === k ? 'on' : '', 'aria-pressed': String(v.tail === k), onclick: () => { v.tail = k; if (k === 'none') delete v.labels.tail; draw(); } }, t))));
    } else if (m.shape === 'days') ctl.replaceChildren(step('画几天：', 1, 5));
    chips.replaceChildren(h('small', { style: 'width:100%' }, pick == null ? '先点一个数，再点图上的虚线框。点贴好的框可以拿掉。' : '现在点图上的虚线框，把 ' + pick + ' 贴上去。'),
      ...m.chips.map(c => h('button', { type: 'button', class: pick === c ? 'on' : '', 'aria-pressed': String(pick === c), onclick: () => { pick = pick === c ? null : c; draw(); } }, c)));
  }
  draw();
  return { el, value: () => v };
}
