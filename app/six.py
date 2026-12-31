"""应用题六步。一道题由“骨架（数字和关系）＋场景（名字和单位）＋说法”拼成，答案由程序算出。

每一步是若干个小问：
  choice 点选    input 填数    tiles 拼等式    pic 画图（选份数、贴数字、描边）    expr 自己写这一步的算式
traps 是常见错法：按“算出来的数”辨认，所以换个写法也认得出。
"""
import math
import random
import re
from fractions import Fraction as F

from .catalog import ITEMS, STEPS
from .expr import ExprError, balanced, fmt, num, tokens, value

# 场景：名字和单位可以由 DeepSeek 扩充，数字范围和关系始终由程序控制
SCENES = {
    'mul': [
        dict(a='冰丝带', b='鸟巢', m='建筑面积', u='公顷', lo=6, hi=9, n=[3, 4], dec=True),
        dict(a='科技书', b='故事书', m='本数', u='本', lo=12, hi=40, n=[2, 3, 4], dec=False),
        dict(a='小船', b='大船', m='载重量', u='吨', lo=3, hi=9, n=[4, 5, 6], dec=True),
        dict(a='白兔', b='灰兔', m='只数', u='只', lo=8, hi=30, n=[2, 3, 5], dec=False),
        dict(a='足球', b='跳绳', m='个数', u='个', lo=9, hi=25, n=[3, 4, 5], dec=False),
        dict(a='排骨', b='牛肉', m='每千克价钱', u='元', lo=20, hi=32, n=[2, 3], dec=True),
    ],
    'sum': [
        dict(x='钢笔', y='笔记本', cx='支', cy='本', p1=['8.5', '12.5', '6.8'], p2=['3.2', '4.5', '2.6'], q=[3, 9]),
        dict(x='苹果', y='梨', cx='千克', cy='千克', p1=['7.6', '9.8', '8.4'], p2=['4.5', '5.2', '3.8'], q=[2, 8]),
        dict(x='成人票', y='儿童票', cx='张', cy='张', p1=['45', '60', '38'], p2=['22.5', '30', '19'], q=[2, 6]),
        dict(x='峰时电', y='谷时电', cx='千瓦时', cy='千瓦时', p1=['0.617', '0.6'], p2=['0.307', '0.3'], q=[4, 20], ten=True),
    ],
    'avg': [
        dict(s='大卖场', v='卖出', t='空调', u='台', base=[120, 240]),
        dict(s='图书馆', v='借出', t='图书', u='本', base=[60, 150]),
        dict(s='早餐店', v='卖出', t='牛奶', u='箱', base=[30, 80]),
        dict(s='面包房', v='做出', t='面包', u='个', base=[80, 200]),
    ],
}
SCENE_KEYS = {'mul': ('a', 'b', 'm', 'u'), 'sum': ('x', 'y', 'cx', 'cy'), 'avg': ('s', 'v', 't', 'u')}
TYPE_SCENE = {'T1': 'mul', 'T2': 'mul', 'T3': 'sum', 'T4': 'avg'}


def choice(q, right, wrongs, why):
    return dict(k='choice', q=q, opts=[right] + [w for w in dict.fromkeys(wrongs) if w != right], ans=right, why=why)


def inp(q, ans, why, traps=(), ask=''):
    """ask：撤掉提示以后，这一步改问什么。"""
    return dict(k='input', q=q, ans=fmt(ans), why=why, ask=ask, traps=_traps(ans, traps))


def _traps(right, traps):
    return [[str(F(v)), msg] for v, msg in traps if F(v) != F(right)]


def tiles(canon, chips, ans, why, must=(), traps=()):
    """must：题里必须用上的数。份数和“除以 2”里的数不算，因为“− 7 × 2”也可以写成“− 7 − 7”。"""
    return dict(k='tiles', q='顺着题目的意思，写出等式。不知道的数用 □。', canon=canon, chips=list(dict.fromkeys(chips)), ans=fmt(ans), why=why,
                must=[str(x) for x in must], traps=_traps(ans, traps))


def pic(shape, ans, chips, why, **kw):
    return dict(k='pic', q=kw.pop('q', '照题目把图画出来，再把数字贴上去。'), shape=shape, ans=ans, chips=list(dict.fromkeys(chips)), why=why, **kw)


LONE, INSIDE = '□ 单独在一边，直接算', '□ 夹在算式里，要倒推'
ASK = '看问号前面，或者“求”字后面。'


def where(lone):
    return choice('□ 在哪里？', LONE if lone else INSIDE, [INSIDE if lone else LONE], '看等号两边。□ 自己占一边，就直接算；旁边还有别的数，就要倒推。')


def last(right, wrongs, why):
    return choice('正着算，最后一步是什么？', right, wrongs, why)


def pack(code, text, ask, unit, answer, eq, box, work, s1, s2, s3, s4, s5, s6, hints, extra=None):
    """extra：(多余条件的句子, 里面的数)。放在题目最前面，第 2 步多问一句“哪个数用不到”。"""
    if extra:
        line, n = extra
        used = [t for t in dict.fromkeys(re.findall(r'\d+(?:\.\d+)?', text)) if t != n]
        text = line + text
        s2 = s2 + [choice('题里哪个数用不到？', n, used[:3], f'{n} 和问题没有关系，先划掉它。')]
        for m in s3 + s4:
            m['chips'].insert(1, n)
            m['noise'] = n
    for st in (s1, s2, s3, s4, s5, s6):
        for m in st:
            if m['k'] == 'choice':
                random.Random(text + m['q']).shuffle(m['opts'])
    return dict(kind='six', item=code, q=text, ask=ask, unit=unit, ans=fmt(answer), eq=eq, box=fmt(box), sol=work, small=ITEMS[code]['small'],
                rule=ITEMS[code]['rule'], steps=[dict(title=t, hint=h, micros=m) for t, h, m in zip(STEPS, hints, (s1, s2, s3, s4, s5, s6))])


def _extra(r, on, options, avoid):
    """从几句多余条件里选一句，数字不能和题里的数相同。options：(带 # 的句子, 最小, 最大)"""
    if not on:
        return None
    line, lo, hi = r.choice(options)
    n = r.choice([x for x in range(lo, hi + 1) if str(x) not in {str(a) for a in avoid}])
    return line.replace('#', str(n)), str(n)


def _mul(code, r, sc, reverse, noise):
    more = code == 'T1'
    n = r.choice(sc['n'])
    A = F(r.randint(sc['lo'] * 10, sc['hi'] * 10), 10) if sc['dec'] and r.random() < .5 else F(r.randint(sc['lo'], sc['hi']))
    e = F(r.randint(11, 39), 10) if sc['dec'] else F(r.randint(2, min(9, sc['lo'] - 1)))
    if e >= A:
        e = A / 2 if (A / 2 * 10).denominator == 1 else F(1)
    B = A * n + e if more else A * n - e
    a, b, m, u = sc['a'], sc['b'], sc['m'], sc['u']
    w, sign, back = ('多', '＋', '−') if more else ('少', '−', '＋')
    fA, fB, fe = fmt(A), fmt(B), fmt(e)
    of = '' if m[0] == '每' else '的'                  # “排骨每千克价钱”，不说“排骨的每千克价钱”
    na, nb = f'{a}{of}{m}', f'{b}{of}{m}'
    has = m in ('本数', '只数', '个数', '数量')
    ta, tb, be = (a, b, '有') if has else (na, nb, '是')
    given, gv, goal = (tb, fB, ta) if reverse else (ta, fA, tb)
    way = r.randrange(3)
    one = f'“比{a}的 {n} 倍”，“比”后面的{a}是 1 份。'
    rel = f'{b if has or not reverse else ""}比{a}的 {n} 倍{"还多" if more else "少"} {fe} {u}'
    if not reverse and not has:
        rel = f'{nb}比{a}的 {n} 倍{"还多" if more else "少"} {fe} {u}'
    if way == 0:
        text = f'{given}{be} {gv} {u}，{rel}。{goal}{be}多少{u}？'
        if reverse and has:
            text = f'{given}{be} {gv} {u}，比{a}的 {n} 倍{"还多" if more else "少"} {fe} {u}。{goal}{be}多少{u}？'
    elif way == 1:
        text = f'{a}{m}的 {n} 倍再{"添上" if more else "去掉"} {fe} {u}，就和{nb}相等。{given}{be} {gv} {u}，{goal}{be}多少{u}？'
        one = f'“{a}……的 {n} 倍”，{a}是 1 份。'
    else:
        text = f'{goal}{be}多少{u}？已经知道{given}{be} {gv} {u}，{nb if not has else b}比{a}的 {n} 倍{"还多" if more else "少"} {fe} {u}。'
    big = f'你把{b}乘了 {n}。{b}是 {n} 份再{w} {fe}，要乘 {n} 的是 1 份，也就是{a}。'
    flip = f'{b}比 {n} 份{"多" if more else "少"} {fe}，所以 {n} 份要{"加上" if more else "减去"} {fe} 才是{b}。'
    if reverse:
        eq, ask, ans = f'□ × {n} {sign} {fe} ＝ {fB}', na, A
        mid = B - e if more else B + e
        work = [f'{fB} {back} {fe} ＝ {fmt(mid)}', f'{fmt(mid)} ÷ {n} ＝ {fA}（{u}）']
        early = f'你先做了除法。正着算，最后一步是{"加" if more else "减"} {fe}，所以倒推时要先{"减" if more else "加"} {fe}。'
        s5 = [where(False), last(f'{sign} {fe}', [f'× {n}', f'÷ {n}'], f'正着算，先乘 {n}，最后才{"加" if more else "减"} {fe}。'),
              choice('先拆最后一步，这一步要怎么变？', f'{back} {fe}', [f'{sign} {fe}', f'÷ {n}'], f'正着算最后做的是{sign} {fe}，倒推时就{back} {fe}。'),
              inp(f'{fB} {back} {fe} ＝ ？', mid, f'这是 {n} 份一共有多少。',
                  [(B / n, early), (B + e if more else B - e, f'拆的时候要反过来：原来是{"加" if more else "减"} {fe}，现在要{"减" if more else "加"} {fe}。'), (B * n, big)]),
              inp(f'{fmt(mid)} ÷ {n} ＝ ？', A, f'{n} 份是 {fmt(mid)}，求 1 份。', [(mid * n, f'{n} 份是 {fmt(mid)}，求 1 份要用除法。')])]
        s6 = [inp(f'代回去：{fA} × {n} {sign} {fe} ＝ ？', B, f'应该正好等于 {fB}。')]
        lab = dict(unit='？', tail=fe, total=fB)
        traps = [(B * n + e, big), (B * n - e, big), ((B + e) / n if more else (B - e) / n, flip), (B - e if more else B + e, f'{a}要先乘 {n}，才是 {n} 份。')]
        given_nums = [fB, fe]
    else:
        eq, ask, ans = f'{fA} × {n} {sign} {fe} ＝ □', nb, B
        work = [f'{fA} × {n} ＝ {fmt(A * n)}', f'{fmt(A * n)} {sign} {fe} ＝ {fB}（{u}）']
        s5 = [where(True), inp(f'{fA} × {n} ＝ ？', A * n, '先算乘。', [(A + e, f'先求 {n} 份，再{"加" if more else "减"} {fe}。')]),
              inp(f'{fmt(A * n)} {sign} {fe} ＝ ？', B, f'再{"加上多" if more else "减去少"}的。', [(A * n - e if more else A * n + e, flip)])]
        s6 = [inp(f'倒回去查：{fB} {back} {fe}，再 ÷ {n} ＝ ？', A, f'应该正好等于 {fA}。')]
        lab = dict(unit=fA, tail=fe, total='？')
        back_msg = f'{a}是 1 份，已经知道了；要求的{b}是几份，用乘法。'
        traps = [((A - e) / n if more else (A + e) / n, back_msg), (A * n - e if more else A * n + e, flip), (A + e, f'{a}要先乘 {n}，才是 {n} 份。')]
        given_nums = [fA, fe]
    s6.append(choice('答案的单位是？', u, [x for x in ('元', '平方米', '千克', '米') if x != u][:2], '看问题里写的是什么单位。'))
    s1 = [choice('题目求什么？', ask, [na, nb, f'{w}了多少{u}'], ASK)]
    s2 = [choice('谁是 1 份？', a, [b, '两个都不是'], one)]
    s3 = [pic('bar', dict(n=n, tail='more' if more else 'less', labels=lab), ['？', gv, fe, str(n)],
              f'{a}画 1 格，{b}画 {n} 格，再{"接上多" if more else "剪掉少"}的 {fe}。', a=a, b=b)]
    s4 = [tiles(eq, [gv, str(n), fe, '□'], ans, f'{a} × {n} {sign} {fe} ＝ {b}，把不知道的写成 □。', given_nums, traps)]
    hints = ['找到问号，它前面说的是谁？', '找“……的几倍”，“的”前面的就是 1 份。', f'先画{a} 1 格，再画{b}。{b}有几格？多一块还是少一块？',
             f'看图说一句话：{a}的几份，再{w}多少，就是{b}？', '先看 □ 在哪里。要倒推的话，最后做的最先拆。', '把答案放回等式里算一遍，看两边是不是相等。']
    extra = _extra(r, noise, [('几个同学花了 # 天，查到下面的数据。', 2, 6), ('调查小组有 # 人，他们记下了这些数据。', 4, 8)], [fA, fB, fe, n])
    return pack(code, text, ask, u, ans, eq, ans, work, s1, s2, s3, s4, s5, s6, hints, extra)


def _sum(r, sc, noise):
    p1, p2 = F(r.choice(sc['p1'])), F(r.choice(sc['p2']))
    q1, q2 = r.randint(*sc['q']), r.randint(*sc['q'])
    power = bool(sc.get('ten'))
    if power:
        q1, q2 = q1 * 10, q2 * 10
    x, y, cx, cy = sc['x'], sc['y'], sc['cx'], sc['cy']
    k, z = p1 * q1, p2 * q2
    T = k + z
    f1, f2, fk, fz, fT = fmt(p1), fmt(p2), fmt(k), fmt(z), fmt(T)
    way = r.randrange(3)
    if power:
        text = [f'小明家这个月用了 {q1} 千瓦时{x}，每千瓦时 {f1} 元；{y}每千瓦时 {f2} 元。两种电一共付了 {fT} 元。{y}用了多少千瓦时？',
                f'电费单上写着：一共应付 {fT} 元。{x} {q1} 千瓦时，每千瓦时 {f1} 元；{y}每千瓦时 {f2} 元，用电量看不清了。{y}用了多少千瓦时？',
                f'{y}用了多少千瓦时？已经知道{x}用了 {q1} 千瓦时，每千瓦时 {f1} 元，{y}每千瓦时 {f2} 元，一共付了 {fT} 元。'][way]
        ex = [('电表这个月的抄见数是 #。', 1200, 4800)]
    else:
        text = [f'妈妈买了 {q1} {cx}{x}，每{cx} {f1} 元，又买了一些{y}，每{cy} {f2} 元，一共付了 {fT} 元。买了多少{cy}{y}？',
                f'{x}每{cx} {f1} 元，{y}每{cy} {f2} 元。小明买这两样一共用去 {fT} 元，其中{x}买了 {q1} {cx}。{y}买了多少{cy}？',
                f'老师付了 {fT} 元，正好买 {q1} {cx}{x}和一些{y}。{x}每{cx} {f1} 元，{y}每{cy} {f2} 元，{y}有多少{cy}？'][way]
        ex = [('钱包里原来有 # 元。', 500, 800), ('商店早上 # 点开门。', 7, 9)]
    eq = f'{f1} × {q1} ＋ {f2} × □ ＝ {fT}'
    kx, ky = f'{f1}×{q1}', f'{f2}×？'
    ask = f'{y}的数量'
    early = f'一共的钱里还有{x}的钱，要先拿掉它，才能除以 {f2}。'
    return pack('T3', text, ask, cy, F(q2), eq, F(q2),
                [f'{x}的钱：{f1} × {q1} ＝ {fk}', f'{y}的钱：{fT} − {fk} ＝ {fz}', f'{fz} ÷ {f2} ＝ {q2}（{cy}）'],
                [choice('题目求什么？', ask, [f'{x}的数量', '一共付的钱'], ASK)],
                [choice('哪个是总数？', f'一共付的 {fT} 元', [f'{x}的钱', f'{y}的钱'], '“一共”付的钱就是总数，它包括两样东西。')],
                [pic('split', dict(labels=dict(known=kx, unknown=ky, total=fT)), [kx, ky, fT, '？'], f'一整条是 {fT} 元，切成{x}和{y}两块。', a=x, b=y)],
                [tiles(eq, [f1, str(q1), f2, fT, '□'], F(q2), f'{x}的钱 ＋ {y}的钱 ＝ 一共付的钱。', [f1, q1, f2, fT],
                       [(T / p2, early), ((T - p1) / p2, f'{x}有 {q1} {cx}，单价还要乘数量。'), ((T + k) / p2, f'{x}的钱是总数里的一块，要加在{y}的钱旁边。'), (F(T - k), f'这样算出的是{y}的钱，还要用上单价 {f2}。')])],
                [where(False), inp(f'先算知道的一块：{f1} × {q1} ＝ ？', k, f'单价 × 数量，就是{x}的钱。', [(T / p2, early), (T - p1, f'{x}有 {q1} {cx}，不是 1 {cx}。')]),
                 last(f'加上{y}的钱', [f'× {f2}', f'÷ {f2}'], '两边都是先乘，最后才把两块钱加起来。'),
                 inp(f'拿掉{x}的钱：{fT} − {fk} ＝ ？', z, f'剩下的就是{y}的钱。', [(T / p2, early), (T + k, f'{x}的钱已经在总数里了，要减掉。')]),
                 inp(f'{fz} ÷ {f2} ＝ ？', F(q2), '总价 ÷ 单价 ＝ 数量。', [(z * p2, '知道总价和单价，求数量用除法。')])],
                [inp(f'代回去：{fk} ＋ {f2} × {q2} ＝ ？', T, f'应该正好等于 {fT}。'), choice('答案的单位是？', cy, ['元', '个' if cy != '个' else '米'], '看问题里写的是什么单位。')],
                ['找到问号，问的是哪样东西？', '哪个数包括了两样东西的钱？', '先画一长条当总数，再切成两块。哪一块能算出来？', '看图说一句话：哪两块合起来等于一共的钱？', '先算知道的那一块，从总数里拿掉它。', '把答案放回等式里算一遍，看是不是一共的钱。'],
                _extra(r, noise, ex, [f1, f2, fT, q1, q2, fk, fz]))


def _avg(r, sc, reverse, noise):
    lo, hi = sc['base']
    while True:
        a, b, c = (r.randrange(lo // 10, hi // 10) * 10 for _ in range(3))
        b, c = b // 20 * 10, c // 20 * 10
        S = 2 * a + b + c
        if b > 0 and c > 0 and b != c and a not in (b, c, b + c) and S % 3 == 0 and S // 3 not in (a, b, c):
            break
    M, D = S // 3, b + c
    s, v, t, u = sc['s'], sc['v'], sc['t'], sc['u']
    way = r.randrange(3)
    s6u = choice('答案的单位是？', u, [x for x in ('天', '元', '千克') if x != u][:2], '看问题里写的是什么单位。')
    ex = _extra(r, noise, [(f'{s}每天开门 # 小时。', 7, 9), (f'{s}有 # 名工作人员。', 11, 19)], [a, b, c, M, S, D])
    twice = f'周五和周六都是 {a}，要算两次。'
    if reverse:
        text = [f'{s}周五、周六各{v}{t} {a} {u}，周五到周日平均每天{v} {M} {u}。周日{v}{t}多少{u}？',
                f'{s}从周五到周日，平均每天{v}{t} {M} {u}。其中周五{v} {a} {u}，周六和周五一样多。周日{v}多少{u}？',
                f'{s}周日{v}{t}多少{u}？已经知道周五、周六每天都{v} {a} {u}，三天平均每天{v} {M} {u}。'][way]
        eq = f'({a} ＋ {a} ＋ □) ÷ 3 ＝ {M}'
        early = f'{M} 是平均数，不是总数。先乘 3，求出三天一共多少。'
        s3 = pic('days', dict(n=3, labels=dict(d1=str(a), d2=str(a), d3='？', avg=str(M))), ['？', str(a), str(M)], '三天画三柱，虚线是平均数。周日不知道，贴上问号。')
        return pack('T4', text, f'周日的{t}数', u, F(D), eq, F(D), [f'总数：{M} × 3 ＝ {S}', f'{S} − {a} − {a} ＝ {D}（{u}）'],
                    [choice('题目求什么？', f'周日的{t}数', ['平均每天的数', '三天的总数'], ASK)],
                    [choice('总数要分成几份？', '3 份', ['2 份', '4 份'], '周五、周六、周日，一共三天。')], [s3],
                    [tiles(eq, [str(a), '2', '3', str(M), '□'], F(D), '三天的总数 ÷ 3 ＝ 平均每天的数。', [a, M], [(M * 3 - a, twice), (F(M - 2 * a) if M > 2 * a else F(-1), early), (F(M * 2 - 2 * a) if M * 2 > 2 * a else F(-1), '一共有三天，总数要除以 3。')])],
                    [where(False), last('÷ 3', [f'＋ {a}', '× 3'], '有括号，先加后除，最后一步是除以 3。'), inp(f'倒回去先求总数：{M} × 3 ＝ ？', F(S), '平均每天的数乘 3，就是三天的总数。', [(abs(M - a), early), (abs(M - 2 * a), early), (F(M, 3), '倒推时，除以 3 要变成乘 3。')]),
                     inp(f'拿掉两天的：{S} − {a} − {a} ＝ ？', F(D), f'周五、周六各 {a}，要减两次。', [(S - a, twice)])],
                    [inp(f'代回去：({a} ＋ {a} ＋ {D}) ÷ 3 ＝ ？', F(M), f'应该正好等于 {M}。'), s6u],
                    ['找到问号，问的是哪一天？', '数一数一共有几天。', '一天画一柱，画几柱？平均数画在虚线上。', '三天加起来，再除以 3，等于什么？', '看括号外面，最后做的是哪一步？先拆它。', '把答案放回等式里算一遍。'], ex)
    text = [f'{s}周五、周六各{v}{t} {a} {u}，周日上午{v} {b} {u}，下午{v} {c} {u}。这三天平均每天{v}{t}多少{u}？',
            f'{s}周五{v}{t} {a} {u}，周六和周五一样多，周日上午{v} {b} {u}、下午{v} {c} {u}。周五到周日，平均每天{v}多少{u}？',
            f'周五到周日，{s}平均每天{v}{t}多少{u}？已经知道周日上午{v} {b} {u}，下午{v} {c} {u}，前两天每天都{v} {a} {u}。'][way]
    eq = f'({a} ＋ {a} ＋ {b} ＋ {c}) ÷ 3 ＝ □'
    d3 = f'{b}＋{c}'
    four = '周日的上午和下午是同一天，一共三天，要除以 3。'
    return pack('T4', text, f'平均每天的{t}数', u, F(M), eq, F(M), [f'总数：{a} ＋ {a} ＋ {b} ＋ {c} ＝ {S}', f'{S} ÷ 3 ＝ {M}（{u}）'],
                [choice('题目求什么？', f'平均每天的{t}数', ['三天的总数', f'周日的{t}数'], ASK)],
                [choice('总数要分成几份？', '3 份', ['4 份', '2 份'], '周日的上午和下午合起来才是一天，一共三天。')],
                [pic('days', dict(n=3, labels=dict(d1=str(a), d2=str(a), d3=d3, avg='？')), ['？', str(a), str(b), str(c), d3], f'周五、周六都是 {a}，周日是上午加下午。')],
                [tiles(eq, [str(a), str(b), str(c), '2', '3', '4', '□'], F(M), '三天的总数 ÷ 3 ＝ 平均每天的数。', [a, b, c], [(F(S, 4), four), (F(a + b + c, 3), twice), (F(S), '这样算出的是总数，还要平均分成三天。'), (F(S, 2), four)])],
                [where(True), inp(f'先求总数：{a} ＋ {a} ＋ {b} ＋ {c} ＝ ？', F(S), f'周五、周六都是 {a}，要加两次。', [(a + b + c, twice)]), inp(f'{S} ÷ 3 ＝ ？', F(M), '除以天数 3，不是除以 4。', [(F(S, 4), four), (F(S, 2), four)])],
                [choice(f'{M} 合理吗？', f'合理，在 {min(a, D)} 和 {max(a, D)} 之间', [f'不合理，应该比 {max(a, D)} 大'], f'三天分别是 {a}、{a}、{D}，平均数要在最小和最大之间。'), s6u],
                ['找到问号，问的是平均还是总数？', '数一数一共有几天。上午和下午是同一天。', '一天画一柱，画几柱？周五和周六一样吗？', '三天加起来，再除以天数，等于什么？', '□ 自己在一边，先算括号里的总数。', '平均数应该在最少的一天和最多的一天之间。'], ex)


def _wall(r, noise):
    p = r.choice(['菜地', '花圃', '养鸡场', '苗圃'])
    ends = [choice('答案的单位是？', '平方米', ['米', '厘米'], '求的是面积，用平方米。')]
    hints = ['找到问题，问的是长度还是面积？', '篱笆围了几条边？靠墙的那条要不要？', '沿着有篱笆的边点一遍，靠墙的边不要点。', '先用篱笆的长减去知道的边，再套面积公式。', '□ 自己在一边，先算括号。', '再看一眼：该除以 2 的有没有除？单位对不对？']
    ex = [('篱笆每米 # 元。', 31, 58), ('这面墙高 # 米。', 2, 3)]
    if r.random() < .5:
        h, k = r.randint(4, 9), r.randint(12, 30)
        s = h + r.randint(1, 3)
        k = k if k * h % 2 == 0 else k + 1
        L, A = k + s, F(k * h, 2)
        text = r.choice([f'靠墙边用篱笆围一块直角梯形的{p}，篱笆一共长 {L} 米。{p}的高是 {h} 米，斜边是 {s} 米，靠墙的边和两底垂直。{p}的面积是多少平方米？',
                         f'一块直角梯形的{p}，和两底垂直的那条边靠墙，其他三条边都围上篱笆，正好用了 {L} 米。它的斜边长 {s} 米，高 {h} 米。求{p}的面积是多少平方米。',
                         f'一个{p}是直角梯形，面积是多少平方米？只知道它的高（靠墙的那条边）是 {h} 米，斜边是 {s} 米，不靠墙的三条边围篱笆用了 {L} 米。'])
        eq = f'({L} − {s}) × {h} ÷ 2 ＝ □'
        half, wall_ = '梯形面积最后要除以 2。', f'篱笆的长里还有斜边 {s} 米，要先减掉，剩下的才是两底的和。'
        return pack('T5', text, f'{p}的面积', '平方米', A, eq, A, [f'上底 ＋ 下底：{L} − {s} ＝ {k}', f'{k} × {h} ÷ 2 ＝ {fmt(A)}（平方米）'],
                    [choice('题目求什么？', f'{p}的面积', ['篱笆的长', f'{p}的高'], ASK)],
                    [choice(f'篱笆 {L} 米是哪几条边的总长？', '上底、下底和斜边', ['四条边', '上底和下底'], '靠墙的边没有篱笆，其他三条边才有。')],
                    [pic('trap', dict(edges=['bottom', 'slant', 'top'], labels=dict(h=str(h), s=str(s))), [str(h), str(s), str(L)], '三条边有篱笆，靠墙的边没有。斜边不是高。', q='点一下有篱笆的边，再贴上高和斜边的长。')],
                    [tiles(eq, [str(L), str(s), str(h), '2', '□'], A, '两底的和 ＝ 篱笆 − 斜边，再乘高除以 2。', [L, s, h], [(F(k * h), half), (F(L * h, 2), wall_), (F((L - h) * s, 2), '斜边不是高。篱笆里要减掉的是斜边，乘的是高。'), (F((L - s - h) * h, 2), '高靠着墙，没有篱笆，不用从篱笆里减。')])],
                    [where(True), inp(f'上底与下底的和：{L} − {s} ＝ ？', F(k), '两底的和可以整体用，不用分开求。', [(L - h, '要减的是斜边，不是高。高靠着墙，没有篱笆。'), (L * h, wall_)], '两底的和怎么算？'), inp(f'{k} × {h} ÷ 2 ＝ ？', A, half, [(k * h, half)], '面积怎么算？')],
                    [inp(f'倒回去查：{fmt(A)} × 2 ÷ {h} ＝ ？', F(k), f'应该等于两底的和 {k}。')] + ends, hints, _extra(r, noise, ex, [L, s, h, k, fmt(A), 2]))
    w, k = r.randint(4, 9), r.randint(10, 20)
    L, A = k + 2 * w, F(k * w)
    text = r.choice([f'靠墙用篱笆围一个长方形{p}，篱笆一共长 {L} 米，和墙垂直的两条边各长 {w} 米。{p}的面积是多少平方米？',
                     f'用 {L} 米长的篱笆，靠着一面墙正好围成一个长方形的{p}。{p}的宽是 {w} 米，宽和墙垂直。求{p}的面积是多少平方米。',
                     f'一个长方形{p}的面积是多少平方米？它有一条长靠墙，不用围篱笆，其他三条边一共围了 {L} 米，其中宽是 {w} 米。'])
    eq = f'({L} − {w} × 2) × {w} ＝ □'
    both = f'和墙垂直的边有两条，都是 {w} 米，要减两次。'
    four = '靠墙的那条边没有篱笆，一共只围了三条边。'
    return pack('T5', text, f'{p}的面积', '平方米', A, eq, A, [f'和墙平行的边：{L} − {w} × 2 ＝ {k}', f'{k} × {w} ＝ {fmt(A)}（平方米）'],
                [choice('题目求什么？', f'{p}的面积', ['篱笆的长', f'{p}的周长'], ASK)],
                [choice(f'篱笆 {L} 米围了几条边？', '3 条', ['4 条', '2 条'], '靠墙的边没有篱笆，还剩三条边。')],
                [pic('rect', dict(edges=['bottom', 'side', 'top'], labels=dict(t=str(w), b=str(w))), [str(w), str(L), str(2 * w)], f'三条边有篱笆。和墙垂直的两条边都是 {w}。', q='点一下有篱笆的边，再贴上和墙垂直的两条边的长。')],
                [tiles(eq, [str(L), str(w), '2', '□'], A, '先用篱笆减去两条垂直的边，得到另一条边，再乘。', [L, w], [(F((L - w) * w), both), (F(L * w), '篱笆的长是三条边加起来的，不是一条边。'), (F((L - 2 * w) * w, 2), four)])],
                [where(True), inp(f'另一条边：{L} − {w} × 2 ＝ ？', F(k), '先乘后减，两条边都要减掉。', [(L - w, both), (F(L - 2 * w, 2), four)], '和墙平行的边怎么算？'), inp(f'{k} × {w} ＝ ？', A, '长方形面积 ＝ 长 × 宽。', [(F(k * w, 2), '长方形面积不用除以 2。')], '面积怎么算？')],
                [inp(f'倒回去查：{k} ＋ {w} ＋ {w} ＝ ？', F(L), f'三条边加起来，应该等于篱笆的长 {L}。')] + ends, hints, _extra(r, noise, ex, [L, w, k, 2 * w, fmt(A)]))


def _grow(r, noise):
    e, h = r.randint(2, 5), r.choice([4, 6, 8, 10])
    b = e + r.randint(4, 9)
    x, a = F(e * h, 2), b - e
    A = F((a + b) * h, 2)
    c = '厘米' if noise else r.choice(['厘米', '分米', '米'])
    text = r.choice([f'一个梯形的下底长 {b} {c}。如果上底增加 {e} {c}，它就变成一个平行四边形，面积增加 {fmt(x)} 平方{c}。原来梯形的面积是多少平方{c}？',
                     f'把一个梯形的上底延长 {e} {c}，正好成为一个底是 {b} {c}的平行四边形，这时面积比原来多了 {fmt(x)} 平方{c}。求原来梯形的面积是多少平方{c}。',
                     f'原来梯形的面积是多少平方{c}？已经知道它的下底是 {b} {c}，在一侧补上一个底是 {e} {c}、面积是 {fmt(x)} 平方{c}的三角形，就拼成了平行四边形。'])
    eq = f'{e} × □ ÷ 2 ＝ {fmt(x)}'
    half = '补上的是三角形，面积 ＝ 底 × 高 ÷ 2。倒着求高时，要先乘 2。'
    return pack('T6', text, '原来梯形的面积', f'平方{c}', A, eq, F(h), [f'高：{fmt(x)} × 2 ÷ {e} ＝ {h}', f'上底：{b} − {e} ＝ {a}', f'({a} ＋ {b}) × {h} ÷ 2 ＝ {fmt(A)}（平方{c}）'],
                [choice('题目求什么？', '原来梯形的面积', ['增加的面积', '平行四边形的面积'], ASK)],
                [choice('要求梯形面积，还差哪个数，要先求出来？', '高', ['下底', '增加的面积'], '下底知道，上底能算，就差高。')],
                [pic('grow', dict(labels=dict(e=str(e), b=str(b), x=fmt(x))), [str(e), str(b), fmt(x), '？'], f'多出来的是三角形，底是 {e}，面积是 {fmt(x)}。')],
                [tiles(eq, [str(e), '2', fmt(x), str(b), '□'], F(h), f'多出来的三角形：底 {e} × 高 ÷ 2 ＝ {fmt(x)}，高写成 □。', [e, fmt(x)], [(x / e, half), (x / b, f'{fmt(x)} 是增加的那块三角形，它的底是 {e}，不是 {b}。'), (x * 2 / b, f'{fmt(x)} 是增加的那块三角形，它的底是 {e}，不是 {b}。')])],
                [where(False), last('÷ 2', [f'× {e}', '× 2'], f'正着算，先乘 {e}，最后才除以 2。'), inp(f'倒回去先算：{fmt(x)} × 2 ＝ ？', x * 2, '正着算最后除以 2，倒推时就先乘 2。', [(x / e, half), (x / 2, half)], '先求高。第一步算什么？'), inp(f'高：{fmt(x * 2)} ÷ {e} ＝ ？', F(h), '再除以底，得到高。', [(x * 2 / b, f'这块三角形的底是 {e}，不是 {b}。')], '高怎么算？'),
                 inp(f'上底：{b} − {e} ＝ ？', F(a), '加上以后和下底一样长，所以上底要用下底减。', [(b + e, '补上以后上底才和下底一样长，所以原来的上底更短。')], '原来的上底怎么算？'), inp(f'({a} ＋ {b}) × {h} ÷ 2 ＝ ？', A, '梯形面积公式。', [((a + b) * h, '梯形面积最后要除以 2。'), (b * h, '这是变成平行四边形以后的面积，题目问的是原来的梯形。')], '梯形的面积怎么算？')],
                [inp(f'代回去：{e} × {h} ÷ 2 ＝ ？', x, f'应该等于增加的 {fmt(x)}。'), choice('答案的单位是？', f'平方{c}', [c, '平方千米'], f'求的是面积，用平方{c}。')],
                ['找到问题，要的是哪个图形的面积？', '梯形面积要用上底、下底和高，哪个还不知道？', '多出来的那块是什么形状？底是几？', '用多出来的三角形列等式，高写成 □。', '最后做的是除以 2，先拆它。', '把高放回三角形的等式里算一遍。'],
                _extra(r, noise, [(f'图形画在一张纸上，纸的周长是 # {c}。', 90, 140)], [e, b, h, fmt(x), a, fmt(A)]))


def _lamp(r, noise):
    g, (i, j) = r.choice([20, 30, 40, 50, 60]), r.choice([(4, 3), (3, 2), (5, 3), (5, 4), (2, 3), (3, 4)])
    x, y, n = g * i, g * j, i + j
    o, u, v = r.choice([('路灯', '盏', '装'), ('树', '棵', '种'), ('彩旗', '面', '插')])
    text = r.choice([f'公园里有两条相连的小路 AM 和 MB，AM 长 {x} 米，MB 长 {y} 米。要在两条路上等距离{v}{o}，A、M、B 三处都必须{v}一{u}。最少要{v}多少{u}？',
                     f'A 到 M 的路长 {x} 米，M 到 B 的路长 {y} 米，两段路在 M 处相连。从 A 到 B 每隔同样的距离{v}一{u}{o}，A、M、B 三处都要有。至少需要多少{u}{o}？',
                     f'一条路从 A 经过 M 到 B，至少要{v}多少{u}{o}？要求相邻两{u}的距离都相等，A、M、B 三处都要{v}，AM 长 {x} 米，MB 长 {y} 米。'])
    eq = f'{g} × □ ＝ {x} ＋ {y}'
    ask = f'最少要{v}的{u}数'
    return pack('T7', text, ask, u, F(n + 1), eq, F(n), [f'({x}，{y}) ＝ {g}，间隔是 {g} 米', f'段数：({x} ＋ {y}) ÷ {g} ＝ {n}', f'两端都{v}：{n} ＋ 1 ＝ {n + 1}（{u}）'],
                [choice('题目求什么？', ask, ['路的总长', f'两{u}{o}的距离'], ASK)],
                [choice(f'{o}要最少，间隔就要最大。间隔是什么数？', f'{x} 和 {y} 的最大公因数', [f'{x} 和 {y} 的最小公倍数', f'{x} 和 {y} 的和'], '两段路都要正好分完，间隔又要最大，就是最大公因数。'), inp(f'{x} 和 {y} 的最大公因数是？', F(g), f'{x} ÷ {g} ＝ {i}，{y} ÷ {g} ＝ {j}，{i} 和 {j} 互素。', [(F(g, d), f'{fmt(F(g, d))} 能分完，但还不是最大的。') for d in (2, 5, 10) if (F(g, d)).denominator == 1])],
                [pic('road', dict(edges=['A', 'B', 'M'], labels=dict(l=str(x), r=str(y))), [str(x), str(y), str(g)], f'A、M、B 三处都要{v}，弯路可以拉直来看。', q=f'点一下必须{v}{o}的地方，再贴上两段路的长。')],
                [tiles(eq, [str(g), str(x), str(y), '□'], F(n), '间隔 × 段数 ＝ 路的总长，段数写成 □。', [g, x, y], [(F(x, g), '还有 MB 这段路，要把两段加起来。'), (F(y, g), '还有 AM 这段路，要把两段加起来。')])],
                [inp(f'路的总长：{x} ＋ {y} ＝ ？', F(x + y), '两段路加起来。', [(x - y, '两段路是接在一起的，要相加。')]), inp(f'段数：{x + y} ÷ {g} ＝ ？', F(n), '总长 ÷ 间隔 ＝ 段数。'), choice(f'两端都{v}，{u}数 ＝ ？', '段数 ＋ 1', ['段数', '段数 − 1'], f'画 1 段路，两头各一{u}，就是 2 {u}。'), inp(f'{n} ＋ 1 ＝ ？', F(n + 1), f'两端都{v}，要比段数多 1。M 处的只算一次。', [(n + 2, 'M 处的只能算一次，不能两段路各算一次。'), (n - 1, f'两端都{v}，要多 1，不是少 1。')], f'一共要多少{u}？')],
                [inp(f'代回去：{n + 1} {u}中间有 {n} 段，{n} × {g} ＝ ？', F(x + y), f'应该等于总长 {x + y}。'), choice('答案的单位是？', u, ['米', '段'], f'问的是多少{u}。')],
                [f'找到问号，问的是{u}数还是距离？', '两段路都要正好分完，间隔要能同时除尽两个长度。', f'哪三处必须{v}？两段路各长多少？', '每段一样长，几段合起来就是全长？', '先求段数，再想要不要加 1。', f'数一数：几{u}，中间有几段？'],
                _extra(r, noise, [('小路宽 # 米。', 2, 6)], [x, y, g, n, n + 1]))


def make(code, r=None, scenes=None, reverse=None, noise=False):
    r = r or random.Random()
    pool = (scenes or {}).get(TYPE_SCENE.get(code)) or SCENES.get(TYPE_SCENE.get(code))
    if code in ('T1', 'T2'):
        return _mul(code, r, r.choice(pool), r.random() < .65 if reverse is None else reverse, noise)
    if code == 'T3':
        return _sum(r, r.choice(pool), noise)
    if code == 'T4':
        return _avg(r, r.choice(pool), r.random() < .35 if reverse is None else reverse, noise)
    return {'T5': _wall, 'T6': _grow, 'T7': _lamp}[code](r, noise)


EXPR = re.compile(r'([(\d][\d.() ＋−×÷]*[＋−×÷][\d.() ＋−×÷]*) ＝ ？$')


def fade(q):
    """撤掉第 5 步的提示：不再给出算式，让他自己决定每一步先算什么。"""
    known = [t for t in dict.fromkeys(tokens(q['eq'])) if t[0].isdigit()]
    calc = [(m, EXPR.search(m['q'])[1]) for m in q['steps'][4]['micros'] if m['k'] == 'input']
    out = []
    for i, (m, e) in enumerate(calc):
        nums = [t for t in tokens(e) if t[0].isdigit()]
        out.append(dict(k='expr', q=m['ask'] or ('先算什么？写出这一步的算式。' if i == 0 else '接下来算什么？写出算式。'), canon=e, chips=list(dict.fromkeys(known + nums)),
                        goal=m['ans'], later=[x['ans'] for x, _ in calc[i + 1:]], traps=m['traps'], why=m['why']))
        out.append(dict(inp('得多少？', num(m['ans']), m['why']), after=True))
        known.append(m['ans'])
    q['steps'][4]['micros'] = out
    return q


def example(q):
    """完整例题：把六步连同答案写出来，给第一次学的孩子看。"""
    one, two, draw, eq, _, end = (s['micros'] for s in q['steps'])
    text = [[f'求的是{one[0]["ans"]}。'], [f'{m["q"]}{m["ans"]}。' if m['k'] == 'input' else f'{m["q"]}{m["ans"]}。{m["why"]}' for m in two], [draw[0]['why']], [q['eq'], eq[0]['why']], q['sol'],
            [end[0]['q'].replace('？', end[0]['ans']) if end[0]['k'] == 'input' else end[0]['ans'] + '。', f'答案是 {q["ans"]} {q["unit"]}。']]
    return dict(q=q['q'], pic=dict(m=public(draw[0]), v=draw[0]['ans']), steps=[dict(title=s['title'], lines=t) for s, t in zip(q['steps'], text)])


SECRET = ('ans', 'why', 'canon', 'must', 'traps', 'goal', 'later', 'noise', 'ask')


def public(m):
    """发给网页的小问，不带答案。"""
    return {k: v for k, v in m.items() if k not in SECRET}


def _trap(m, v):
    return next((msg for x, msg in m.get('traps', []) if F(x) == v), None)


def check(m, val):
    """返回 (对不对, 提示)。做错时，先认是不是常见错法。"""
    if m['k'] == 'choice':
        return val == m['ans'], m['why']
    if m['k'] == 'input':
        v = num(val if val is not None else '')
        if v is None:
            return False, '请填一个数。'
        return v == num(m['ans']), m['why'] if v == num(m['ans']) else _trap(m, v) or m['why']
    if m['k'] in ('tiles', 'expr'):
        try:
            t = tokens(val or '')
            if m['k'] == 'expr':
                if '=' in t or '□' in t or not any(x in '+-*/' for x in t):
                    return False, '写一个算式，例如 3 ＋ 5。'
                v = value(val)
                ok = v == num(m['goal']) or v in [num(x) for x in m['later']]
                return ok, m['why'] if ok else _trap(m, v) or m['why']
            if '□' not in t:
                return False, '等式里要有一个 □，表示不知道的数。'
            box = num(m['ans'])
            same = balanced(val, box) and not balanced(val, box + 1)
            if m.get('noise') and m['noise'] in t and not same:
                return False, f'{m["noise"]} 和问题没有关系，先不用它。'
            if not same:
                for x, msg in m['traps']:
                    if F(x) > 0 and balanced(val, x) and not balanced(val, F(x) + 1):
                        return False, msg
            miss = [x for x in m['must'] if x not in t]
            return (False, f'题里的 {miss[0]} 还没有用上。') if miss else (same, m['why'])
        except ExprError as e:
            return False, f'{e}。'
    v, a = val if isinstance(val, dict) else {}, m['ans']
    if 'n' in a and v.get('n') != a['n']:
        return False, '数一数，画了几格？' + m['why']
    if 'tail' in a and v.get('tail') != a['tail']:
        return False, '最后是多一块，还是少一块？' + m['why']
    if 'edges' in a and sorted(v.get('edges') or []) != a['edges']:
        return False, m['why']
    lab = v.get('labels') or {}
    if any(lab.get(k) != x for k, x in a['labels'].items()):
        return False, '有数字贴错了地方。' + m['why']
    return True, m['why']


def skip(m, val):
    """他把后面几步合成一个算式时，跳过已经包含的小问。"""
    if m['k'] != 'expr':
        return 0
    v = value(val)
    return 0 if v == num(m['goal']) else 2 * (1 + [num(x) for x in m['later']].index(v))


def solution(m):
    """两次没做对时给出的正确做法。"""
    return m['canon'] if m['k'] in ('tiles', 'expr') else m['ans']


def verify(q):
    """出题后的总检查：等式成立，每一步的标准答案都能通过。"""
    if not balanced(q['eq'], num(q['box'])):
        return False
    return all(check(m, solution(m))[0] for s in q['steps'] for m in s['micros'])
