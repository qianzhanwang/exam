"""业务流程：错题库、每日练习、六步训练、纸笔题、小卷、录卷。不依赖网页框架。"""
import json
import logging
import random
import re
import threading
from datetime import date, datetime, timedelta, timezone

from . import ai, config, rules, settings, short, six
from .catalog import ITEMS, STEPS, TYPES
from .db import dump, put_setting, setting, tx
from .expr import num

log = logging.getLogger('service')
rng = random.SystemRandom()
KIND_NAME = {'school': '考卷', 'mini': '小卷', 'paper': '纸笔题', 'screen': '练习'}
RESULT_NAME = {'ok': '做对', 'hint': '看提示后做对', 'wrong': '做错', 'slip': '会做，但抄错或没算完', 'maybe': '选对，可能是猜的'}
SCREEN_CAP = {c: 2 for c in (t['code'] for t in TYPES)}      # 应用题在屏幕上最多到“自己会”


class UserError(Exception):
    """message 可以直接显示。"""

    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def now():
    return datetime.now(timezone(timedelta(hours=config.TZ_HOURS)))


def today():
    return now().date().isoformat()


# ---------- 错题库 ----------

def add_event(c, item, kind, result, reason, ref='', lost=0.0, day=None, seq=None):
    if item in ITEMS:
        n = c.execute('INSERT INTO events(day,at,item,kind,result,lost,reason,ref) VALUES(?,?,?,?,?,?,?,?)',
                      (day or today(), now().strftime('%m-%d %H:%M'), item, kind, result, lost, reason, ref)).lastrowid
        c.execute('UPDATE events SET seq=? WHERE id=?', (n if seq is None else seq, n))


def void(c, ref):
    """作废一份卷子或一道题的旧结果，返回它原来的 (先后位置, 日期)，新结果沿用。undone：1 手动撤销，2 被新结果替换。"""
    r = c.execute('SELECT MIN(seq) s, MIN(day) d FROM events WHERE ref=?', (ref,)).fetchone()
    c.execute('UPDATE events SET undone=2 WHERE ref=?', (ref,))
    return r['s'], r['d']


def fold(c, trace=False):
    st = {k: dict(rules.START) for k in ITEMS}
    out = []
    for e in c.execute('SELECT * FROM events ORDER BY seq, id'):
        if e['item'] not in st:
            continue
        a = st[e['item']]
        if not e['undone']:
            st[e['item']] = rules.apply(a, dict(e), SCREEN_CAP.get(e['item'], 4))
        if trace:
            b, x = st[e['item']], ITEMS[e['item']]
            out.append(dict(id=e['id'], at=e['at'], item=e['item'], name=x['name'], kind=KIND_NAME[e['kind']], result=RESULT_NAME[e['result']],
                            reason=e['reason'], undone=e['undone'], before=a['level'], after=b['level'],
                            p0=rules.priority(a, x['ease'], e['day']), p1=rules.priority(b, x['ease'], e['day'])))
    return (st, out) if trace else st


def practice(c):
    """每个项目最近一次练习的日子和最近两次结果，不算学校考卷。"""
    out = {}
    for e in c.execute("SELECT item,day,result FROM events WHERE kind!='school' AND undone=0 ORDER BY seq, id"):
        o = out.setdefault(e['item'], dict(day='', last=[]))
        o['day'], o['last'] = e['day'], (o['last'] + [e['result']])[-2:]
    return out


def library(c):
    st, t = fold(c), today()
    rows = [dict(code=k, name=x['name'], unit=x['unit'], kind=x['kind'], ease=x['ease'], ease_name=rules.EASE_NAME[x['ease']], rule=x['rule'],
                 level=st[k]['level'], lost=round(st[k]['lost'], 1), wrongs=st[k]['wrongs'], due=st[k]['due'],
                 priority=rules.priority(st[k], x['ease'], t)) for k, x in ITEMS.items()]
    return sorted(rows, key=lambda r: (-r['priority'], r['level'] is None, r['ease'], r['code']))


def undo(c, eid):
    r = c.execute('SELECT undone FROM events WHERE id=?', (eid,)).fetchone()
    if not r:
        raise UserError('没有找到这条记录。', 404)
    if r['undone'] == 2:
        raise UserError('这条已经被新的结果替换，不能恢复。', 409)
    c.execute('UPDATE events SET undone=? WHERE id=?', (0 if r['undone'] else 1, eid))


# ---------- 六步过关情况 ----------

def step_status(c):
    out = []
    for i, name in enumerate(STEPS, 1):
        rows = [dict(r) for r in c.execute('SELECT ok,type,day,secs FROM steps WHERE step=? ORDER BY id DESC LIMIT 8', (i,))]
        n = len(rows)
        out.append(dict(step=i, name=name, tries=n, right=sum(r['ok'] for r in rows), passed=rules.step_passed(rows),
                        secs=round(sum(r['secs'] for r in rows) / n) if n and rules.step_passed(rows) else None))
    return out


def weakest_step(c):
    open_ = [s for s in step_status(c) if not s['passed']]
    return min(open_, key=lambda s: (s['right'] / s['tries'] if s['tries'] else .5, s['step']))['step'] if open_ else None


# ---------- 出题 ----------

def _scenes(c):
    out = {k: list(v) for k, v in six.SCENES.items()}
    for r in c.execute('SELECT grp,data FROM scenes'):
        out[r['grp']].append(json.loads(r['data']))
    return out


def qkey(q):
    """判断是不是同一道题：选择题的题面可能一样，要连选项一起看。"""
    return q['q'] + '|'.join(sorted(q.get('opts') or []))


def new_question(c, code, recent=(), noise=False):
    """出一道验算过的新题，尽量不和最近做过的重复；实在避不开，就允许重复，不能让练习打不开。"""
    spare = None
    for _ in range(40):
        q = six.make(code, rng, _scenes(c), noise=noise) if ITEMS[code]['kind'] == 'type' else short.make(code, rng)
        if q['kind'] == 'six' and not six.verify(q):
            log.error('verify failed %s %s', code, q['q'])
            continue
        if qkey(q) not in recent:
            return q
        spare = q
    if spare:
        return spare
    raise UserError('这个考点暂时出不了题。')


def _recent(c, n=12):
    out = set()
    for r in c.execute('SELECT data FROM quizzes ORDER BY id DESC LIMIT ?', (n,)):
        out |= {qkey(i['q']) for i in json.loads(r['data'])['items']}
    return out


def _item(kind, q, **kw):
    return dict(kind=kind, q=q, st=dict(tries=0, hinted=False, secs=0, result=None, steps={}, **kw))


# 每种应用题分四段，提示逐段撤掉
#   0 先看完整例题，再带着做六步    1 带着做六步
#   2 倒推不再给算式，要自己决定先算什么；另加一道纸笔题
#   3 屏幕上只写等式、倒推、代回，其他在纸上做
def stages(c):
    return json.loads(setting(c, 'stages', '{}'))


def stage(c, code):
    return stages(c).get(code, {}).get('s', 0)


def move_stage(c, code, res, at=None):
    """做对进一段；做错退一段，最低留在第 1 段，在第 1 段连错两次就重新看例题。at 是做题时的段。"""
    a = stages(c)
    x = a.setdefault(code, dict(s=0, bad=0))
    s, at = x['s'], x['s'] if at is None else at
    if res == 'ok':
        x.update(s=min(max(s, at + 1), 3), bad=0)
    elif res == 'hint':
        x.update(s=max(s, 1), bad=0)
    elif s >= 2:
        x.update(s=s - 1, bad=0)
    else:
        x['bad'] += 1
        x['s'] = 1
        if s == 1 and x['bad'] >= 2:
            x.update(s=0, bad=0)
    put_setting(c, 'stages', dump(a))


def six_item(c, code, recent, s=None):
    s = stage(c, code) if s is None else s
    q = new_question(c, code, recent, noise=s >= 2 and rng.random() < .5)
    kw = dict(stage=s, plan=[4, 5, 6] if s >= 3 else [1, 2, 3, 4, 5, 6])
    if s >= 2:
        six.fade(q)
    if s == 0:
        kw['example'] = six.example(new_question(c, code, {qkey(q)}))
    return _item('six', q, **kw)


def drill_items(c, step, n, recent, codes=None):
    codes = list(codes or [t['code'] for t in TYPES])
    rng.shuffle(codes)
    out = []
    for i in range(n):
        k = codes[i % len(codes)]
        s = stage(c, k)
        q = new_question(c, k, recent, noise=s >= 2 and step == 2)
        out.append(_item('drill', six.fade(q) if step == 5 and s >= 2 else q, step=step))
    return out


def short_item(c, code, recent, lib, prac, **kw):
    """没学过的、或者最近连错两次的考点，先看例题，再跟着做一道。"""
    q = new_question(c, code, recent)
    new = code not in prac and (lib[code]['level'] or 0) == 0
    if new or prac.get(code, {}).get('last') == ['wrong', 'wrong']:
        e = new_question(c, code, {qkey(q)})
        kw['learn'] = {k: e[k] for k in ('q', 'opts', 'ans', 'unit', 'sol', 'rule', 'small')}
        kw['lead'] = '' if q['ans'] in q['sol'][0] else q['sol'][0]
    return _item('short', q, **kw)


FOCUS_DAYS, REST_DAYS = 4, 10


def focus(c, lib):
    """这一轮主攻的 2 个考点和 1 种应用题。练到“隔天会”，或者练满 4 天，就换下一个；换下来的歇 10 天再回来。"""
    f = json.loads(setting(c, 'focus', '{}')) or dict(now={}, rest={})
    row, t, now_, rest = {r['code']: r for r in lib}, today(), f['now'], f['rest']
    for k in list(now_):
        if (row[k]['level'] or 0) >= 3 or (len(now_[k]) >= FOCUS_DAYS and t not in now_[k]):
            rest[k] = t
            del now_[k]
    ready = (date.fromisoformat(t) - timedelta(days=REST_DAYS)).isoformat()

    def fill(rows, n):
        have = [k for k in now_ if k in {r['code'] for r in rows}]
        wait = [r for r in rows if r['code'] not in now_ and (r['level'] or 0) < 3]
        wait = [r for r in wait if rest.get(r['code'], '') <= ready] or sorted(wait, key=lambda r: rest[r['code']])
        for r in sorted(wait, key=lambda r: (r['code'] in rest, -r['priority'])):
            if len(have) >= n:
                break
            if r['kind'] == 'habit' and any(row[k]['kind'] == 'habit' for k in have):
                continue
            now_[r['code']] = []
            have.append(r['code'])
        return have
    pts = fill([r for r in lib if r['kind'] in ('point', 'habit') and (r['priority'] > 0 or r['code'] in now_)], 2)
    typ = fill([r for r in lib if r['kind'] == 'type'], 1)
    for k in pts + typ:
        if t not in now_[k]:
            now_[k].append(t)
    put_setting(c, 'focus', dump(f))
    return pts, typ[0] if typ else None


def build_daily(c):
    lib, recent, prac = library(c), _recent(c), practice(c)
    row, t = {r['code']: r for r in lib}, today()
    main, typ = focus(c, lib)
    pts = [r for r in lib if r['kind'] in ('point', 'habit')]

    def ago(k):
        return prac.get(k, {}).get('day', '')
    # 第 1 题热身：只选基础的、已经会的
    warm = sorted((r for r in pts if (r['level'] or 0) >= 3 and r['ease'] == 'A' and r['code'] not in main), key=lambda r: (not (r['due'] and r['due'] <= t), ago(r['code'])))
    codes = [r['code'] for r in warm[:1]] + main
    # 到期复习 1 题；再轮到 1 个最久没碰的考点，丢过分的排在没考过的前面
    due = sorted((r for r in pts if r['due'] and r['due'] <= t and r['code'] in prac and r['code'] not in codes), key=lambda r: r['due'])
    codes += [r['code'] for r in due[:1]]
    turn = sorted((r for r in pts if r['code'] not in codes and (r['priority'] > 0 or r['level'] is None)), key=lambda r: (ago(r['code']) or ('' if r['priority'] > 0 else '0'), -r['priority']))
    codes += [r['code'] for r in turn[:5 - len(codes)]]
    items = [short_item(c, k, recent, row, prac) for k in codes]
    know = [k for k, x in stages(c).items() if x['s'] >= 1]
    typ = typ or (rng.choice(know) if know else 'T1')
    s, weak = stage(c, typ), weakest_step(c)
    if s >= 1 and weak:
        items += drill_items(c, weak, 2 if weak == 5 else 3, recent, set(know) | {typ})
    if s < 3:
        items.append(six_item(c, typ, recent))
    else:                                       # 主攻的在纸上做，屏幕上换一种学过的，练认题
        other = [k for k in know if k != typ]
        if other:
            items.append(six_item(c, rng.choice(other), recent))
    if s >= 2:
        items.append(_item('paper', new_question(c, typ, recent | {qkey(i['q']) for i in items}, noise=rng.random() < .5)))
    return items


def closed(it):
    """这道题走完了没有。答错的短题要重做一次才算走完，刷新页面也不会跳过讲解。"""
    return bool(it['st']['result']) and not it['st'].get('retry')


def save_quiz(c, qid, data):
    done = all(closed(i) for i in data['items'])
    c.execute('UPDATE quizzes SET data=?, done=? WHERE id=?', (dump(data), int(done), qid))
    return done


def start_quiz(c, kind, step=None):
    if kind == 'daily':
        r = c.execute("SELECT id FROM quizzes WHERE day=? AND kind='daily' AND done=0", (today(),)).fetchone()
        if r:
            return view_quiz(c, r['id'])
        items = build_daily(c)
    else:
        know = [k for k, x in stages(c).items() if x['s'] >= 1]
        items = drill_items(c, step or weakest_step(c) or rng.randint(1, 6), 6, _recent(c), know if len(know) >= 3 else None)
    cur = c.execute('INSERT INTO quizzes(day,kind,data) VALUES(?,?,?)', (today(), kind, dump({'items': items})))
    return view_quiz(c, cur.lastrowid)


def load_quiz(c, qid):
    r = c.execute('SELECT * FROM quizzes WHERE id=?', (qid,)).fetchone()
    if not r:
        raise UserError('没有找到这份练习。', 404)
    return json.loads(r['data'])


def load_item(c, qid, i, kinds):
    data = load_quiz(c, qid)
    if not 0 <= i < len(data['items']) or data['items'][i]['kind'] not in kinds:
        raise UserError('没有找到这道题。', 404)
    return data, data['items'][i]


def _plan(st):
    return [st['step']] if st.get('step') else st.get('plan') or [1, 2, 3, 4, 5, 6]


def view_item(i, it):
    q, st = it['q'], it['st']
    v = dict(i=i, kind=it['kind'], item=q['item'], name=ITEMS[q['item']]['name'], q=q['q'], unit=q.get('unit', ''), result=st['result'] if closed(it) else None, rule=q['rule'])
    if it['kind'] == 'short':
        v.update(opts=q['opts'], learn=None if st.get('retry') else st.get('learn'), lead=st.get('lead', ''), teach=st.get('teach') if st.get('retry') else None)
    elif it['kind'] in ('six', 'drill'):
        plan, pos = _plan(st), st.get('pos')
        v['steps'] = [dict(step=n, title=s['title'], micros=[six.public(m) for m in s['micros']]) for n, s in enumerate(q['steps'], 1) if n in plan]
        at = (pos or [plan[0]])[0]
        v.update(pos=pos, eq=q['eq'] if at >= 5 else '', drill=it['kind'] == 'drill', stage=st.get('stage', 1), expr=st.get('expr', ''), example=None if pos else st.get('example'))
        if at > 3 and 3 in plan:
            m = q['steps'][2]['micros'][0]
            v['pic'] = dict(m=six.public(m), v=m['ans'])
    else:
        v['photo'] = bool(st.get('photo'))
    return v


def view_quiz(c, qid):
    r = c.execute('SELECT * FROM quizzes WHERE id=?', (qid,)).fetchone()
    data = load_quiz(c, qid)
    return dict(id=qid, kind=r['kind'], done=bool(r['done']), items=[view_item(i, x) for i, x in enumerate(data['items'])])


# ---------- 作答 ----------

def _secs(v):
    try:
        return max(0.0, min(float(v or 0), 600.0))
    except (TypeError, ValueError):
        return 0.0


def answer_short(c, qid, i, val, hinted, secs):
    data, it = load_item(c, qid, i, ('short',))
    q, st = it['q'], it['st']
    if closed(it):
        raise UserError('这道题已经做完了。', 409)
    val = str(val if val is not None else '')[:40]
    if q['opts']:
        ok = val == q['ans']
    else:
        if num(val) is None:
            raise UserError('请填一个数。')
        ok = num(val) == num(q['ans'])
    st['tries'] += 1
    st['retry'] = False
    st['secs'] += _secs(secs)
    st['hinted'] = st['hinted'] or bool(hinted)
    name, out = ITEMS[q['item']]['name'], dict(ok=ok)
    if st['tries'] == 1:
        st['result'] = ('hint' if st['hinted'] or st.get('learn') else 'ok') if ok else 'wrong'
        add_event(c, q['item'], 'screen', st['result'], q['q'], f'q{qid}.{i}')
        if not ok:
            st.update(said=val, retry=True)
            out['explain'] = st['teach'] = [f'你的答案是 {val}。{q["why"]}', q['small'] or q['rule'], f'{q["sol"][0]}。接下来呢？']
            if not st.get('extra') and sum(bool(x['st'].get('extra')) for x in data['items']) < 2:      # 每天最多加 2 道
                more = _item('short', new_question(c, q['item'], {qkey(x['q']) for x in data['items']}), extra=True)
                at = next((k for k, x in enumerate(data['items']) if k > i and x['kind'] != 'short'), len(data['items']))
                data['items'].insert(at, more)
                out['added'] = True
    elif not ok:
        out['need_parent'] = _need_parent(c, q['item'])
    if ok or st['tries'] > 1:
        out.update(sol=q['sol'], ans=q['ans'])
    out['name'] = name
    save_quiz(c, qid, data)
    out['quiz'] = view_quiz(c, qid)
    return out


def _need_parent(c, item):
    n = c.execute("SELECT COUNT(*) FROM events WHERE item=? AND day=? AND result='wrong' AND kind='screen' AND undone=0", (item, today())).fetchone()[0]
    return n >= 2


def answer_six(c, qid, i, step, micro, val, hinted, secs):
    data, it = load_item(c, qid, i, ('six', 'drill'))
    q, st = it['q'], it['st']
    plan = _plan(st)
    pos = st.get('pos') or [plan[0], 0]
    if st['result'] or [step, micro] != pos:
        raise UserError('这一步已经做过了，请刷新页面。', 409)
    m = q['steps'][step - 1]['micros'][micro]
    rec = st['steps'].setdefault(str(step), dict(bad=0, hinted=False, shown=False, secs=0, here=0))
    ok, msg = six.check(m, val)
    rec['secs'] += _secs(secs)
    rec['hinted'] = rec['hinted'] or bool(hinted)
    out = dict(ok=ok, msg=msg)
    if not ok:
        rec['bad'] += 1
        rec['here'] += 1
        st['fail'] = dict(step=step, micro=micro, val=val if isinstance(val, (str, int, float)) else '', msg=msg)
        if rec['here'] >= 2:
            rec['shown'] = True
            out['solution'] = six.solution(m)
            out['small'] = ITEMS[q['item']]['small']
    if ok or rec['here'] >= 2:
        rec['here'] = 0
        go = micro + 1 + (six.skip(m, val) if ok else 0)
        st['expr'] = (str(val) if ok else m['canon']) if m['k'] == 'expr' else ''
        last = go >= len(q['steps'][step - 1]['micros'])
        if last:
            c.execute('INSERT INTO steps(day,step,type,ok,secs,ref) VALUES(?,?,?,?,?,?)', (today(), step, q['item'], int(not rec['bad'] and not rec['hinted']), rec['secs'], f'q{qid}.{i}'))
        if last and step == plan[-1]:
            recs = st['steps'].values()
            st['result'] = 'wrong' if any(x['shown'] for x in recs) else 'hint' if any(x['bad'] or x['hinted'] for x in recs) else 'ok'
            out.update(finished=True, result=st['result'], sol=q['sol'], ans=q['ans'], unit=q['unit'])
            if it['kind'] == 'six':
                stuck = next((int(k) for k in sorted(st['steps']) if st['steps'][k]['shown']), None) or next((int(k) for k in sorted(st['steps']) if st['steps'][k]['bad'] or st['steps'][k]['hinted']), 0)
                add_event(c, q['item'], 'screen', st['result'], q['q'] + (f'（卡在第 {stuck} 步：{STEPS[stuck - 1]}）' if stuck else ''), f'q{qid}.{i}')
                out['stuck'] = stuck
                _diagnose(c, q['item'], stuck)
                move_stage(c, q['item'], st['result'], st.get('stage', 1))
                if st['result'] == 'wrong':
                    out['need_parent'] = _need_parent(c, q['item'])
        else:
            pos = [plan[plan.index(step) + 1], 0] if last else [step, go]
        st['pos'] = pos
        out['pos'] = pos
    save_quiz(c, qid, data)
    return out


def hint_six(c, qid, i, step):
    _, it = load_item(c, qid, i, ('six', 'drill'))
    if not 1 <= step <= 6:
        raise UserError('没有这一步。')
    return dict(hint=it['q']['steps'][step - 1]['hint'])


def _diagnose(c, item, stuck):
    """考卷上空着的应用题，用这次六步的结果补上“卡在哪一步”。"""
    for r in c.execute("SELECT id,data FROM papers WHERE kind='school' AND status='done'").fetchall():
        d, hit = json.loads(r['data']), False
        for q in d['questions']:
            if q.get('item') == item and q.get('cause') == 'pending':
                q.update(cause='method' if stuck else 'unknown', step=stuck, note=f'补做时卡在第 {stuck} 步：{STEPS[stuck - 1]}' if stuck else '补做时六步都会，考试时没写')
                hit = True
        if hit:
            c.execute('UPDATE papers SET data=? WHERE id=?', (dump(d), r['id']))


def flag(c, qid, i):
    """孩子说题目有问题：先跳过，等家长判断。已经答错的先照算，免得用它抹掉错题。"""
    data, it = load_item(c, qid, i, ('short', 'six', 'drill', 'paper'))
    st = it['st']
    st.update(result=st['result'] or 'flag', retry=False, flagged=True)
    save_quiz(c, qid, data)


def flag_done(c, qid, i, bad):
    """bad 为真：题目确实有问题，这道题的记录全部作废。为假：题目没问题；做到一半跳过的应用题按已经做错的算。"""
    data, it = load_item(c, qid, i, ('short', 'six', 'drill', 'paper'))
    st, ref = it['st'], f'q{qid}.{i}'
    if not st.get('flagged'):
        raise UserError('这道题已经处理过了。', 409)
    if bad:
        void(c, ref)
        c.execute('DELETE FROM steps WHERE ref=?', (ref,))
    elif st['result'] == 'flag' and it['kind'] == 'six' and any(x['bad'] for x in st['steps'].values()):
        st['result'] = 'wrong'
        add_event(c, it['q']['item'], 'screen', 'wrong', it['q']['q'] + '（做错后跳过）', ref)
    st.update(flagged=False, flag_done='bad' if bad else 'fine')
    save_quiz(c, qid, data)


def explain_more(qid, i):
    """换个说法讲。应用题讲他卡住的那一步。"""
    with tx() as c:
        _, it = load_item(c, qid, i, ('short', 'six', 'drill'))
    q, st = it['q'], it['st']
    if it['kind'] == 'short':
        if st['tries'] < 1:
            raise UserError('先自己做一次，再听讲解。')
        return ai.explain(q, st.get('said', ''), scope=settings.scope(q['item']))
    f = st.get('fail')
    if not f:
        raise UserError('先自己做一次，再听讲解。')
    s = q['steps'][f['step'] - 1]
    m = s['micros'][f['micro']]
    right = six.solution(m)
    return ai.explain(dict(q=q['q'], ans=q['ans'], sol=[f'{s["title"]}：{right}' if isinstance(right, str) else m['why']], why=f['msg'], small=ITEMS[q['item']]['small'], rule=q['rule']), str(f['val']), first=f['msg'], scope=settings.scope(q['item']))


# ---------- 公式快练 ----------

def cards(c, n=10):
    pts = [x for x in ITEMS.values() if x['card']]
    seen = {}
    for r in c.execute('SELECT item,ok FROM cards ORDER BY id'):
        seen.setdefault(r['item'], []).append(r['ok'])
    lib = {r['code']: r for r in library(c)}

    def key(x):
        h = seen.get(x['code'], [])[-3:]
        return (sum(h), -lib[x['code']]['priority'], rng.random())
    out = []
    for x in sorted(pts, key=key)[:n]:
        opts = [x['card']['right']] + x['card']['wrongs']
        rng.shuffle(opts)
        out.append(dict(item=x['code'], name=x['name'], q=x['card']['q'], opts=opts, ans=x['card']['right'], rule=x['rule'], small=x['small']))
    return out


def card_done(c, item, ok, secs):
    if item not in ITEMS:
        raise UserError('没有这个考点。', 404)
    c.execute('INSERT INTO cards(day,item,ok,secs) VALUES(?,?,?,?)', (today(), item, int(bool(ok)), _secs(secs)))


# ---------- 首页 ----------

def home(c):
    lib = library(c)
    d = c.execute("SELECT id,done,data FROM quizzes WHERE day=? AND kind='daily' ORDER BY id DESC LIMIT 1", (today(),)).fetchone()
    prog = None
    if d:
        its = json.loads(d['data'])['items']
        prog = dict(done=bool(d['done']), n=len(its), did=sum(closed(i) for i in its))
    days = [r[0] for r in c.execute("SELECT DISTINCT day FROM quizzes WHERE data LIKE '%\"result\": \"%' ORDER BY day DESC LIMIT 60")]
    return dict(today=prog, days=len(days), steps=step_status(c), learned=[r['name'] for r in lib if r['level'] is not None and r['level'] >= 3],
                growing=[r['name'] for r in lib if r['level'] in (1, 2)], box=setting(c, 'box', '□'))


def week(c):
    """最近 7 次练习：用了多久、做了几题、纸笔题交了没有。给家长看题量合不合适。"""
    out = {}
    for r in c.execute("SELECT day,data FROM quizzes WHERE kind IN ('daily','drill') ORDER BY id DESC LIMIT 60"):
        o = out.setdefault(r['day'], dict(day=r['day'], secs=0, n=0, ok=0, paper=''))
        for it in json.loads(r['data'])['items']:
            st = it['st']
            if it['kind'] == 'paper':
                o['paper'] = {'sent': '交了', 'graded': '交了', 'skip': '没做'}.get(st['result'], '没做')
                continue
            o['secs'] += st['secs'] + sum(x['secs'] for x in st['steps'].values())
            o['n'] += closed(it)
            o['ok'] += st['result'] == 'ok'
    return [dict(o, mins=round(o['secs'] / 60)) for o in out.values() if o['n']][:7]


# ---------- 纸笔题 ----------

def paper_photo(c, qid, i, name):
    data, it = load_item(c, qid, i, ('paper',))
    seq = it['st'].get('seq') or (c.execute('SELECT MAX(id) FROM events').fetchone()[0] or 0) + .5     # 记下交上来的时间，晚几天批改也按这时算
    it['st'].update(photo=name, result='sent', ai=None, ai_error='', seq=seq, day=it['st'].get('day') or today())
    save_quiz(c, qid, data)


def paper_skip(c, qid, i):
    data, it = load_item(c, qid, i, ('paper',))
    it['st']['result'] = it['st']['result'] or 'skip'
    save_quiz(c, qid, data)


def paper_grade(qid, i):
    with tx() as c:
        _, it = load_item(c, qid, i, ('paper',))
    res, err = None, ''
    try:
        res = ai.grade_one(config.DATA / 'photos' / it['st']['photo'], it['q'])
        res['ok'] = num(res['final']) == num(it['q']['ans'])          # 对错由程序比较
    except ai.AIError as e:
        err = str(e)
    except Exception:
        log.exception('paper grade')
        err = '自动批改没有成功，请直接看照片批改。'
    with tx() as c:
        data, it = load_item(c, qid, i, ('paper',))
        it['st'].update(ai=res, ai_error=err)
        save_quiz(c, qid, data)


def paper_reread(c, qid, i):
    data, it = load_item(c, qid, i, ('paper',))
    if it['st']['result'] != 'sent' or not it['st'].get('ai_error'):
        raise UserError('这道题不用重新识读。', 409)
    it['st']['ai_error'] = ''
    save_quiz(c, qid, data)


def paper_list(c):
    out = []
    for r in c.execute("SELECT id,day,data FROM quizzes ORDER BY id DESC LIMIT 90"):
        for i, it in enumerate(json.loads(r['data'])['items']):
            st, q = it['st'], it['q']
            if it['kind'] == 'paper' and st['result'] in ('sent', 'graded'):
                out.append(dict(quiz=r['id'], i=i, day=r['day'], q=q['q'], eq=q['eq'], sol=q['sol'], ans=q['ans'], unit=q['unit'], name=ITEMS[q['item']]['name'],
                                photo=st.get('photo'), ai=st.get('ai'), ai_error=st.get('ai_error', ''), graded=st['result'] == 'graded', mark=st.get('mark')))
            if st.get('flagged') or st.get('flag_done'):
                out.append(dict(quiz=r['id'], i=i, day=r['day'], q=q['q'], opts=q.get('opts'), ans=q['ans'], unit=q['unit'], sol=q['sol'], name=ITEMS[q['item']]['name'], flagged=True, graded=not st.get('flagged'), verdict=st.get('flag_done', '')))
    return out


def paper_confirm(c, qid, i, result, step):
    if result not in ('ok', 'hint', 'wrong', 'slip'):
        raise UserError('请选择批改结果。')
    data, it = load_item(c, qid, i, ('paper',))
    q, st, ref = it['q'], it['st'], f'q{qid}.{i}'
    seq, day = void(c, ref)
    if seq is None:
        seq, day = st.get('seq'), st.get('day')
    st.update(result='graded', mark=dict(result=result, step=step))
    if result == 'slip':
        add_event(c, 'H2', 'paper', 'wrong', '纸笔题抄错或没算完：' + q['q'], ref, day=day, seq=seq)
    add_event(c, q['item'], 'paper', result, q['q'] + (f'（卡在第 {step} 步：{STEPS[step - 1]}）' if 1 <= step <= 6 else ''), ref, day=day, seq=seq)
    if result != 'slip':
        _diagnose(c, q['item'], step if 1 <= step <= 6 else 0)
    if result == 'wrong' and stage(c, q['item']) >= 3:
        move_stage(c, q['item'], 'wrong')
    save_quiz(c, qid, data)


# ---------- 小卷 ----------

def mini_create(c, full=False, mins=0):
    """小卷 10 题：只考练过的，再混几道会做的。整卷 22 题、满分 100：按考卷的样子出，不管练没练过。"""
    lib, t, recent, prac = [r for r in library(c) if r['kind'] in ('point', 'type')], today(), _recent(c), practice(c)
    if full:
        rng.shuffle(lib)
        lib.sort(key=lambda r: -r['lost'])
        calc = [r['code'] for r in lib if r['kind'] == 'point' and r['code'] <= 'P09'][:8]
        idea = [r['code'] for r in lib if r['kind'] == 'point' and r['code'] > 'P09'][:8]
        types = [r['code'] for r in lib if r['kind'] == 'type'][:6]
        picked = sorted(calc) + sorted(idea) + sorted(types)
        score = [4] * 16 + [6] * 6
    else:
        known = [r['code'] for r in lib if (r['level'] or 0) >= 3]
        rng.shuffle(known)
        due = [r['code'] for r in lib if r['due'] and r['due'] <= t and r['code'] in prac][:2]
        top = [r['code'] for r in lib if r['priority'] > 0 and r['code'] in prac and r['code'] not in due]
        types = [k for k in top if k[0] == 'T'][:3]
        picked = types + [k for k in top if k[0] != 'T'][:6 - len(types)] + due
        picked += [k for k in known if k not in picked][:2]
        rest = [r['code'] for r in lib if r['code'] not in picked]              # 刚开始练过的不够 10 个，先用会做的、基础的补
        rest.sort(key=lambda k: (k not in prac, k not in known, ITEMS[k]['kind'] == 'type', ITEMS[k]['ease'], rng.random()))
        picked = (picked + rest)[:10]
        picked.sort(key=lambda k: (k[0] == 'T', k not in known))
        score = [1] * 10
    qs = []
    for k, n in zip(picked, score):
        qs.append(dict(new_question(c, k, recent | {qkey(x) for x in qs}, noise=rng.random() < .4), mark=None, full=n, new=k not in prac))
    name = '整卷' if full else '小卷'
    n = c.execute("SELECT COUNT(*) FROM papers WHERE kind='mini' AND title LIKE ?", (name + '%',)).fetchone()[0] + 1
    cur = c.execute("INSERT INTO papers(kind,title,status,day,data) VALUES('mini',?,'open',?,?)", (f'{name} {n}', t, dump(dict(images=[], questions=qs, full=full, mins=mins))))
    return cur.lastrowid


def save_paper_questions(c, pid, data):
    c.execute('UPDATE papers SET data=? WHERE id=?', (dump(data), pid))


def get_paper(c, pid, kind=None):
    r = c.execute('SELECT * FROM papers WHERE id=?', (pid,)).fetchone()
    if not r or (kind and r['kind'] != kind):
        raise UserError('没有找到这份卷子。', 404)
    return dict(r, data=json.loads(r['data']))


def mini_view(c, pid):
    p = get_paper(c, pid, 'mini')
    keep = ('item', 'kind', 'q', 'opts', 'unit', 'ans', 'sol', 'mark', 'ai', 'full')
    return dict(id=pid, title=p['title'], status=p['status'], error=p['error'], day=p['day'], images=p['data']['images'], full=bool(p['data'].get('full')), mins=p['data'].get('mins', 0), used=p['data'].get('used'),
                questions=[dict({k: q.get(k) for k in keep}, name=ITEMS[q['item']]['name']) for q in p['data']['questions']])


def mini_read(pid):
    with tx() as c:
        p = get_paper(c, pid, 'mini')
    err, res = '', {}
    try:
        res = ai.grade_many([config.DATA / 'photos' / n for n in p['data']['images']], p['data']['questions'])
    except ai.AIError as e:
        err = str(e)
    except Exception:
        log.exception('mini read')
        err = '自动批改没有成功，请直接看卷子批改。'
    with tx() as c:
        p = get_paper(c, pid, 'mini')
        for i, q in enumerate(p['data']['questions']):
            a = res.get(i)
            if a:
                f = str(a.get('final') or '')
                a['ok'] = (f.strip() == q['ans']) if q.get('opts') else (num(f) is not None and num(f) == num(q['ans']))
                q['ai'] = a
        c.execute('UPDATE papers SET data=?, status=?, error=? WHERE id=?', (dump(p['data']), 'open' if p['status'] == 'reading' else p['status'], err, pid))


def mini_confirm(c, pid, marks, used=None):
    p = get_paper(c, pid, 'mini')
    qs = p['data']['questions']
    if len(marks) != len(qs) or any(m.get('result') not in ('ok', 'wrong', 'blank', 'notime', 'copy', 'unfinished') for m in marks):
        raise UserError('还有题目没有批改。')
    ref = f'p{pid}'
    seq, day = void(c, ref)
    old = dict(ref=ref, seq=seq, day=day)
    p['data']['used'] = used
    for q, m in zip(qs, marks):
        res = m['result']
        step = int(m.get('step') or 0)
        q['mark'] = dict(result=res, step=step)
        if res in ('copy', 'unfinished'):
            add_event(c, 'H1' if res == 'copy' else 'H2', 'mini', 'wrong', f'{p["title"]}：{q["q"]}', **old)
            add_event(c, q['item'], 'mini', 'slip', f'{p["title"]}：{q["q"]}', **old)
        elif res != 'notime':
            tail = f'（卡在第 {step} 步：{STEPS[step - 1]}）' if q['kind'] == 'six' and 1 <= step <= 6 and res != 'ok' else ''
            add_event(c, q['item'], 'mini', 'ok' if res == 'ok' else 'wrong', f'{p["title"]}：{q["q"]}{tail}', **old)
    c.execute("UPDATE papers SET status='done', data=? WHERE id=?", (dump(p['data']), pid))


# ---------- 录学校考卷 ----------

CAUSES = ('none', 'method', 'copy', 'unfinished', 'pending', 'unknown')


def clean_question(q):
    def s(k, n):
        return str(q.get(k) or '')[:n]

    def f(k, d):
        try:
            return max(0.0, min(float(q.get(k)), 100.0))
        except (TypeError, ValueError):
            return d
    full = f('full', 1.0)
    return dict(no=s('no', 30), section=s('section', 30), text=s('text', 1500), student=s('student', 600), fix=s('fix', 600), answer=s('answer', 200), note=s('note', 120),
                full=full, got=min(f('got', full), full), item=q.get('item') if q.get('item') in ITEMS else '',
                cause=q.get('cause') if q.get('cause') in CAUSES else 'none', step=int(f('step', 0)) if 0 <= f('step', 0) <= 6 else 0,
                pen=s('pen', 10), fix_ok=q.get('fix_ok') if isinstance(q.get('fix_ok'), bool) else None, unsure=[str(u)[:200] for u in (q.get('unsure') or [])][:6])


def school_create(c, images):
    cur = c.execute("INSERT INTO papers(kind,title,status,day,data) VALUES('school','正在识读的考卷','reading',?,?)", (today(), dump(dict(images=images, questions=[]))))
    return cur.lastrowid


def school_read(pid):
    """后台识读：每页先抄写，再合起来分析。"""
    with tx() as c:
        p = get_paper(c, pid, 'school')
    try:
        pages = [None] * len(p['data']['images'])
        errs = []

        def one(k, name):
            try:
                pages[k] = ai.read_page(config.DATA / 'photos' / name)
            except ai.AIError as e:
                errs.append(f'第 {k + 1} 张：{e}')
            except Exception:
                log.exception('read page')
                errs.append(f'第 {k + 1} 张没有读成功，请重拍。')
        ts = [threading.Thread(target=one, args=x) for x in enumerate(p['data']['images'])]
        [t.start() for t in ts], [t.join() for t in ts]
        if errs:
            raise ai.AIError(' '.join(errs))
        raw = [q for g in pages for q in g['questions']]
        info = ai.analyse(raw)
        out = []
        for i, q in enumerate(raw):
            a = info.get(i, {})
            q = dict(q, **{k: a.get(k) for k in ('answer', 'item', 'fix_ok', 'cause', 'step', 'note')})
            q['full'] = q.get('full') or 1
            wrong = q.get('pen') == 'cross' or (q.get('pen') != 'tick' and q.get('cause') not in (None, 'none'))
            q['got'] = 0 if wrong else q['full']
            if not wrong:
                q.update(cause='none', step=0, note='')
            elif not str(q.get('student') or '').strip():
                q['cause'] = 'pending'
            elif q.get('cause') in (None, 'none'):
                q['cause'] = 'unknown'
            if q.get('pen') == 'unclear':
                q.setdefault('unsure', []).append('红笔的勾叉没有看清')
            q = clean_question(q)
            if q['got'] < q['full'] and q['cause'] == 'none':
                q['cause'] = 'unknown'
            out.append(q)
        title = next((g['title'] for g in pages if g['title']), '') or '学校考卷'
        state, err = 'draft', ''
    except ai.AIError as e:
        out, title, state, err = [], '没有读成功的考卷', 'error', str(e)
    except Exception:
        log.exception('school read')
        out, title, state, err = [], '没有读成功的考卷', 'error', '识读时出错了，请重试。'
    with tx() as c:
        p = get_paper(c, pid, 'school')
        p['data']['questions'] = out
        c.execute('UPDATE papers SET title=?, status=?, error=?, data=? WHERE id=?', (title, state, err, dump(p['data']), pid))


def school_save(c, pid, body, confirm):
    p = get_paper(c, pid, 'school')
    if p['status'] not in ('draft', 'done'):
        raise UserError('这份卷子还不能修改。', 409)
    qs = [clean_question(q) for q in body.get('questions') or [] if isinstance(q, dict)]
    if not qs:
        raise UserError('卷子里没有题目。')
    actual = body.get('actual')
    actual = float(actual) if isinstance(actual, (int, float)) else None
    title = (str(body.get('title') or '').strip() or p['title'])[:60]
    if confirm:
        for q in qs:
            if q['got'] < q['full'] and q['cause'] not in ('copy', 'unfinished') and not q['item']:
                q['item'] = 'Z0'                    # 不属于现有考点的，先归到一起，不挡住整张卷
            if q['got'] < q['full'] and q['cause'] == 'none':
                q['cause'] = 'unknown'
        book_paper(c, pid, title, qs, p['day'])
    p['data']['questions'] = qs
    c.execute('UPDATE papers SET title=?, actual=?, status=?, data=? WHERE id=?', (title, actual, 'done' if confirm else p['status'], dump(p['data']), pid))


def by_luck(q):
    """选择题、判断题做对，可能是猜的。"""
    return bool(re.match(r'\s*(选择|判断)', q['no'] + ' ' + q.get('section', '')) or re.search('选择|判断', q.get('section', ''))
                or re.match(r'\s*[A-DＡ-Ｄ√×✓✗对错](?![A-Za-z0-9])', q['student']))


def book_paper(c, pid, title, qs, day):
    """把一张考卷记进错题库。同一考点在一张卷里只记一条；重新入库时替换旧的，并放回原来的先后位置。"""
    ref = f'p{pid}'
    seq, _ = void(c, ref)
    lost, right = {}, {}
    for q in qs:
        miss = q['full'] - q['got']
        key = {'copy': 'H1', 'unfinished': 'H2'}.get(q['cause'], q['item']) if miss > 0 else q['item']
        if miss > 0:
            lost.setdefault(key, [0, []])
            lost[key][0] += miss
            lost[key][1].append(q['no'])
        elif key:
            right.setdefault(key, []).append(q)
    for k, (n, nos) in lost.items():
        add_event(c, k, 'school', 'wrong', f'{title}：{"、".join(nos)}，丢 {n:g} 分', ref, n, day, seq)
    for k, a in right.items():
        if k not in lost:
            add_event(c, k, 'school', 'maybe' if all(by_luck(q) for q in a) else 'ok', f'{title}：{"、".join(q["no"] for q in a)} 做对', ref, 0, day, seq)


def upgrade(c):
    """从旧版升级：考卷按新规则重算一次；没做完的旧练习收起来，它带来的记录都保留。只做一次。"""
    if setting(c, 'data_ver') == '2':
        return
    for r in c.execute("SELECT id,title,day,data FROM papers WHERE kind='school' AND status='done' ORDER BY id").fetchall():
        book_paper(c, r['id'], r['title'], json.loads(r['data'])['questions'], r['day'])
    c.execute("UPDATE quizzes SET kind='old' WHERE kind='daily' AND done=0 AND data NOT LIKE '%\"sent\"%'")
    put_setting(c, 'data_ver', '2')


def recover(c):
    """上次关机时正在识读的，不会自己继续，改成可以重试。"""
    msg = '上次识读中断了，请重试。'
    c.execute("UPDATE papers SET status=CASE kind WHEN 'mini' THEN 'open' ELSE 'error' END, error=? WHERE status='reading'", (msg,))
    for r in c.execute("SELECT id,data FROM quizzes WHERE data LIKE '%\"sent\"%'").fetchall():
        d = json.loads(r['data'])
        for it in d['items']:
            if it['st']['result'] == 'sent' and not it['st'].get('ai') and not it['st'].get('ai_error'):
                it['st']['ai_error'] = msg
        c.execute('UPDATE quizzes SET data=? WHERE id=?', (dump(d), r['id']))


def papers(c, kind):
    out = []
    for r in c.execute('SELECT * FROM papers WHERE kind=? ORDER BY id DESC', (kind,)):
        qs = json.loads(r['data'])['questions']
        o = dict(id=r['id'], title=r['title'], status=r['status'], day=r['day'], error=r['error'], n=len(qs))
        if kind == 'school':
            o.update(full=sum(q['full'] for q in qs), got=sum(q['got'] for q in qs), actual=r['actual'])
        elif r['status'] == 'done':
            res = [(q['mark'] or {}).get('result') for q in qs]
            d = json.loads(r['data'])
            o.update(right=res.count('ok'), blank=res.count('blank') + res.count('notime'), full=bool(d.get('full')), used=d.get('used'), score=sum(q.get('full', 1) for q, x in zip(qs, res) if x == 'ok'),
                     new=[sum(1 for q, x in zip(qs, res) if q.get('new') and x == 'ok'), sum(1 for q in qs if q.get('new'))])
        out.append(o)
    return out


# ---------- 新故事 ----------

def refill(grp):
    """让 DeepSeek 想新场景。只收名字和单位，拼成题后再让它只看题目做一遍，答案一致才收。"""
    if grp not in six.SCENES:
        raise UserError('没有这种题型。')
    good = 0
    code = {'mul': 'T1', 'sum': 'T3', 'avg': 'T4'}[grp]
    base = dict(mul=dict(lo=8, hi=30, n=[2, 3, 4], dec=False), sum=dict(p1=['8.5', '12.5', '6.8'], p2=['3.2', '4.5', '2.6'], q=[3, 9]), avg=dict(base=[60, 150]))[grp]
    for names in ai.scenes(grp, six.SCENES[grp][0]):
        sc = {k: str(names.get(k) or '').strip() for k in six.SCENE_KEYS[grp]}
        vals = list(sc.values())
        if any(not 1 <= len(v) <= 8 or any(ch in v for ch in '，。？0123456789<>□') for v in vals) or vals[0] == vals[1]:
            continue
        q = six.make(code, rng, {grp: [dict(base, **sc)]}, **({'reverse': True} if grp == 'mul' else {}))
        if six.verify(q) and num(ai.solve(q['q'])) == num(q['ans']):
            with tx() as c:
                good += c.execute('INSERT OR IGNORE INTO scenes(grp,data) VALUES(?,?)', (grp, dump(dict(base, **sc)))).rowcount
    return good
