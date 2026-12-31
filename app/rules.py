"""级别、优先分和复习日期。纯函数：同样的记录永远算出同样的结果，撤销靠重算。"""
from datetime import date, timedelta

LEVELS = ['不会', '有提示会', '自己会', '隔天会', '混卷会']
COEF = [1, .8, .5, .2, 0]
EASE = {'A': 1, 'B': .6, 'C': .3}
EASE_NAME = {'A': '先拿', 'B': '再拿', 'C': '最后'}
GAPS = [1, 3, 7, 14]
START = {'level': None, 'lost': 0.0, 'wrongs': 0, 'gap': 0, 'due': None, 'ok_day': None, 'prev_ok': None}


def _due(s, day, gap):
    s['gap'] = max(0, min(gap, len(GAPS) - 1))
    s['due'] = (day + timedelta(days=GAPS[s['gap']])).isoformat()


def apply(state, ev, screen_cap=4):
    """ev: {kind, result, lost, day}
    kind   school 学校考卷 | mini 小卷 | paper 纸笔练习 | screen 屏幕练习
    result ok | hint | wrong | slip(抄错、没算完，不降级) | maybe(考卷上的选择判断题做对，可能是猜的)
    ok_day 最近一次自己做对的日子，prev_ok 再往前一次；两个日子不同，才算“隔天又做对”
    screen_cap 屏幕练习最高能升到的级别（应用题只能到“自己会”，再往上要靠纸笔）
    """
    s = dict(state)
    day = date.fromisoformat(ev['day'])
    lv, kind, res = s['level'], ev['kind'], ev['result']
    if kind == 'school':
        s['lost'] = ev.get('lost', 0) + s['lost'] / 2
        if res == 'wrong':
            s.update(level=0, gap=0, due=None, ok_day=None, prev_ok=None)
        elif res == 'ok':                 # 考卷上只对一次，还不能算完全会
            s['level'] = 3 if lv is None else min(lv + 1, 4)
            s['ok_day'] = ev['day']
            _due(s, day, 2 if lv is None else s['gap'] + 1)
        elif res == 'maybe':
            if lv is None:
                s.update(level=2, ok_day=ev['day'])
                _due(s, day, 0)
        elif lv is None:
            s['level'] = 1
        return s
    cur = 0 if lv is None else lv
    if res == 'wrong':
        s['level'] = max(cur - 1, 0)
        s['wrongs'] += 1
        s['ok_day'] = s['prev_ok'] = None
        _due(s, day, 0)
    elif res == 'hint':
        s['level'] = max(cur, 1)
        _due(s, day, 0)
    elif res == 'ok':
        cap = {'mini': 4, 'paper': 3}.get(kind, min(3, screen_cap))
        nxt = cur + 1
        first_today = s['ok_day'] != ev['day']
        if first_today:
            s['prev_ok'], s['ok_day'] = s['ok_day'], ev['day']
        if nxt == 3 and not s['prev_ok']:
            nxt = 2                       # 当天做得再多，也不算“隔天会”
        s['level'] = max(cur, min(nxt, cap))
        if first_today:
            _due(s, day, s['gap'] + 1 if s['due'] and s['due'] <= ev['day'] else s['gap'])
    elif lv is None:
        s['level'] = 1
    return s


def priority(s, ease, today):
    if s['level'] is None:
        return 0.0
    due = 2 if s['due'] and s['due'] <= today else 0
    return round((s['lost'] + min(s['wrongs'], 3)) * COEF[s['level']] * EASE[ease] + due, 2)


def step_passed(rows):
    """单步过关：最近 8 次对 7 次，至少 3 种题型，且不是同一天做的。rows 从新到旧。"""
    r = rows[:8]
    return (len(r) == 8 and sum(x['ok'] for x in r) >= 7 and len({x['type'] for x in r}) >= 3
            and len({x['day'] for x in r}) >= 2)
