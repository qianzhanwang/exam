"""HTTP 接口。孩子的页面不用登录；家长的页面要先输入家长密码。设置了 ACCESS_CODE 时，所有页面都要先输访问码。"""
import asyncio
import hashlib
import hmac
import inspect
import io
import json
import logging
import re
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

from fastapi import BackgroundTasks, Body, Depends, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

from . import ai, config, db, service, six

try:                      # 仓库里不放孩子的考卷数据；没有它程序照样能启动
    from . import seed
except ImportError:
    seed = None
from .catalog import ITEMS
from .service import UserError

MAX_PHOTO = 15 * 1024 * 1024


class JsonLog(logging.Formatter):
    def format(self, r):
        o = dict(t=self.formatTime(r), level=r.levelname, name=r.name, msg=r.getMessage())
        if r.exc_info:
            o['exc'] = self.formatException(r.exc_info)
        return json.dumps(o, ensure_ascii=False)


_h = logging.StreamHandler()
_h.setFormatter(JsonLog())
logging.basicConfig(level=logging.INFO, handlers=[_h], force=True)
log = logging.getLogger('http')


@asynccontextmanager
async def life(_):
    db.init()
    with db.tx() as c:
        service.upgrade(c)
        if seed:
            seed.load(c)
        service.recover(c)
    db.backup(service.today())
    yield


app = FastAPI(title='数学训练本', lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


# ---------- 访问码 ----------
# 每台设备输一次，记住 180 天。换了访问码，旧设备全部失效。
GATE = '''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>请输入访问码</title>
<style>body{margin:0;background:#f5f7f8;color:#1c2733;font:18px/1.6 "PingFang SC","Microsoft YaHei",sans-serif}form{max-width:360px;margin:18vh auto 0;padding:0 20px}h1{font-size:24px}input,button{font:inherit;width:100%%;box-sizing:border-box;padding:12px 14px;border-radius:10px;border:1.5px solid #cfd8df;margin-top:10px}button{background:#1d5a99;border-color:#1d5a99;color:#fff}p{color:#b9401a}</style></head>
<body><form method="post" action="/enter"><h1><label for="code">请输入访问码</label></h1>%s<input id="code" name="code" type="password" autocomplete="current-password" autocapitalize="off" required autofocus><button>进入</button></form></body></html>'''


def _pass():
    return hmac.new(config.ACCESS_CODE.encode(), b'math-trainer-access', 'sha256').hexdigest()


async def gate(req):
    """没有访问码的请求到这里为止。返回 None 表示放行。"""
    if not config.ACCESS_CODE or req.url.path == '/health':
        return None
    if req.url.path == '/enter' and req.method == 'POST':
        buf = b''
        async for chunk in req.stream():
            buf += chunk
            if len(buf) > 1000:
                return HTMLResponse(GATE % '', 413)
        code = parse_qs(buf.decode('utf-8', 'replace')).get('code', [''])[0].strip()
        if hmac.compare_digest(code.encode(), config.ACCESS_CODE.encode()):
            res = RedirectResponse('/', 303)
            res.set_cookie('ac', _pass(), max_age=180 * 86400, httponly=True, samesite='lax')
            return res
        await asyncio.sleep(1)
        return HTMLResponse(GATE % '<p role="alert">访问码不对，请再试一次。</p>', 403)
    if hmac.compare_digest(req.cookies.get('ac', '').encode(), _pass().encode()):
        return None
    if req.url.path.startswith('/api'):
        return JSONResponse({'message': '请先刷新页面，输入访问码。'}, 401)
    return HTMLResponse(GATE % '', 401)


@app.middleware('http')
async def wrap(req: Request, call_next):
    rid, t = uuid.uuid4().hex[:8], time.time()
    try:
        res = await gate(req) or await call_next(req)
    except Exception:
        log.exception('unhandled %s %s', rid, req.url.path)
        res = JSONResponse({'message': '系统出错了，请刷新后再试。', 'id': rid}, 500)
    if req.url.path.startswith('/api'):
        res.headers['Cache-Control'] = 'no-store'
        log.info('%s %s %s %s %dms', rid, req.method, req.url.path, res.status_code, (time.time() - t) * 1000)
    else:
        res.headers['Cache-Control'] = 'no-cache'
    res.headers['X-Content-Type-Options'] = 'nosniff'
    res.headers['X-Frame-Options'] = 'SAMEORIGIN'
    res.headers['Referrer-Policy'] = 'same-origin'
    res.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'"
    return res


@app.exception_handler(UserError)
async def _user(_, e):
    return JSONResponse({'message': str(e)}, e.status)


@app.exception_handler(ai.AIError)
async def _ai(_, e):
    return JSONResponse({'message': str(e)}, 502)


@app.exception_handler(RequestValidationError)
async def _bad(_, e):
    return JSONResponse({'message': '提交的内容不完整，请刷新后再试。'}, 422)


def with_db(parent=False):
    """给接口函数传入数据库连接 c。开始和提交都在同一个线程里，避免锁和连接跨线程。"""
    def deco(f):
        sig = inspect.signature(f)

        def g(*, http_request, **kw):
            with db.tx() as c:
                if parent:
                    need_parent(http_request, c)
                if 'req' in sig.parameters:
                    kw['req'] = http_request
                return f(**kw, c=c)
        keep = [p.replace(kind=p.KEYWORD_ONLY) for n, p in sig.parameters.items() if n not in ('c', 'req')]
        g.__signature__ = sig.replace(parameters=keep + [inspect.Parameter('http_request', inspect.Parameter.KEYWORD_ONLY, annotation=Request)])
        g.__name__ = f.__name__
        return g
    return deco


# ---------- 家长密码 ----------
_fails = {'n': 0, 'until': 0.0}


def _hash(pin, salt):
    return hashlib.pbkdf2_hmac('sha256', pin.encode(), bytes.fromhex(salt), 200_000).hex()


def is_parent(req, c):
    t = req.cookies.get('pt', '')
    return bool(t) and c.execute('SELECT 1 FROM tokens WHERE token=? AND expires>?', (t, time.time())).fetchone() is not None


def need_parent(req, c):
    if not is_parent(req, c):
        raise UserError('请先输入家长密码。', 401)


def _parent(req: Request):
    with db.tx() as c:
        need_parent(req, c)


Parent = Depends(_parent)


@app.get('/api/auth')
@with_db()
def auth(c, req: Request):
    return dict(set=bool(db.setting(c, 'pin')), ok=is_parent(req, c))


@app.post('/api/auth')
@with_db()
def login(c, res: Response, body: dict = Body(...)):
    pin = str(body.get('pin') or '')
    if not re.fullmatch(r'\d{4,8}', pin):
        raise UserError('密码是 4 到 8 位数字。')
    if time.time() < _fails['until']:
        raise UserError('输错太多次了，请 1 分钟后再试。', 429)
    saved = db.setting(c, 'pin')
    if not saved:
        salt = secrets.token_hex(16)
        db.put_setting(c, 'pin', salt + ':' + _hash(pin, salt))
    else:
        salt, h = saved.split(':')
        if not hmac.compare_digest(h, _hash(pin, salt)):
            _fails['n'] += 1
            if _fails['n'] >= 5:
                _fails.update(n=0, until=time.time() + 60)
            raise UserError('密码不对，请再试一次。', 403)
    _fails['n'] = 0
    t = secrets.token_urlsafe(32)
    c.execute('DELETE FROM tokens WHERE expires<?', (time.time(),))
    c.execute('INSERT INTO tokens VALUES(?,?)', (t, time.time() + 30 * 86400))
    res.set_cookie('pt', t, max_age=30 * 86400, httponly=True, samesite='strict')
    return {'ok': True}


@app.delete('/api/auth')
@with_db()
def logout(c, req: Request, res: Response):
    c.execute('DELETE FROM tokens WHERE token=?', (req.cookies.get('pt', ''),))
    res.delete_cookie('pt')
    return {'ok': True}


# ---------- 照片 ----------
async def photo(req: Request):
    buf = bytearray()
    async for chunk in req.stream():
        buf += chunk
        if len(buf) > MAX_PHOTO:
            raise UserError('照片太大了，请重拍一张。', 413)

    def store():
        try:
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(bytes(buf)))).convert('RGB')
        except Exception as e:
            raise UserError('这个文件不是照片，请重新选。') from e
        img.thumbnail((4200, 4200))
        name = uuid.uuid4().hex + '.jpg'
        img.save(config.DATA / 'photos' / name, 'JPEG', quality=90)
        return name
    return await run_in_threadpool(store)


@app.get('/api/photos/{name}')
@with_db(parent=True)
def get_photo(c, name: str):
    if not re.fullmatch(r'[0-9a-f]{32}\.jpg', name) or not (config.DATA / 'photos' / name).is_file():
        raise UserError('照片不在了。', 404)
    return FileResponse(config.DATA / 'photos' / name)


# ---------- 孩子 ----------
@app.get('/api/home')
@with_db()
def home(c):
    return service.home(c)


@app.post('/api/quiz')
@with_db()
def quiz_start(c, bg: BackgroundTasks, body: dict = Body(...)):
    bg.add_task(db.backup, service.today())
    step = body.get('step')
    return service.start_quiz(c, 'daily' if body.get('kind') == 'daily' else 'drill', step if step in range(1, 7) else None)


@app.get('/api/quiz/{qid}')
@with_db()
def quiz_get(c, qid: int):
    return service.view_quiz(c, qid)


@app.post('/api/quiz/{qid}/{i}/answer')
@with_db()
def quiz_answer(c, qid: int, i: int, body: dict = Body(...)):
    return service.answer_short(c, qid, i, body.get('val'), body.get('hinted'), body.get('secs'))


@app.post('/api/quiz/{qid}/{i}/step')
@with_db()
def quiz_step(c, qid: int, i: int, body: dict = Body(...)):
    return service.answer_six(c, qid, i, body.get('step'), body.get('micro'), body.get('val'), body.get('hinted'), body.get('secs'))


@app.get('/api/quiz/{qid}/{i}/hint/{step}')
@with_db()
def quiz_hint(c, qid: int, i: int, step: int):
    return service.hint_six(c, qid, i, step)


@app.post('/api/quiz/{qid}/{i}/flag')
@with_db()
def quiz_flag(c, qid: int, i: int):
    service.flag(c, qid, i)
    return {'ok': True}


@app.post('/api/quiz/{qid}/{i}/explain')
def quiz_explain(qid: int, i: int):
    return {'screens': service.explain_more(qid, i)}


@app.post('/api/quiz/{qid}/{i}/photo')
def quiz_photo(qid: int, i: int, bg: BackgroundTasks, name: str = Depends(photo)):
    with db.tx() as c:
        service.paper_photo(c, qid, i, name)
    bg.add_task(service.paper_grade, qid, i)
    return {'ok': True}


@app.post('/api/quiz/{qid}/{i}/skip')
@with_db()
def quiz_skip(c, qid: int, i: int):
    service.paper_skip(c, qid, i)
    return {'ok': True}


@app.get('/api/cards')
@with_db()
def cards(c):
    return service.cards(c)


@app.post('/api/cards')
@with_db()
def card_done(c, body: dict = Body(...)):
    service.card_done(c, str(body.get('item')), body.get('ok'), body.get('secs'))
    return {'ok': True}


# ---------- 家长 ----------
@app.get('/api/parent')
@with_db(parent=True)
def overview(c):
    foc = db.setting(c, 'focus')
    lib = service.library(c)
    return dict(items=lib, steps=service.step_status(c), todo=[x for x in service.paper_list(c) if not x['graded']][:9], school=service.papers(c, 'school'),
                mini=service.papers(c, 'mini'), box=db.setting(c, 'box', '□'), scenes={k: len(v) for k, v in service._scenes(c).items()},
                key=bool(config.api_key()), week=service.week(c), focus=[ITEMS[k]['name'] for k in (json.loads(foc)['now'] if foc else {})],
                stages=[dict(name=ITEMS[k]['name'], s=service.stage(c, k)) for k in ITEMS if ITEMS[k]['kind'] == 'type'])


@app.get('/api/parent/ai')
@with_db(parent=True)
def ai_status(c):
    return ai.balance()


@app.get('/api/parent/log')
@with_db(parent=True)
def event_log(c):
    return service.fold(c, trace=True)[1][::-1][:300]


@app.post('/api/parent/log/{eid}')
@with_db(parent=True)
def event_undo(c, eid: int):
    service.undo(c, eid)
    return {'ok': True}


@app.get('/api/parent/work')
@with_db(parent=True)
def work(c):
    return service.paper_list(c)


@app.post('/api/parent/work/{qid}/{i}')
@with_db(parent=True)
def work_mark(c, qid: int, i: int, body: dict = Body(...)):
    step = body.get('step')
    service.paper_confirm(c, qid, i, body.get('result'), step if step in range(0, 7) else 0)
    return {'ok': True}


@app.post('/api/parent/flag/{qid}/{i}')
@with_db(parent=True)
def flag_done(c, qid: int, i: int, body: dict = Body(...)):
    service.flag_done(c, qid, i, bool(body.get('bad')))
    return {'ok': True}


@app.post('/api/parent/work/{qid}/{i}/read', dependencies=[Parent])
def work_read(qid: int, i: int, bg: BackgroundTasks):
    with db.tx() as c:
        service.paper_reread(c, qid, i)
    bg.add_task(service.paper_grade, qid, i)
    return {'ok': True}


@app.post('/api/parent/box')
@with_db(parent=True)
def set_box(c, body: dict = Body(...)):
    db.put_setting(c, 'box', 'x' if body.get('box') == 'x' else '□')
    return {'ok': True}


@app.post('/api/parent/scenes/{grp}', dependencies=[Parent])
def scenes(grp: str):
    return {'added': service.refill(grp)}


@app.post('/api/parent/photo', dependencies=[Parent])
def upload(name: str = Depends(photo)):
    return {'name': name}


def _names(body):
    names = [str(n) for n in body.get('images') or []]
    if not 1 <= len(names) <= 6 or any(not re.fullmatch(r'[0-9a-f]{32}\.jpg', n) or not (config.DATA / 'photos' / n).is_file() for n in names):
        raise UserError('请先选 1 到 6 张照片。')
    return names


@app.post('/api/parent/school', dependencies=[Parent])
def school_new(bg: BackgroundTasks, body: dict = Body(...)):
    names = _names(body)
    with db.tx() as c:
        pid = service.school_create(c, names)
    bg.add_task(service.school_read, pid)
    return {'id': pid}


@app.post('/api/parent/school/{pid}/retry', dependencies=[Parent])
def school_retry(pid: int, bg: BackgroundTasks):
    with db.tx() as c:
        if service.get_paper(c, pid, 'school')['status'] != 'error':
            raise UserError('这份卷子不用重试。', 409)
        c.execute("UPDATE papers SET status='reading', error='' WHERE id=?", (pid,))
    bg.add_task(service.school_read, pid)
    return {'ok': True}


@app.get('/api/parent/school/{pid}')
@with_db(parent=True)
def school_get(c, pid: int):
    p = service.get_paper(c, pid, 'school')
    return dict(p, items=[dict(code=k, name=x['name'], unit=x['unit']) for k, x in ITEMS.items() if x['kind'] in ('point', 'type')])


@app.put('/api/parent/school/{pid}')
@with_db(parent=True)
def school_put(c, pid: int, body: dict = Body(...)):
    service.school_save(c, pid, body, bool(body.get('confirm')))
    return {'ok': True}


@app.delete('/api/parent/paper/{pid}')
@with_db(parent=True)
def paper_delete(c, pid: int):
    service.get_paper(c, pid)
    service.void(c, f'p{pid}')
    c.execute('DELETE FROM papers WHERE id=?', (pid,))
    return {'ok': True}


@app.post('/api/parent/mini')
@with_db(parent=True)
def mini_new(c, body: dict = Body(default={})):
    mins = body.get('mins')
    return {'id': service.mini_create(c, bool(body.get('full')), mins if isinstance(mins, int) and 0 < mins <= 180 else 0)}


@app.get('/api/parent/mini/{pid}')
@with_db(parent=True)
def mini_get(c, pid: int):
    return service.mini_view(c, pid)


@app.post('/api/parent/mini/{pid}/read', dependencies=[Parent])
def mini_read(pid: int, bg: BackgroundTasks, body: dict = Body(...)):
    names = _names(body)
    with db.tx() as c:
        p = service.get_paper(c, pid, 'mini')
        p['data']['images'] = names
        c.execute("UPDATE papers SET data=?, status='reading', error='' WHERE id=?", (db.dump(p['data']), pid))
    bg.add_task(service.mini_read, pid)
    return {'ok': True}


@app.post('/api/parent/mini/{pid}')
@with_db(parent=True)
def mini_mark(c, pid: int, body: dict = Body(...)):
    used = body.get('used')
    service.mini_confirm(c, pid, [m for m in body.get('marks') or [] if isinstance(m, dict)], used if isinstance(used, (int, float)) and 0 < used < 300 else None)
    return {'ok': True}


@app.get('/health')
@with_db()
def health(c):
    c.execute('SELECT 1')
    return {'ok': True}


app.mount('/', StaticFiles(directory=config.ROOT / 'web', html=True), name='web')
