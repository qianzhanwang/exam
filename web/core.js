export const app = document.getElementById('app');
export const S = { box: '□' };

/** 建元素：文字一律用 textContent，不拼 HTML。 */
export function h(tag, props = {}, ...kids) {
  const [t, ...cls] = tag.split('.');
  const el = document.createElement(t || 'div');
  if (cls.length) el.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className += ' ' + v;
    else if (k in el && k !== 'list' && k !== 'style') el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...kids.flat(3).filter(k => k != null && k !== false).map(k => (k instanceof Node ? k : String(k))));
  return el;
}

/** 把 □ 画成方框；老师教了 x 时显示 x。 */
export function math(text) {
  const parts = String(text ?? '').split('□');
  return parts.flatMap((p, i) => (i ? [S.box === 'x' ? h('b', {}, 'x') : h('span.box', { role: 'img', 'aria-label': '方框' }), p] : [p]));
}

export async function api(path, { method, body, raw } = {}) {
  let res;
  try {
    res = await fetch('/api' + path, {
      method: method || (body || raw ? 'POST' : 'GET'),
      headers: raw ? { 'Content-Type': 'image/jpeg' } : body ? { 'Content-Type': 'application/json' } : {},
      body: raw || (body ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw Object.assign(new Error('连不上系统。请看看电脑是不是开着，Wi-Fi 有没有连上。'), { status: 0 });
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.message || '出错了，请再试一次。'), { status: res.status });
  return data;
}
export const post = (p, body = {}) => api(p, { method: 'POST', body });

export function show(...kids) {
  app.className = '';
  app.replaceChildren(...kids.flat().filter(Boolean));
}
export const loading = (t = '正在打开…') => h('div.load', {}, t);
export const say = (kind, ...t) => h('div.say.' + kind, {}, ...t);

/** 点一次就锁住按钮；出错时把原因写在按钮后面。 */
export function act(label, fn, cls = '') {
  const b = h('button', { type: 'button', class: cls }, label);
  b.addEventListener('click', async () => {
    if (b.disabled) return;
    b.disabled = true;
    b.nextElementSibling?.classList.contains('err') && b.nextElementSibling.remove();
    try { await fn(b); } catch (e) { b.after(h('div.say.r.err', { role: 'alert' }, e.message)); } finally { b.disabled = false; }
  });
  return b;
}

/** 照片：旋转、缩小，再转成 JPEG。 */
export async function readPhoto(file) {
  let img;
  try { img = await createImageBitmap(file, { imageOrientation: 'from-image' }); } catch { throw new Error('这个文件打不开，请换一张照片。'); }
  return { img, turn: 0 };
}
export function drawPhoto({ img, turn }, max = 4000) {
  const k = Math.min(1, max / Math.max(img.width, img.height));
  const w = Math.round(img.width * k), hh = Math.round(img.height * k), side = turn % 2;
  const c = h('canvas', { width: side ? hh : w, height: side ? w : hh }), g = c.getContext('2d');
  g.translate(c.width / 2, c.height / 2);
  g.rotate(turn * Math.PI / 2);
  g.drawImage(img, -w / 2, -hh / 2, w, hh);
  return c;
}
export const toJpeg = p => new Promise((ok, no) => drawPhoto(p).toBlob(b => (b ? ok(b) : no(new Error('照片处理失败，请重拍。'))), 'image/jpeg', .9));

export function numPad(onOk, label = '好了') {
  const out = h('div.screen', { 'aria-label': '你填的数' }), st = { v: '' };
  const put = k => {
    if (k === '⌫') st.v = st.v.slice(0, -1);
    else if (k === '.' ? !st.v.includes('.') && st.v : st.v.length < 9) st.v += k;
    out.textContent = st.v;
    ok.disabled = !st.v || st.v.endsWith('.');
  };
  const ok = act(label, () => onOk(st.v), 'go');
  ok.disabled = true;
  const keys = ['7', '8', '9', '⌫', '4', '5', '6', '.', '1', '2', '3', '0'];
  const el = h('div', {}, out, h('div.pad', {}, keys.map(k => h('button', { type: 'button', 'aria-label': k === '⌫' ? '删一个' : k, onclick: () => put(k) }, k))), h('div', { style: 'margin-top:10px' }, ok));
  el.key = e => {
    if (/^[0-9.]$/.test(e.key)) put(e.key);
    else if (e.key === 'Backspace') put('⌫');
    else if (e.key === 'Enter' && !ok.disabled && e.target.tagName !== 'BUTTON') ok.click();
  };
  return el;
}
let keyEl = null;
export const useKeys = el => { keyEl = el; };
addEventListener('keydown', e => { if (keyEl?.isConnected && !e.ctrlKey && !e.metaKey && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) keyEl.key(e); });
