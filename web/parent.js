import { S, act, api, drawPhoto, h, loading, math, post, readPhoto, say, show, app, toJpeg } from './core.js';

const LEVELS = ['不会', '有提示会', '自己会', '隔天会', '混卷会'], LV = ['r', 'y', 'b', 'g', 'g'];
const STEPS = ['圈问题', '找 1 份或总数', '画图', '写等式', '倒推', '代回'];
const CAUSE = { method: '方法或概念错', copy: '抄错数', unfinished: '没算完', pending: '空着，待查', unknown: '看不出原因', none: '没有错' };
const TABS = [['', '概览'], ['papers', '考卷'], ['lib', '错题库'], ['work', '批改'], ['mini', '小卷'], ['log', '记录'], ['set', '设置']];
const lvTag = l => (l == null ? h('span.tag', {}, '没考过') : h('span.tag.' + LV[l], {}, LEVELS[l]));
const go = x => { location.hash = '#/p' + (x ? '/' + x : ''); };
const reload = () => dispatchEvent(new HashChangeEvent('hashchange'));
const sel = (opts, value, on, label) => h('select', { 'aria-label': label, onchange: e => on(e.target.value) }, opts.map(([v, t]) => h('option', { value: v, selected: String(v) === String(value) }, t)));

export async function parent(p) {
  show(loading());
  const a = await api('/auth');
  if (!a.ok) return login(a.set);
  const page = { '': overview, papers, paper, lib, work, mini, minip, log, set }[p[0] || ''] || overview;
  const body = await page(p[1]);
  const cur = { paper: 'papers', minip: 'mini' }[p[0]] || p[0] || '';
  show(h('div.row.sp.noprint', {}, h('h1', {}, '家长'), h('a', { href: '#/', style: 'padding:10px' }, '回到孩子的页面')),
    h('nav.noprint', {}, TABS.map(([k, t]) => h('a', { href: '#/p' + (k ? '/' + k : ''), class: k === cur ? 'on' : '', 'aria-current': k === cur ? 'page' : null }, t))), ...[body].flat());
  app.className = 'wide';
}

function login(isSet) {
  const i = h('input', { type: 'password', inputMode: 'numeric', autocomplete: 'off', maxLength: 8, id: 'pin' });
  const b = act(isSet ? '进入' : '设好了', async () => { await post('/auth', { pin: i.value }); reload(); }, 'go');
  i.addEventListener('keydown', e => e.key === 'Enter' && b.click());
  show(h('p', {}, h('a', { href: '#/' }, '回首页')), h('h1', {}, isSet ? '输入家长密码' : '设一个家长密码'), h('p.soft', {}, isSet ? '错题库、批改和考卷都在里面。' : '4 到 8 位数字。以后进家长页面都要用它，请记好。'), h('div.row', {}, i, b));
  i.focus();
}

async function overview() {
  const d = await api('/parent'), top = d.items.filter(x => x.priority > 0).slice(0, 8), reading = d.school.filter(x => x.status !== 'done'), m = d.mini.filter(x => x.status === 'done').slice(0, 6).reverse();
  return [
    !d.key ? say('r', '还没有设置 DeepSeek Key。练习可以正常用，录考卷、自动批改和换说法讲解暂时用不了。') : null,
    d.todo.length ? h('div.card.row.sp', {}, h('b', {}, '有 ' + d.todo.length + ' 道题等你看：纸笔题要批改，孩子说有问题的要判断'), h('button.go', { type: 'button', onclick: () => go('work') }, '去看看')) : null,
    reading.length ? h('div.card.row.sp', {}, h('b', {}, '有 ' + reading.length + ' 份考卷还没入库'), h('button.go', { type: 'button', onclick: () => go('papers') }, '去看看')) : null,
    d.focus.length ? [h('h2', {}, '这几天主攻'), h('div.tags', {}, d.focus.map(x => h('span.tag.b', {}, x))), h('p.soft', {}, '每个最多连练 4 天，然后换下一个，过 10 天再回来。每天还会复习 1 题、轮到 1 个很久没练的。')] : null,
    d.week.length ? [h('h2', {}, '最近几次练习'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['日子', '用时', '做了几题', '自己做对', '纸笔题'].map(x => h('th', {}, x)))), h('tbody', {}, d.week.map(w => h('tr', {}, h('td', {}, w.day.slice(5)), h('td.nw', {}, w.mins ? w.mins + ' 分钟' : '不到 1 分钟'), h('td', {}, w.n), h('td', {}, w.ok), h('td', {}, w.paper || '没安排')))))), h('p.soft', {}, '用时只算屏幕上的。经常超过 20 分钟，就告诉他做到一半可以停。')] : null,
    h('h2', {}, '最该补的'), top.length ? libTable(top) : h('p', {}, '目前没有要补的考点。'),
    h('p.soft', {}, '优先分由丢分、掌握级别和难易算出，越高越先轮到。'),
    h('h2', {}, '应用题六步'),
    h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['步骤', '最近 8 次', '情况'].map(x => h('th', {}, x)))), h('tbody', {}, d.steps.map(s => h('tr', {}, h('td', {}, s.step + ' ' + s.name), h('td', {}, s.tries ? '做 ' + s.tries + ' 次，对 ' + s.right + ' 次' : '还没练'), h('td', {}, s.passed ? h('span.tag.g', {}, '过关，平均 ' + s.secs + ' 秒') : '还在练')))))),
    h('p.soft', {}, '过关标准：最近 8 次对 7 次，至少 3 种题型，而且不是同一天做的。'),
    h('h2', {}, '每种应用题练到哪里'), h('div.scroll', {}, h('table', {}, h('tbody', {}, d.stages.map(x => h('tr', {}, h('td', {}, x.name), h('td', {}, ['还没学，第一次先看例题', '带着他做六步', '倒推要自己写算式，另加纸笔题', '屏幕上只写等式和倒推，其他在纸上做'][x.s])))))),
    m.length ? [h('h2', {}, '小卷和整卷'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['卷子', '结果', '没练过的新题', '空着', '用时'].map(x => h('th', {}, x)))), h('tbody', {}, m.map(x => h('tr', {}, h('td', {}, x.title), h('td.nw', {}, result(x)), h('td', {}, x.new[1] ? '对 ' + x.new[0] + ' / ' + x.new[1] : '—'), h('td', {}, x.blank + ' 题'), h('td', {}, x.used ? x.used + ' 分钟' : '—')))))), h('p.soft', {}, '有没有真的进步，看卷子，不看屏幕上的级别。')] : null,
  ];
}

const result = x => (x.full ? x.score + ' 分' : '对 ' + x.right + ' / ' + x.n);

const libTable = rows => h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '考点'), h('th', {}, '级别'), h('th.n', {}, '优先分'), h('th.n', {}, '考卷丢分'), h('th.n', {}, '练习错次'), h('th', {}, '下次复习'))),
  h('tbody', {}, rows.map(x => h('tr', {}, h('td', {}, h('b', {}, x.name), h('br'), h('small', {}, x.unit)), h('td', {}, lvTag(x.level)), h('td.n', {}, h('b', {}, x.priority)), h('td.n', {}, x.lost || '—'), h('td.n', {}, x.wrongs || '—'), h('td.nw', {}, x.due ? x.due.slice(5) : '—'))))));

async function lib() {
  const d = await api('/parent'), box = h('div');
  const paint = k => { box.replaceChildren(libTable(d.items.filter(x => k === 'all' || (k === 'todo' ? x.priority > 0 : x.kind === k)))); };
  paint('todo');
  return [h('div.row', {}, h('label.f', {}, '看哪些', sel([['todo', '要练的'], ['point', '考点'], ['type', '应用题题型'], ['habit', '做题习惯'], ['all', '全部']], 'todo', paint, '看哪些'))), box];
}

function photoPicker(label, onSend) {
  const list = [], view = h('div.thumbs'), file = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true });
  const paint = () => {
    view.replaceChildren(...list.map((p, i) => h('figure', {}, drawPhoto(p, 340), h('div.row', {}, h('button.text', { type: 'button', onclick: () => { p.turn = (p.turn + 1) % 4; paint(); } }, '转一下'), h('button.text.danger', { type: 'button', onclick: () => { list.splice(i, 1); paint(); } }, '去掉')))));
    send.hidden = !list.length;
  };
  const err = h('div');
  file.addEventListener('change', async () => { err.replaceChildren(); for (const f of [...file.files].slice(0, 6 - list.length)) { try { list.push(await readPhoto(f)); } catch (e) { err.replaceChildren(say('r', e.message)); } } file.value = ''; paint(); });
  const send = act(label, async b => {
    const names = [];
    for (const [i, p] of list.entries()) { b.textContent = '正在传第 ' + (i + 1) + ' 张…'; names.push((await api('/parent/photo', { raw: await toJpeg(p) })).name); }
    b.textContent = label;
    await onSend(names);
  }, 'go');
  send.hidden = true;
  return h('div', {}, err, view, h('div.row', { style: 'margin-top:10px' }, h('button', { type: 'button', onclick: () => file.click() }, '选照片或拍照'), send, file));
}

async function papers() {
  const d = await api('/parent');
  if (d.school.some(x => x.status === 'reading')) setTimeout(() => location.hash === '#/p/papers' && reload(), 6000);
  return [h('h2', {}, '录一张考卷'), h('div.card', {}, h('p', {}, '一面拍一张，字要朝上，最好在订正前拍。纸压平，不要反光，不要拍到姓名和学校。一次最多 6 张。'), photoPicker('开始识读', async images => { await post('/parent/school', { images }); reload(); })),
    h('h2', {}, '已经录的考卷'), d.school.length ? d.school.map(x => h('div.card.row.sp', {}, h('div.grow', {}, h('b', {}, x.title), h('br'),
      x.status === 'reading' ? h('small', {}, '正在识读，一般要 2 到 4 分钟，可以先去做别的。') : x.status === 'error' ? h('small.danger', {}, x.error) : h('small', {}, x.day + '　' + x.n + ' 题　得 ' + x.got + ' / ' + x.full)),
      x.status === 'done' ? h('span.tag.g', {}, '已入库') : x.status === 'draft' ? h('span.tag.y', {}, '等你核对') : null,
      x.status === 'error' ? act('重试', async () => { await post('/parent/school/' + x.id + '/retry'); reload(); }) : null,
      ['done', 'draft'].includes(x.status) ? h('button', { type: 'button', onclick: () => go('paper/' + x.id) }, x.status === 'draft' ? '去核对' : '打开') : null,
      x.status !== 'reading' ? delBtn(x) : null)) : h('p', {}, '还没有录过考卷。')];
}
const delBtn = x => act('删除', async () => { if (!confirm('删除“' + x.title + '”？它带来的错题记录会一起撤掉。')) return; await api('/parent/paper/' + x.id, { method: 'DELETE' }); reload(); }, 'text danger');

async function paper(id) {
  const p = await api('/parent/school/' + id), qs = p.data.questions, imgs = p.data.images;
  let actual = p.actual ?? '', title = p.title, only = false;
  const sum = h('div'), list = h('div'), view = h('div.pic');
  const items = [['', '请选考点'], ...p.items.map(x => [x.code, x.name + '（' + x.unit + '）'])];
  const calc = () => {
    const f = qs.reduce((a, q) => a + q.full, 0), g = qs.reduce((a, q) => a + q.got, 0), a = parseFloat(actual);
    const r = x => Math.round(x * 10) / 10;
    sum.replaceChildren(h('p', {}, '满分合计 ', h('b', {}, r(f)), '，得分合计 ', h('b', {}, r(g)), '。'), Number.isNaN(a) ? h('small', {}, '填上老师给的总分，可以查出认错的勾叉。有些大题只写了总分，每小题的满分也请对一下。') : Math.abs(a - g) < .05 ? say('g', '和老师给的总分一致。') : say('y', '和老师给的总分差 ' + r(Math.abs(a - g)) + ' 分。请检查红叉和每题得分，应用题旁边的小红叉最容易认错。'));
  };
  const area = (q, k, label) => h('label.f', {}, label, h('textarea', { value: q[k], rows: Math.min(6, 1 + Math.floor(String(q[k]).length / 26) + (String(q[k]).match(/\n/g) || []).length), oninput: e => { q[k] = e.target.value; } }));
  const card = q => {
    const c = h('section.card.qedit');
    const paint = () => {
      const bad = q.got < q.full;
      c.className = 'card qedit' + (bad ? ' bad' : '') + (q.unsure.length ? ' check' : '');
      const n = (k, label) => h('label.f', {}, label, h('input', { type: 'number', min: 0, max: 100, step: .5, value: q[k], onchange: e => { q[k] = Math.max(0, parseFloat(e.target.value) || 0); if (q.got > q.full) q.got = q.full; if (q.got < q.full && q.cause === 'none') q.cause = 'unknown'; if (q.got >= q.full) q.cause = 'none'; paint(); calc(); } }));
      c.replaceChildren(...[h('div.row.sp', {}, h('b', {}, q.no || '没有题号'), h('div.row', {}, h('button', { type: 'button', class: bad ? '' : 'on', onclick: () => { q.got = q.full; q.cause = 'none'; q.step = 0; paint(); calc(); } }, '做对'), h('button', { type: 'button', class: bad ? 'on' : '', onclick: () => { if (!bad) { q.got = 0; q.cause = q.student ? 'unknown' : 'pending'; } paint(); calc(); } }, '丢分'))),
        q.unsure.length ? say('y', h('b', {}, '请看原图核对：'), ...q.unsure.map(u => h('div', {}, u)), h('button.text', { type: 'button', onclick: () => { q.unsure = []; paint(); } }, '核对过了')) : null,
        area(q, 'text', '题目'), h('div.g3', {}, area(q, 'student', '第一次写的'), area(q, 'fix', '订正'), area(q, 'answer', '正确答案')),
        q.fix && q.fix_ok === false ? say('r', '订正可能还是错的，请看一看。') : null,
        h('div.g3', { style: 'margin-top:8px' }, n('got', '得分'), n('full', '满分'), h('label.f', {}, '考点', sel(items, q.item, v => { q.item = v; paint(); }, '考点'))),
        bad ? h('div.g3', { style: 'margin-top:8px' }, h('label.f', {}, '错因', sel(Object.entries(CAUSE).filter(x => x[0] !== 'none'), q.cause, v => { q.cause = v; }, '错因')), q.item[0] === 'T' ? h('label.f', {}, '卡在哪一步', sel([[0, '不知道'], ...STEPS.map((s, i) => [i + 1, i + 1 + ' ' + s])], q.step, v => { q.step = +v; }, '卡在哪一步')) : null, area(q, 'note', '说明')) : null,
        act('删掉这一题', () => { if (confirm('删掉这一题？')) { qs.splice(qs.indexOf(q), 1); paintAll(); } }, 'text danger')].filter(Boolean));
    };
    paint();
    return c;
  };
  const paintAll = () => { const s = only ? qs.filter(q => q.unsure.length || q.got < q.full) : qs; list.replaceChildren(...s.map(card)); calc(); };
  const add = () => { qs.push({ no: '补 ' + (qs.length + 1), text: '', student: '', fix: '', answer: '', note: '', full: 1, got: 1, item: '', cause: 'none', step: 0, pen: '', fix_ok: null, unsure: [] }); only = false; paintAll(); list.lastChild.scrollIntoView(); };
  const save = confirmIt => async () => {
    if (confirmIt && qs.some(q => q.unsure.length) && !confirm('还有标黄的题没有核对，确定入库吗？')) return;
    await api('/parent/school/' + id, { method: 'PUT', body: { title, actual: actual === '' ? null : parseFloat(actual), questions: qs, confirm: confirmIt } });
    go(confirmIt ? 'lib' : 'papers');
  };
  const pic = i => { view.replaceChildren(h('img', { src: '/api/photos/' + imgs[i], alt: '考卷第 ' + (i + 1) + ' 张', onclick: () => view.classList.toggle('zoom') })); };
  if (imgs.length) pic(0);
  paintAll();
  const left = imgs.length ? h('div', {}, imgs.length > 1 ? h('div.row', {}, imgs.map((_, i) => h('button', { type: 'button', onclick: () => pic(i) }, '第 ' + (i + 1) + ' 张'))) : null, h('small', {}, '点图片可以放大，再点缩小。'), view) : null;
  const right = h('div', {}, h('div.card', {}, h('div.g3', {}, h('label.f', {}, '卷名', h('input', { type: 'text', value: title, oninput: e => { title = e.target.value; } })), h('label.f', {}, '老师给的总分', h('input', { type: 'number', step: .5, value: actual, oninput: e => { actual = e.target.value; calc(); } }))), sum,
    h('label.row', {}, h('input', { type: 'checkbox', onchange: e => { only = e.target.checked; paintAll(); } }), '只看丢分的和要核对的')), list, h('button', { type: 'button', onclick: add }, '补一道漏掉的题'),
  h('div.stick.row', {}, act(p.status === 'done' ? '改好了，更新错题库' : '核对好了，入库', save(true), 'go'), p.status === 'draft' ? act('先存着', save(false)) : null));
  return left ? h('div.two', {}, left, right) : right;
}

async function work() {
  const d = await api('/parent/work'), todo = d.filter(x => !x.graded), old = d.filter(x => x.graded);
  if (todo.some(x => !x.ai && !x.ai_error)) setTimeout(() => location.hash === '#/p/work' && !document.querySelector('.err') && reload(), 9000);
  const card = x => {
    if (x.flagged) {
      const say2 = bad => async () => { await post('/parent/flag/' + x.quiz + '/' + x.i, { bad }); reload(); };
      return h('div.card', {}, h('span.tag.y', {}, '孩子说这题有问题'), h('p', {}, ...math(x.q)), x.opts ? h('p.soft', {}, x.opts.join('　　')) : null, h('p', {}, '系统的答案：', h('b', {}, ...math(x.ans + (x.unit || '')))), h('p.soft', {}, ...math(x.sol.join('；'))),
        x.graded ? h('small', {}, x.verdict === 'bad' ? '你判断题目有问题，已经作废。' : '你判断题目没问题，按原来的结果算。') : h('div.row', {}, act('题目没问题', say2(false)), act('确实有问题，作废', say2(true))));
    }
    let step = x.mark?.step || x.ai?.step || 0;
    const mark = r => async () => { await post('/parent/work/' + x.quiz + '/' + x.i, { result: r, step: r === 'ok' ? 0 : step }); reload(); };
    const best = x.mark?.result || (x.ai ? (x.ai.ok ? 'ok' : 'wrong') : '');
    return h('div.card.two', {}, h('div.pic', { onclick: e => e.currentTarget.classList.toggle('zoom') }, h('img', { src: '/api/photos/' + x.photo, alt: '孩子的作业照片' })),
      h('div', {}, h('span.tag.b', {}, x.name), h('p', {}, ...math(x.q)), h('p', {}, '参考：', ...math(x.sol.join('；'))),
        x.ai ? say(x.ai.ok ? 'g' : 'y', h('div', {}, '自动识读，最后得数是 ' + (x.ai.final || '没看到') + (x.ai.ok ? '，和答案一致。' : '，答案是 ' + x.ans + '。')), h('div', {}, '写的算式：' + (x.ai.work || '没看到')), h('div', {}, x.ai.drawn ? '画了图。' : '没看到图。'), !x.ai.ok && x.ai.note ? h('div', {}, x.ai.note) : null, ...x.ai.unsure.map(u => h('div', {}, '看不清：' + u))) : x.ai_error ? h('div', {}, say('y', x.ai_error + ' 你可以直接看照片批改。'), x.graded ? null : act('重新识读', async () => { await post('/parent/work/' + x.quiz + '/' + x.i + '/read'); reload(); })) : x.graded ? null : say('b', '正在自动识读，等一会儿就好。也可以直接批改。'),
        h('label.f', {}, '做错的话，卡在哪一步', sel([[0, '不知道'], ...STEPS.map((s, i) => [i + 1, i + 1 + ' ' + s])], step, v => { step = +v; }, '卡在哪一步')),
        h('div.row', { style: 'margin-top:10px' }, [['ok', '自己做对'], ['hint', '提示后做对'], ['wrong', '做错'], ['slip', '抄错或没算完']].map(([k, t]) => act(t, mark(k), best === k ? 'on' : '')))));
  };
  return [h('p.soft', {}, '自动识读只是参考，以你点的结果为准。提示过他，请选“提示后做对”。'), todo.length ? todo.map(card) : h('p', {}, '现在没有要批改的。'), old.length ? h('details', {}, h('summary', {}, '批改过的'), old.map(card)) : null];
}

async function mini() {
  const d = await api('/parent'), mins = h('input', { type: 'number', min: 20, max: 180, value: 90, style: 'width:96px' });
  return [h('div.card.row.sp', {}, h('div.grow', {}, h('b', {}, '出一张小卷'), h('br'), h('small', {}, '10 道题，主要考练过的，再混几道会做的。建议一周一次，打印出来做，不给提示。')), act('出卷', async () => { go('minip/' + (await post('/parent/mini')).id); }, 'go')),
    h('div.card.row.sp', {}, h('div.grow', {}, h('b', {}, '出一张整卷'), h('br'), h('small', {}, '22 道题，满分 100，按考试的样子限时做。用来看他会不会又空着不写。建议两三周一次。')), h('label.f', {}, '限时（分钟）', mins), act('出整卷', async () => { go('minip/' + (await post('/parent/mini', { full: true, mins: parseInt(mins.value, 10) || 90 })).id); })),
    d.mini.length ? d.mini.map(x => h('div.card.row.sp', {}, h('div.grow', {}, h('b', {}, x.title), h('br'), h('small', {}, x.day)), x.status === 'done' ? h('span.tag.g', {}, result(x)) : h('span.tag.y', {}, x.status === 'reading' ? '正在识读' : '还没批改'), h('button', { type: 'button', onclick: () => go('minip/' + x.id) }, '打开'), delBtn(x))) : null];
}

async function minip(id) {
  const p = await api('/parent/mini/' + id);
  if (p.status === 'reading') setTimeout(() => location.hash === '#/p/minip/' + id && reload(), 6000);
  const sheet = h('section.sheet', {}, h('h2', { style: 'text-align:center;margin-top:0' }, p.title), p.full ? h('p', { style: 'text-align:center' }, '满分 100 分' + (p.mins ? '　限时 ' + p.mins + ' 分钟' : '') + '　会做的先做，不会的也写出第一步') : null, h('ol', {}, p.questions.map(q => h('li.it', {}, ...math(q.q), p.full ? '（' + q.full + ' 分）' : '', q.opts ? h('div', {}, q.opts.map((o, i) => 'ABCD'[i] + '. ' + o).join('　　')) : null, h('div.gap' + (q.kind === 'six' ? '.big' : ''))))));
  const ans = h('section.sheet', {}, h('h2', {}, p.title + '　答案'), h('ol', {}, p.questions.map(q => h('li', {}, h('b', {}, q.ans + (q.unit || '')), '　', ...math(q.sol.join('；'))))));
  const print = el => () => { [sheet, ans].forEach(x => x.classList.toggle('noprint', x !== el)); window.print(); };
  const used = h('input', { type: 'number', min: 1, max: 299, value: p.used ?? '', style: 'width:96px' });
  const R = [['', '请选'], ['ok', '做对'], ['wrong', '做错'], ['blank', '不会，空着'], ['notime', '没时间做'], ['copy', '抄错数'], ['unfinished', '没算完']];
  const marks = p.questions.map(q => q.mark || (q.ai ? { result: q.ai.ok ? 'ok' : q.ai.final === '' ? 'blank' : 'wrong', step: q.ai.step } : { result: '', step: 0 }));
  const rows = p.questions.map((q, i) => h('tr', {}, h('td.n', {}, i + 1), h('td', {}, h('small', {}, q.name), h('div', {}, ...math(q.q))), h('td', {}, q.ans), h('td', {}, q.ai ? [q.ai.final || '空着', ...q.ai.unsure.map(u => h('div', {}, h('small', {}, '看不清：' + u)))] : '—'),
    h('td', {}, sel(R, marks[i].result, v => { marks[i].result = v; }, '第 ' + (i + 1) + ' 题结果'), q.kind === 'six' ? sel([[0, '卡在哪一步'], ...STEPS.map((s, k) => [k + 1, k + 1 + ' ' + s])], marks[i].step, v => { marks[i].step = +v; }, '第 ' + (i + 1) + ' 题卡在哪一步') : null)));
  return [h('div.noprint', {}, h('div.row', {}, h('button.go', { type: 'button', onclick: print(sheet) }, '打印卷子'), h('button', { type: 'button', onclick: print(ans) }, '打印答案')),
    h('h2', {}, '批改'), p.error ? say('y', p.error) : null, p.status === 'reading' ? say('b', '正在识读照片，大约 1 到 2 分钟。') : h('details', {}, h('summary', {}, '拍照自动识读（可以不用，直接在下面选）'), photoPicker('开始识读', async images => { await post('/parent/mini/' + id + '/read', { images }); reload(); })),
    h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['题', '题目', '答案', '识读到', '结果'].map(x => h('th', {}, x)))), h('tbody', {}, rows))),
    h('div.row', { style: 'margin:12px 0' }, h('label.f', {}, '用了几分钟（可以不填）', used), h('small.grow', {}, '“不会，空着”和“没时间做”请分开选，两种情况补的方法不一样。')),
    h('div', { style: 'margin:12px 0' }, act(p.status === 'done' ? '改好了，更新错题库' : '批改好了，更新错题库', async () => { if (marks.some(m => !m.result)) throw new Error('还有题目没有选结果。'); await post('/parent/mini/' + id, { marks, used: parseInt(used.value, 10) || null }); go(''); }, 'go')),
    h('h2', {}, '卷子预览')), sheet, h('details.noprint', {}, h('summary', {}, '看答案'), ans)];
}

async function log() {
  const d = await api('/parent/log');
  return [h('p.soft', {}, '每次变动都在这里。判错了可以撤销，级别和优先分会跟着重算。'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['时间', '考点', '发生了什么', '级别变化', '优先分', ''].map(x => h('th', {}, x)))),
    h('tbody', {}, d.map(e => h('tr', { style: e.undone ? 'opacity:.5' : null }, h('td.nw', {}, e.at), h('td', {}, h('b', {}, e.name)), h('td', {}, e.kind + '，' + e.result, h('br'), h('small', {}, ...math(e.reason))), h('td.nw', {}, e.undone ? (e.undone === 2 ? '已被新结果替换' : '已撤销') : [lvTag(e.before), ' → ', lvTag(e.after)]), h('td.nw', {}, e.undone ? '—' : e.p0 + ' → ' + e.p1), h('td', {}, e.undone === 2 ? null : act(e.undone ? '恢复' : '撤销', async () => { await post('/parent/log/' + e.id); reload(); }, 'text')))))))];
}

async function set() {
  const d = await api('/parent'), bal = h('p', {}, '正在查…');
  api('/parent/ai').then(b => bal.replaceChildren('余额 ' + b.balance + ' ' + (b.currency === 'CNY' ? '元' : b.currency) + (b.ok ? '，可以正常用。' : '，不够用了，请去 platform.deepseek.com 充值。'))).catch(e => bal.replaceChildren(e.message));
  const N = { mul: '几倍还多几、少几', sum: '一共、剩下', avg: '平均' };
  return [h('h2', {}, 'DeepSeek'), h('div.card', {}, bal, h('small', {}, 'Key 写在电脑的 .env 文件里，改过以后要重新启动系统。')),
    h('h2', {}, '不知道的数怎么写'), h('div.card.row', {}, [['□', '方框'], ['x', 'x']].map(([k, t]) => act(t, async () => { await post('/parent/box', { box: k }); S.box = k; reload(); }, d.box === k ? 'on' : '')), h('small', {}, '老师如果教了 x，就改成 x。')),
    h('h2', {}, '应用题的故事'), h('div.card', {}, h('p.soft', {}, '让 DeepSeek 想新的生活场景。数字和答案仍由系统定，拼成题后会再验算一遍，答案一致才收进来。每次大约 1 分钟。'), Object.entries(N).map(([k, t]) => { const n = h('span', {}, '现有 ' + d.scenes[k] + ' 个'); return h('div.row.sp', {}, h('b', {}, t), n, act('加新故事', async b => { b.textContent = '正在想…'; try { const r = await post('/parent/scenes/' + k); d.scenes[k] += r.added; n.textContent = '新加 ' + r.added + ' 个，现有 ' + d.scenes[k] + ' 个'; } finally { b.textContent = '加新故事'; } })); })),
    act('退出家长页面', async () => { await api('/auth', { method: 'DELETE' }); location.hash = '#/'; }, 'text')];
}
