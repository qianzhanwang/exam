import { S, act, api, h, loading, math, numPad, post, readPhoto, say, show, toJpeg, useKeys } from './core.js';
import { picture } from './pics.js';

const pages = () => {
  const el = h('div');
  return { el, put: (...k) => { el.replaceChildren(...k.flat().filter(Boolean)); scrollTo({ top: 0 }); } };
};
const back = (t = '回首页') => h('a', { href: '#/', style: 'display:inline-block;padding:10px 0' }, t);
const STEP = ['圈问题', '找 1 份', '画图', '写等式', '倒推', '代回'];

export async function home() {
  show(loading());
  const d = await api('/home');
  S.box = d.box;
  const t = d.today;
  show(
    h('div.row.sp', {}, h('h1', {}, '数学训练本'), h('a.soft', { href: '#/p', style: 'padding:10px' }, '家长')),
    h('section.card.today', {},
      h('h2', { style: 'margin-top:0' }, t?.done ? '今天的练习做完了' : t ? '今天的练习，还差 ' + (t.n - t.did) + ' 题' : '今天的练习'),
      t ? h('div.bar', {}, h('i', { style: 'width:' + Math.round(t.did / t.n * 100) + '%' })) : h('p.soft', {}, '先做几道短题，再做一道应用题。没学过的会先给你看例题。做不完也没关系。'),
      act(t?.done ? '还想再练一组' : t ? '接着做' : '开始', async () => { const q = await post('/quiz', { kind: 'daily' }); location.hash = '#/quiz/' + q.id; }, 'go'),
      d.days ? h('p.soft', {}, '已经练了 ' + d.days + ' 天。') : null),
    h('h2', {}, '应用题六步'),
    h('p.soft', {}, '一次只练一步，不用算完整道题。'),
    h('div.steps', {}, d.steps.map(s => act([h('b', {}, s.step + '　' + STEP[s.step - 1]), h('small', {}, s.passed ? '过关' + (s.secs ? '，平均 ' + s.secs + ' 秒' : '') : s.tries ? '最近 ' + s.tries + ' 次对 ' + s.right + ' 次' : '还没练')],
      async () => { const q = await post('/quiz', { kind: 'drill', step: s.step }); location.hash = '#/quiz/' + q.id; }, s.passed ? 'on' : ''))),
    h('h2', {}, '公式快练'),
    h('div.card.row.sp', {}, h('div.grow', {}, '10 个公式，看到就选。'), h('button.go', { type: 'button', onclick: () => { location.hash = '#/cards'; } }, '开始快练')),
    d.learned.length ? [h('h2', {}, '我学会了'), h('div.tags', {}, d.learned.map(x => h('span.tag.g', {}, x)))] : null,
    d.growing.length ? [h('h2', {}, '正在学'), h('div.tags', {}, d.growing.map(x => h('span.tag', {}, x)))] : null,
  );
}

export async function quiz(id) {
  show(loading());
  let q = await api('/quiz/' + id);
  try { S.box = (await api('/home')).box; } catch { /* 显示方框即可 */ }
  const top = h('div.top'), box = pages();
  show(top, box.el);
  const next = async () => {
    useKeys(null);
    const it = q.items.find(x => !x.result);
    const did = q.items.filter(x => x.result).length;
    top.replaceChildren(h('div.row.sp', {}, back('先休息'), h('span', {}, it ? '第 ' + (did + 1) + ' 题，共 ' + q.items.length + ' 题' : '做完了')), h('div.bar', {}, h('i', { style: 'width:' + did / q.items.length * 100 + '%' })));
    if (!it) return finish(q, box);
    ({ short: shortQ, six: sixQ, drill: sixQ, paper: paperQ })[it.kind](q.id, it, box, async fresh => { q = fresh || await api('/quiz/' + id); next(); });
  };
  next();
}

function finish(q, box) {
  const n = r => q.items.filter(x => x.result === r).length, wrong = [...new Set(q.items.filter(x => x.result === 'wrong' && x.kind !== 'drill').map(x => x.name))];
  box.put(h('h1', {}, '这一组做完了'),
    h('p', {}, '自己做对 ' + n('ok') + ' 题' + (n('hint') ? '，看提示做对 ' + n('hint') + ' 题' : '') + '。'),
    n('sent') ? h('p', {}, '纸上的题已经交给家长。') : null,
    wrong.length ? h('div.card', {}, h('h3', {}, '下次还会练'), h('div.tags', {}, wrong.map(x => h('span.tag.y', {}, x)))) : h('p', {}, '这一组没有要重练的考点。'),
    h('button.go', { type: 'button', onclick: () => { location.hash = '#/'; } }, '回首页'));
}

const flagBtn = (qid, i, next) => h('details', { style: 'margin-top:28px' }, h('summary.soft', {}, '这题有问题'), h('p.soft', {}, '题目看不懂或者像是出错了，就跳过它。家长会看到，再决定这题算不算。'), act('跳过这题', async () => { await post('/quiz/' + qid + '/' + i + '/flag'); next(); }));

function shortQ(qid, it, box, next) {
  let hinted = false, t0 = Date.now(), quiz = null, tries = it.teach ? 1 : 0;
  const text = () => h('div.q' + (it.q.length > 46 ? '.long' : ''), {}, math(it.q));
  const ask = () => {
    const hint = h('div'), pad = it.opts ? null : numPad(send, '好了');
    if (pad) useKeys(pad);
    box.put(h('span.tag.b', {}, it.name), text(), it.lead && !tries ? say('b', '第一步：', ...math(it.lead), '。接着往下做。') : null,
      it.opts ? h('div.opts', {}, it.opts.map(o => act(math(o), () => send(o)))) : [pad, it.unit ? h('small', {}, '单位：' + it.unit) : null],
      hint, tries ? null : h('div', {}, act('看公式', b => { hinted = true; hint.replaceChildren(say('b', ...math(it.rule))); b.remove(); }, 'text')),
      flagBtn(qid, it.i, () => next()));
  };
  async function send(val) {
    const r = await post('/quiz/' + qid + '/' + it.i + '/answer', { val, hinted, secs: (Date.now() - t0) / 1000 });
    tries++;
    quiz = r.quiz;
    useKeys(null);
    if (r.ok) return box.put(h('span.tag.g', {}, tries > 1 ? '这次对了' : hinted ? '看公式后做对' : it.learn ? '跟着例题做对了' : '对'), text(), h('div.screen', {}, r.ans + (it.unit || '')), steps(r.sol), nextBtn(tries > 1 ? '待会儿再来一道同样的' : '下一题'));
    if (tries > 1) return box.put(h('span.tag.r', {}, '正确做法'), text(), steps(r.sol), h('p', {}, '答案：', h('b', {}, r.ans + (it.unit || ''))), r.need_parent ? say('y', '这个考点今天错了两次。把这一页给家长看，一起画一画。') : null, moreBtn(), nextBtn('看懂了，下一题'));
    teach(r.explain);
  }
  const nextBtn = t => h('div', { style: 'margin-top:14px' }, h('button.go', { type: 'button', onclick: () => next(quiz) }, t));
  const moreBtn = () => {
    const out = h('div');
    return h('div', {}, out, act('换个说法讲', async b => { b.textContent = '正在想，大约等半分钟…'; try { const r = await post('/quiz/' + qid + '/' + it.i + '/explain'); out.replaceChildren(...r.screens.map(x => say('b', ...math(x)))); b.remove(); } finally { b.textContent = '换个说法讲'; } }, 'text'));
  };
  function teach(list) {
    let k = 1;
    const paint = () => {
      const heads = ['先看哪里不对', '看个小例子', '回到原题'];
      box.put(h('span.tag.r', {}, '再想一想'), text(), list.slice(0, k).map((x, i) => h('div.pop', {}, h('h3', { style: 'margin-top:12px' }, heads[i]), say(i === 0 ? 'r' : 'b', ...math(x)))),
        k < list.length ? h('button.go', { type: 'button', onclick: () => { k++; paint(); } }, '接着看') : h('div.row', {}, h('button.go', { type: 'button', onclick: () => { t0 = Date.now(); ask(); } }, '再做一次')),
        k >= list.length ? moreBtn() : null);
    };
    paint();
  }
  function learn() {
    const e = it.learn;
    box.put(h('span.tag.b', {}, '先看例题：' + it.name), say('b', ...math(e.rule)), h('div.q' + (e.q.length > 46 ? '.long' : ''), {}, math(e.q)),
      e.opts ? h('p.soft', {}, e.opts.join('　　')) : null, steps(e.sol), h('p', {}, '答案：', h('b', {}, ...math(e.ans + (e.unit || '')))),
      h('button.go', { type: 'button', onclick: () => { t0 = Date.now(); ask(); } }, '看懂了，我来做一道'));
  }
  if (it.teach) teach(it.teach);
  else if (it.learn) learn();
  else ask();
}
const steps = sol => h('div.card', {}, sol.map((x, i) => h('p', {}, i + 1 + '. ', ...math(x))));

function sixQ(qid, it, box, next) {
  const seen = { pic: it.pic || null, eq: it.eq || '', expr: it.expr || '' };
  let pos = it.pos || [it.steps[0].step, 0], hinted = false, t0 = Date.now();
  const rail = () => (it.drill ? h('span.tag.b', {}, '只练第 ' + pos[0] + ' 步：' + it.steps[0].title) : h('div.rail', {}, [1, 2, 3, 4, 5, 6].map(n => ({ step: n })).map(s => h('span' + (s.step < pos[0] ? '.done' : s.step === pos[0] ? '.now' : ''), { 'aria-current': s.step === pos[0] ? 'step' : null }, s.step + ' ' + STEP[s.step - 1]))));
  const head = () => [rail(), h('div.q.long', {}, math(it.q)),
    seen.pic && pos[0] > 3 ? picture(seen.pic.m, { lock: true, value: seen.pic.v, small: true }).el : null,
    seen.eq && pos[0] > 4 ? h('p', {}, '等式：', h('b', { style: 'font-size:20px' }, ...math(seen.eq))) : null];

  function ask() {
    const m = it.steps.find(s => s.step === pos[0]).micros[pos[1]], msg = h('div', { role: 'status' }), hintBox = h('div');
    let input, read = null;
    const more = () => { const out = h('div'); return h('div', {}, out, act('换个说法讲', async b => { b.textContent = '正在想，大约等半分钟…'; try { const x = await post('/quiz/' + qid + '/' + it.i + '/explain'); out.replaceChildren(...x.screens.map(t => say('b', ...math(t)))); b.remove(); } finally { b.textContent = '换个说法讲'; } }, 'text')); };
    const send = async val => {
      const r = await post('/quiz/' + qid + '/' + it.i + '/step', { step: pos[0], micro: pos[1], val, hinted, secs: (Date.now() - t0) / 1000 });
      if (m.k === 'pic' && (r.ok || r.solution)) seen.pic = { m, v: r.ok ? val : r.solution };
      if (m.k === 'tiles' && (r.ok || r.solution)) seen.eq = r.ok ? val : r.solution;
      if (m.k === 'expr' && (r.ok || r.solution)) seen.expr = r.ok ? val : r.solution;
      const go = () => { if (r.finished) return done(r); if (r.pos[0] !== pos[0]) hinted = false; pos = r.pos; t0 = Date.now(); ask(); };
      if (r.ok) {
        if (m.k !== 'pic' && m.k !== 'tiles') return go();
        useKeys(null);
        return box.put(head(), m.k === 'pic' ? picture(m, { lock: true, value: val }).el : h('div.screen', {}, ...math(val)), say('g', '对。', ...math(r.msg)), h('button.go', { type: 'button', onclick: go }, '下一步'));
      }
      if (r.solution) {
        useKeys(null);
        return box.put(head(), h('h3', {}, ...math(m.q)), say('r', ...math(r.msg)), h('p', {}, '应该这样：'),
          m.k === 'pic' ? picture(m, { lock: true, value: r.solution }).el : h('div.screen', {}, ...math(String(r.solution))),
          say('b', '看个小例子：', ...math(r.small)), more(), h('button.go', { type: 'button', onclick: go }, '看懂了，接着做'));
      }
      msg.replaceChildren(say('r', ...math(r.msg), ' 再试一次。'));
      msg.scrollIntoView({ block: 'nearest' });
    };
    useKeys(null);
    if (m.k === 'choice') input = h('div.opts', {}, m.opts.map(o => act(math(o), () => send(o))));
    else if (m.k === 'input') { input = numPad(send); useKeys(input); }
    else if (m.k === 'pic') { read = picture(m); input = h('div', {}, read.el, act('画好了', () => send(read.value()), 'go')); }
    else input = tilePad(m.chips, send, m.k === 'expr');
    box.put(head(), !it.drill && it.stage >= 3 && pos[0] === 4 ? say('b', '先在草稿纸上圈问题、画图，再回来写等式。') : null,
      h('h3', { style: 'margin-top:16px;font-size:19px' }, ...(m.after ? math(seen.expr + ' ＝ ？') : math(m.q))), input, msg, hintBox,
      act('看提示', async b => { const r = await api('/quiz/' + qid + '/' + it.i + '/hint/' + pos[0]); hinted = true; hintBox.replaceChildren(say('b', ...math(r.hint))); b.remove(); }, 'text'),
      flagBtn(qid, it.i, () => next()));
  }
  function done(r) {
    const t = { ok: '自己做对了', hint: '看提示做对了', wrong: '这道还要再练' }[r.result];
    if (it.drill) return next();
    box.put(h('span.tag.' + { ok: 'g', hint: 'b', wrong: 'y' }[r.result], {}, t), h('div.q.long', {}, math(it.q)),
      seen.pic ? picture(seen.pic.m, { lock: true, value: seen.pic.v, small: true }).el : null, steps(r.sol), h('p', {}, '答案：', h('b', {}, r.ans + ' ' + r.unit)),
      r.stuck ? say('y', '这次卡在第 ' + r.stuck + ' 步：' + STEP[r.stuck - 1] + '。') : null, r.need_parent ? say('y', '这种题今天错了两次。请家长陪你画一次图。') : null,
      h('button.go', { type: 'button', onclick: () => next() }, '下一题'));
  }
  function learn() {
    const e = it.example;
    box.put(h('span.tag.b', {}, '先看例题：' + it.name), h('div.q.long', {}, math(e.q)),
      e.steps.map((s, i) => h('div.card', {}, h('h3', {}, i + 1 + '. ' + s.title), i === 2 ? picture(e.pic.m, { lock: true, value: e.pic.v, small: true }).el : null, s.lines.map(x => h('p', {}, ...math(x))))),
      h('button.go', { type: 'button', onclick: () => { t0 = Date.now(); ask(); scrollTo({ top: 0 }); } }, '看懂了，我来做一道'));
  }
  if (it.example) learn();
  else ask();
}

function tilePad(chips, send, plain) {
  const list = [], out = h('div.screen', { 'aria-label': plain ? '你写的算式' : '你写的等式' });
  const paint = () => { out.replaceChildren(...math(list.join(' ')).filter(x => x !== '')); ok.disabled = !list.length; };
  const put = k => { if (k === '⌫') list.pop(); else if (list.length < 24) list.push(k); paint(); };
  const ok = act('写好了', () => send(list.join(' ')), 'go');
  const key = (k, c = '') => h('button', { type: 'button', class: c, 'aria-label': k === '⌫' ? '删一个' : k === '□' ? '不知道的数' : k, onclick: () => put(k) }, ...math(k).filter(x => x !== ''));
  const el = h('div', {}, out, h('div.pad.eq', {}, chips.map(k => key(k, 'num')), (plain ? ['＋', '−', '×', '÷', '(', ')', '⌫'] : ['＋', '−', '×', '÷', '＝', '(', ')', '⌫']).map(k => key(k))), h('div', { style: 'margin-top:10px' }, ok));
  paint();
  return el;
}

function paperQ(qid, it, box, next) {
  const view = h('div.thumbs');
  const file = h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true });
  let p = null;
  const send = act('交给家长', async b => { b.textContent = '正在传…'; try { await api('/quiz/' + qid + '/' + it.i + '/photo', { raw: await toJpeg(p) }); next(); } finally { b.textContent = '交给家长'; } }, 'go');
  send.hidden = true;
  file.addEventListener('change', async () => {
    if (!file.files[0]) return;
    try { p = await readPhoto(file.files[0]); const { drawPhoto } = await import('./core.js'); view.replaceChildren(h('figure', {}, drawPhoto(p, 600))); send.hidden = false; pickBtn.textContent = '重拍'; } catch (e) { view.replaceChildren(say('r', e.message)); }
    file.value = '';
  });
  const pickBtn = h('button', { type: 'button', onclick: () => file.click() }, '拍照');
  box.put(h('span.tag.b', {}, '拿出纸和笔'), h('div.q', {}, math(it.q)),
    h('div.card', {}, h('p', {}, '在纸上做这一题：'), h('ol', {}, ['圈出问题', '画图，把数字标上去', '写等式，再倒推', '把答案代回去查一遍，写上单位'].map(x => h('li', {}, x)))),
    h('p.soft', {}, '做完拍一张。照片里不要拍到姓名和学校。'), view, h('div.row', {}, pickBtn, send, file), act('今天先不做', async () => { await post('/quiz/' + qid + '/' + it.i + '/skip'); next(); }, 'text'));
}

export async function cards() {
  show(loading());
  const list = await api('/cards'), n = list.length, box = pages(), top = h('div.top');
  show(top, box.el);
  let right = 0, did = 0, secs = 0;
  const next = () => {
    const c = list.shift();
    top.replaceChildren(h('div.row.sp', {}, back('先休息'), h('span', {}, c ? '还有 ' + (list.length + 1) + ' 张' : '做完了')));
    if (!c) return box.put(h('h1', {}, n + ' 个公式都过了一遍'), h('p', {}, '第一次就选对 ' + right + ' 个，平均每个 ' + (secs / n).toFixed(1) + ' 秒。'), h('div.row', {}, h('button.go', { type: 'button', onclick: cards }, '再来 10 个'), back()));
    const t0 = Date.now();
    box.put(h('span.tag.b', {}, c.name), h('div.q', {}, math(c.q)), h('div.opts', {}, c.opts.map(o => act(math(o), async () => {
      const ok = o === c.ans, t = (Date.now() - t0) / 1000;
      if (!c.again) { did++; right += ok; secs += t; }
      await post('/cards', { item: c.item, ok, secs: t });
      if (ok) { box.put(h('span.tag.g', {}, '对'), h('div.q', {}, math(c.q)), h('div.screen', {}, ...math(c.ans))); setTimeout(() => box.el.isConnected && next(), 700); return; }
      list.push({ ...c, again: true, opts: [...c.opts].reverse() });
      box.put(h('span.tag.r', {}, '记一记'), h('div.q', {}, math(c.q)), h('div.screen', {}, ...math(c.ans)), say('b', ...math(c.rule)), h('p', {}, '例子：', ...math(c.small)), h('button.go', { type: 'button', onclick: next }, '记住了'));
    }))));
  };
  next();
}
