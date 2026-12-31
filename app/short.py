"""考点短题。每个函数返回一道题：答案由程序算出，数字随机，题型固定。
q 题目  opts 选项（没有就是填数）  ans 答案  sol 分步解答  why 看出不对的提示"""
import math
import random
from fractions import Fraction as F

from .catalog import ITEMS
from .expr import fmt, half_up, value

GEN = {}


def gen(code):
    def deco(f):
        GEN[code] = f
        return f
    return deco


def d(r, lo, hi, step='0.1'):
    """lo～hi 之间、步长为 step 的一个数。"""
    s = F(step)
    return s * r.randint(math.ceil(F(str(lo)) / s), math.floor(F(str(hi)) / s))


def dd(r, lo, hi, step='0.1'):
    """同上，但不要整数，保证是小数。"""
    while True:
        v = d(r, lo, hi, step)
        if v.denominator != 1:
            return v


def fill(q, ans, sol, why, unit=''):
    return dict(q=q, opts=None, ans=fmt(ans) if not isinstance(ans, str) else ans, sol=sol, why=why, unit=unit)


def pick(r, q, right, wrongs, sol, why):
    opts = [right] + [w for i, w in enumerate(wrongs) if w != right and w not in wrongs[:i]]
    r.shuffle(opts)
    return dict(q=q, opts=opts, ans=right, sol=sol, why=why, unit='')


@gen('P01')
def _(r):
    x, b, c, e = dd(r, 1.2, 3.8), dd(r, 1.1, 5.9), r.choice([F('2.5'), F('1.5'), F('0.5'), F('3.5')]), dd(r, .2, .9)
    a, y = b + x, x * c
    if r.random() < .5:
        return fill(f'({fmt(a)} − {fmt(b)}) × {fmt(c)} ＋ {fmt(e)} ＝ ？', y + e,
                    [f'先算括号：{fmt(a)} − {fmt(b)} ＝ {fmt(x)}', f'再算乘：{fmt(x)} × {fmt(c)} ＝ {fmt(y)}', f'最后加：{fmt(y)} ＋ {fmt(e)} ＝ {fmt(y + e)}'],
                    '先找括号，再找乘除，加减放最后。')
    k, q = r.choice([2, 4, 5]), dd(r, .1, .9)
    a = q + d(r, 1, 4)
    return fill(f'{fmt(a)} − {fmt(q * k)} ÷ {k} ＝ ？', a - q,
                [f'先算除：{fmt(q * k)} ÷ {k} ＝ {fmt(q)}', f'再算减：{fmt(a)} − {fmt(q)} ＝ {fmt(a - q)}'], '这里有减也有除，先算除。')


@gen('P02')
def _(r):
    a, b = r.choice([('1.25', '0.8'), ('2.5', '0.4'), ('2.5', '4'), ('12.5', '0.8'), ('0.25', '4'), ('1.25', '8')])
    m = dd(r, .11, 9.9, '0.01')
    p = F(a) * F(b)
    return fill(f'{a} × {fmt(m)} × {b} ＝ ？', p * m, [f'先找凑整的一对：{a} × {b} ＝ {fmt(p)}', f'再乘：{fmt(p)} × {fmt(m)} ＝ {fmt(p * m)}'], '先找哪两个数乘起来是整数。')


@gen('P03')
def _(r):
    k = r.randint(0, 2)
    if k == 0:
        a, b, c = r.choice([('2.5', '1.25', '0.8'), ('2.5', '1.25', '1.6'), ('2.5', '1.25', '3.2'), ('12.5', '2.5', '0.8'), ('1.25', '12.5', '0.8'), ('2.5', '0.25', '4'), ('1.25', '2.5', '2.4')])
        x, y = F(a) * F(c), F(b) * F(c)
        return fill(f'({a} ＋ {b}) × {c} ＝ ？', x + y, [f'两个数都要乘 {c}', f'{a} × {c} ＝ {fmt(x)}，{b} × {c} ＝ {fmt(y)}', f'{fmt(x)} ＋ {fmt(y)} ＝ {fmt(x + y)}'], f'括号里两个数，都乘 {c} 了吗？')
    if k == 1:
        a, up = dd(r, 1.11, 9.88, '0.01'), r.random() < .5
        s, w = ('10.1', '＋') if up else ('9.9', '−')
        x, y = a * 10, a / 10
        z = x + y if up else x - y
        return fill(f'{fmt(a)} × {s} ＝ ？', z, [f'{s} ＝ 10 {w} 0.1', f'{fmt(a)} × 10 ＝ {fmt(x)}，{fmt(a)} × 0.1 ＝ {fmt(y)}', f'{fmt(x)} {w} {fmt(y)} ＝ {fmt(z)}'], f'把 {s} 看成 10 {w} 0.1。')
    a, m = dd(r, 1.2, 9.8), dd(r, 1.1, 8.9)
    return fill(f'{fmt(a)} × {fmt(m)} ＋ {fmt(a)} × {fmt(10 - m)} ＝ ？', a * 10, [f'相同的因数是 {fmt(a)}', f'{fmt(m)} ＋ {fmt(10 - m)} ＝ 10', f'{fmt(a)} × 10 ＝ {fmt(a * 10)}'], '先找两边相同的因数。')


@gen('P04')
def _(r):
    b, c = r.sample(['0.2', '0.4', '0.5', '0.8', '1.2', '1.5', '2.5'], 2)
    q = r.randint(2, 9)
    a = F(b) * F(c) * q
    return pick(r, f'{fmt(a)} ÷ {b} ÷ {c}，和哪个算式相等？', f'{fmt(a)} ÷ ({b} × {c})', [f'{fmt(a)} ÷ ({b} ＋ {c})', f'{fmt(a)} ÷ {b} × {c}'],
                [f'连着除以两个数，等于除以它们的积', f'{b} × {c} ＝ {fmt(F(b) * F(c))}', f'{fmt(a)} ÷ {fmt(F(b) * F(c))} ＝ {q}'], '连除，是除以两个数的积，不是和。')


@gen('P05')
def _(r):
    a, b = dd(r, 1.2, 9.8), dd(r, 1.2, 9.8)
    return fill(f'{fmt(a)} × {fmt(b)} ＝ {fmt(a / 10)} × ( ？ )', b * 10, [f'{fmt(a)} 变成 {fmt(a / 10)}，是除以 10', f'要让积不变，{fmt(b)} 就要乘 10', f'{fmt(b)} × 10 ＝ {fmt(b * 10)}'], '一个因数变小了，另一个要变大。')


@gen('P06')
def _(r):
    b, q = F(r.choice([3, 4, 5, 6, 7, 8, 9, 12, 14, 16, 25]), 100), r.choice([F(r.randint(3, 90)), F(r.randint(5, 40)) + F(1, 2)])
    a = b * q
    return fill(f'{fmt(a)} ÷ {fmt(b)} ＝ ？', q, [f'{fmt(b)} 是两位小数，两个数都乘 100', f'变成 {fmt(a * 100)} ÷ {fmt(b * 100)}', f'得 {fmt(q)}'], f'除以比 1 小的数，商应该比 {fmt(a)} 大。')


@gen('P07')
def _(r):
    a, b = r.choice([x for x in range(12, 40) if x % 10]), r.randint(3, 9)
    i, j = r.choice([(1, 1), (1, 2), (2, 1), (0, 2)])
    x, y = F(a, 10 ** i), F(b, 10 ** j)
    return fill(f'已知 {a} × {b} ＝ {a * b}，那么 {fmt(x)} × {fmt(y)} ＝ ？', x * y, [f'两个因数一共有 {i + j} 位小数', f'从 {a * b} 的右边数出 {i + j} 位，点上小数点', f'得 {fmt(x * y)}'], '数一数，两个因数一共有几位小数。')


@gen('P08')
def _(r):
    a, small, mul = dd(r, 1.2, 9.8), r.random() < .5, r.random() < .5
    b = dd(r, .2, .9) if small else dd(r, 1.1, 1.9)
    right = '比' + fmt(a) + ('小' if small == mul else '大')
    return pick(r, f'不计算：{fmt(a)} {"×" if mul else "÷"} {fmt(b)} 的结果，和 {fmt(a)} 比？', right, [f'比{fmt(a)}小', f'比{fmt(a)}大', '一样大'],
                [f'{fmt(b)} 比 1 {"小" if small else "大"}', f'{"乘" if mul else "除以"}比 1 {"小" if small else "大"}的数，结果变{"小" if small == mul else "大"}'], '先看第二个数比 1 大还是比 1 小。')


@gen('P09')
def _(r):
    while True:
        a, b = dd(r, 1.1, 9.8), F(r.choice([11, 13, 14, 16, 17, 18, 19, 21, 23]), 10)
        n = a / b * 1000
        if n.denominator != 1:
            break
    t = str(math.floor(n)).zfill(4)
    t = t[:-3] + '.' + t[-3:]
    up = int(t[-1]) >= 5
    return fill(f'{fmt(a)} ÷ {fmt(b)} ≈ ？（保留两位小数）', half_up(a / b, 2), [f'保留两位，要除到第三位：{t}…', f'第三位是 {t[-1]}，{"进一" if up else "舍去"}', f'约等于 {half_up(a / b, 2)}'], '商除到第三位小数了吗？')


@gen('P10')
def _(r):
    p, n = dd(r, 1.2, 9.8), r.randint(3, 12)
    thing, unit = r.choice([('苹果', '千克'), ('彩带', '米'), ('大米', '千克')])
    if r.random() < .4:
        return fill(f'{thing}每{unit} {fmt(p)} 元，买 {n} {unit}，要付多少元？', p * n, ['单价 × 数量 ＝ 总价', f'{fmt(p)} × {n} ＝ {fmt(p * n)}'], '总价等于单价乘数量。', '元')
    return fill(f'{thing}每{unit} {fmt(p)} 元，付了 {fmt(p * n)} 元，买了多少{unit}？', n, ['总价 ÷ 单价 ＝ 数量', f'{fmt(p * n)} ÷ {fmt(p)} ＝ {n}'], '知道总价，求数量，用除法。', unit)


@gen('P11')
def _(r):
    a, u, p = r.randint(1000, 4000), r.choice([80, 100, 120, 150, 200, 240]), r.choice(['0.6', '0.3', '0.5'])
    return fill(f'电表上月抄见数 {a}，本月抄见数 {a + u}。每千瓦时 {p} 元，本月电费多少元？', F(p) * u,
                [f'先求用电量：{a + u} − {a} ＝ {u}', f'再求电费：{p} × {u} ＝ {fmt(F(p) * u)}'], '抄见数不是用电量，要先相减。', '元')


@gen('P12')
def _(r):
    if r.random() < .5:
        while True:
            each, total = F(r.randint(21, 69), 100), r.randint(5, 12)
            if (total / each).denominator != 1:
                break
        n = math.floor(total / each)
        return fill(f'每只蟹要用 {fmt(each)} 米棉绳，{total} 米棉绳最多能捆几只？', F(n), [f'{total} ÷ {fmt(each)} 的商，整数部分是 {n}', '剩下的绳子不够捆一只，舍去', f'最多 {n} 只'], '剩下的不够一只，能算一只吗？', '只')
    box = r.randint(4, 9)
    n = box * r.randint(3, 8) + r.randint(1, box - 1)
    k = n // box
    return fill(f'有 {n} 个月饼，每盒最多装 {box} 个，至少要几个盒子才能装完？', F(k + 1), [f'{n} ÷ {box}，商 {k} 余 {n - k * box}', f'剩下的 {n - k * box} 个也要一个盒子', f'{k} ＋ 1 ＝ {k + 1}'], '剩下的几个也要装，放在哪里？', '个')


@gen('P13')
def _(r):
    m = r.randint(60, 140)
    a, b = m + r.randint(-9, 9), m + r.randint(-9, 9)
    if r.random() < .75:
        c = m * 3 - a - b
        return fill(f'三个数的平均数是 {m}，其中两个数是 {a} 和 {b}。第三个数是多少？', F(c), [f'先求总数：{m} × 3 ＝ {m * 3}', f'再减两个数：{m * 3} − {a} − {b} ＝ {c}'], '知道平均数，先求总数。')
    n, lo = r.randint(5, 8), r.randint(85, 92)
    hi = lo + r.randint(1, 3)
    return fill(f'{n} 位评委打分。去掉一个最高分，平均 {lo} 分；去掉一个最低分，平均 {hi} 分。最高分和最低分相差多少分？', F((hi - lo) * (n - 1)),
                [f'去掉一人，还剩 {n - 1} 人', f'两次总分相差 ({hi} − {lo}) × {n - 1} ＝ {(hi - lo) * (n - 1)}', '差的就是最高分减最低分'], '去掉一个人以后，还剩几个人？', '分')


@gen('P14')
def _(r):
    a = r.randint(20, 50)
    b, c = a + r.randint(6, 12), a + r.randint(18, 30)
    hi = r.random() < .5
    bad = c + r.randint(1, 6) if hi else a - r.randint(1, 6)
    return pick(r, f'三个数是 {a}、{b}、{c}。不用计算，哪个数一看就不可能是它们的平均数？', str(bad), [str(a + 7), str(c - 7)],
                [f'最小的是 {a}，最大的是 {c}', f'平均数在 {a} 和 {c} 之间', f'{bad} 不在中间，不可能'], '平均数不会比最大的大，也不会比最小的小。')


@gen('P15')
def _(r):
    a, b = dd(r, 1.2, 9.8), r.randint(3, 12)
    if r.random() < .5:
        return fill(f'长方形长 {b} 米，宽 {fmt(a)} 米，面积是多少平方米？', a * b, ['长方形面积 ＝ 长 × 宽', f'{b} × {fmt(a)} ＝ {fmt(a * b)}'], '面积是长乘宽，不是四条边加起来。', '平方米')
    return fill(f'正方形边长 {fmt(a)} 厘米，面积是多少平方厘米？', a * a, ['正方形面积 ＝ 边长 × 边长', f'{fmt(a)} × {fmt(a)} ＝ {fmt(a * a)}'], '面积是边长乘边长，不是乘 4。', '平方厘米')


@gen('P16')
def _(r):
    b, h = r.randint(8, 20), r.randint(3, 7)
    s = h + r.randint(1, 3)
    return fill(f'平行四边形的底是 {b} 厘米，底上的高是 {h} 厘米，斜边是 {s} 厘米。面积是多少平方厘米？', F(b * h), ['平行四边形面积 ＝ 底 × 高', f'斜边 {s} 用不到', f'{b} × {h} ＝ {b * h}'], '哪条线和底垂直？那条才是高。', '平方厘米')


@gen('P17')
def _(r):
    b, h = r.randint(4, 15), r.choice([4, 6, 8, 10, 12])
    s = b * h // 2
    if r.random() < .5:
        return fill(f'三角形的底是 {b} 厘米，高是 {h} 厘米，面积是多少平方厘米？', F(s), ['三角形面积 ＝ 底 × 高 ÷ 2', f'{b} × {h} ÷ 2 ＝ {s}'], '有没有除以 2？', '平方厘米')
    return fill(f'三角形的面积是 {s} 平方厘米，底是 {b} 厘米，高是多少厘米？', F(h), ['面积 ＝ 底 × 高 ÷ 2，最后一步是除以 2', f'先乘 2：{s} × 2 ＝ {s * 2}', f'再除以底：{s * 2} ÷ {b} ＝ {h}'], '倒着求高，先乘 2。', '厘米')


@gen('P18')
def _(r):
    a = r.randint(3, 9)
    b, h = a + r.randint(2, 8), r.choice([4, 6, 8, 10])
    s = (a + b) * h // 2
    if r.random() < .6:
        return fill(f'梯形上底 {a} 厘米，下底 {b} 厘米，高 {h} 厘米，面积是多少平方厘米？', F(s), ['梯形面积 ＝ (上底 ＋ 下底) × 高 ÷ 2', f'({a} ＋ {b}) × {h} ÷ 2', f'得 {s}'], '两底先加起来，最后除以 2。', '平方厘米')
    return fill(f'梯形上底与下底的和是 {a + b} 米，高 {h} 米，面积是多少平方米？', F(s), ['知道两底的和，就可以直接用', f'{a + b} × {h} ÷ 2 ＝ {s}'], '不用分开求上底和下底。', '平方米')


@gen('P19')
def _(r):
    k = r.randint(0, 2)
    if k == 0:
        a, x = r.randint(2, 8), r.randint(2, 9) * 1000
        return fill(f'{a} 公顷 ＋ ( ？ ) 平方米 ＝ {a * 10000 + x} 平方米', F(x), [f'{a} 公顷 ＝ {a * 10000} 平方米', f'{a * 10000 + x} − {a * 10000} ＝ {x}'], '括号后面的单位是平方米，先都换成平方米。', '平方米')
    if k == 1:
        a, b = r.randint(2, 6), r.randint(1, 5)
        return fill(f'{a} 平方千米 ＋ ( ？ ) 公顷 ＝ {a + b} 平方千米', F(b * 100), [f'还差 {b} 平方千米', f'1 平方千米 ＝ 100 公顷，{b} 平方千米 ＝ {b * 100} 公顷'], '括号后面的单位是公顷。', '公顷')
    e = r.choice([200, 300, 400, 500])
    s = e * e // 10000
    o = s + r.choice([-3, 3, 5])
    return pick(r, f'一块长方形地 {o} 公顷，一块正方形地边长 {e} 米。哪块大？', '长方形大' if o > s else '正方形大', ['长方形大', '正方形大', '一样大'],
                [f'{e} × {e} ＝ {e * e} 平方米', f'{e * e} 平方米 ＝ {s} 公顷', f'{s} 公顷和 {o} 公顷比'], '一个是公顷，一个是米，先换成一样的单位。')


@gen('P20')
def _(r):
    s, n = r.choice([2, 3, 5]), r.randint(12, 30)
    return fill(f'每个小方格的边长表示 {s} 米，图形大约占 {n} 格。面积大约是多少平方米？', F(n * s * s), [f'一格：{s} × {s} ＝ {s * s} 平方米', f'{n} 格：{n} × {s * s} ＝ {n * s * s}'], '一格是多少平方米？', '平方米')


@gen('P21')
def _(r):
    a, b = r.sample(range(2, 10), 2)
    c = a * b
    return pick(r, f'因为 {a} × {b} ＝ {c}，哪句话对？', f'{a} 是 {c} 的因数', [f'{a} 是因数', f'{c} 是倍数', f'{c} 是 {a} 的因数'], ['要说清谁是谁的', f'{a} 能整除 {c}，所以 {a} 是 {c} 的因数'], '谁是谁的因数？说完整了吗？')


@gen('P22')
def _(r):
    name, m = r.choice([('2 和 3', 6), ('3 和 5', 15), ('2 和 5', 10)])
    right = m * r.randint(20 if m == 6 else 8, 60)
    bad = []
    while len(bad) < 3:
        x = r.randint(120, 900)
        if x % m and x not in bad:
            bad.append(x)
    ds = '＋'.join(str(right))
    tail = f'各位数字的和 {ds} ＝ {sum(map(int, str(right)))}' if '3' in name else '个位是 0'
    return pick(r, f'哪个数既是 {name.split()[0]} 的倍数，又是 {name.split()[2]} 的倍数？', str(right), [str(x) for x in bad], [f'{right}：个位是 {right % 10}', tail, '两个条件都满足'], '2 和 5 看个位，3 看各位数字的和。')


def _prime(n):
    return n > 1 and all(n % i for i in range(2, int(n ** .5) + 1))


@gen('P23')
def _(r):
    right = r.choice([x for x in range(11, 98) if _prime(x)])
    bad = r.sample([21, 27, 33, 39, 49, 51, 57, 63, 69, 77, 81, 87, 91, 93], 3)
    f = next(i for i in range(2, 100) if bad[0] % i == 0)
    return pick(r, '哪个数是素数？', str(right), [str(x) for x in bad], [f'{bad[0]} ＝ {f} × {bad[0] // f}，是合数', f'{right} 只有 1 和 {right} 两个因数', f'{right} 是素数'], '试一试能不能被 3 或 7 整除。')


@gen('P24')
def _(r):
    if r.random() < .5:
        a, b, m = *r.choice([(2, 3), (2, 5), (3, 5)]), r.choice([5, 7, 11])
        a, b = r.sample([a, b], 2)
        g = r.choice([x for x in (2, 3, 5) if x not in (a, b)])
        if r.random() < .5:
            return fill(f'A ＝ {g} × {a} × m，B ＝ {g} × {b} × m，A 和 B 的最大公因数是 {g * m}。m 是多少？', F(m), [f'公有的是 {g} 和 m', f'{g} × m ＝ {g * m}', f'm ＝ {g * m} ÷ {g} ＝ {m}'], '圈出两边都有的数。')
        return fill(f'A ＝ {g} × {a} × {m}，B ＝ {g} × {b} × {m}。A 和 B 的最小公倍数是多少？', F(g * a * b * m), [f'公有的：{g} 和 {m}', f'各自剩下的：{a} 和 {b}', f'{g} × {m} × {a} × {b} ＝ {g * a * b * m}'], '公有的只乘一次，剩下的都要乘。')
    x, y = r.choice([(12, 18), (24, 36), (16, 24), (30, 45), (48, 60), (20, 30), (18, 30), (28, 42)])
    g = math.gcd(x, y)
    return fill(f'两根木条长 {x} 分米和 {y} 分米，锯成同样长的小段，没有剩余。每段最长多少分米？', F(g), ['同样长、没有剩余、最长 → 最大公因数', f'{x} ÷ {g} ＝ {x // g}，{y} ÷ {g} ＝ {y // g}', f'最长 {g} 分米'], '“同样长、最长”是在求什么？', '分米')


@gen('P25')
def _(r):
    if r.random() < .5:
        a, b = r.choice([(3, 4), (4, 9), (5, 8), (7, 9), (8, 9), (5, 6), (3, 8)])
        return fill(f'{a} 和 {b} 互素，它们的最小公倍数是多少？', F(a * b), ['互素：最小公倍数是两个数的积', f'{a} × {b} ＝ {a * b}'], '互素时，最大公因数才是 1。')
    a = r.randint(4, 12)
    b = a * r.randint(2, 5)
    big = r.random() < .5
    return fill(f'{a} 和 {b} 的{"最小公倍数" if big else "最大公因数"}是多少？', F(b if big else a), [f'{b} 是 {a} 的倍数', f'最大公因数是小数 {a}，最小公倍数是大数 {b}'], '先看大数是不是小数的倍数。')


@gen('P26')
def _(r):
    g = r.choice([2, 3, 4, 5, 6])
    a, b = r.choice([(2, 3), (3, 4), (2, 5), (3, 5), (4, 5)])
    return fill(f'两个数的最大公因数是 {g}，最小公倍数是 {g * a * b}。其中一个数是 {g * a}，另一个数是多少？', F(g * b), [f'两数的积 ＝ {g} × {g * a * b} ＝ {g * g * a * b}', f'{g * g * a * b} ÷ {g * a} ＝ {g * b}'], '最大公因数乘最小公倍数，就是两个数的积。')


@gen('P27')
def _(r):
    a, b = r.sample(range(1, 9), 2)
    if r.random() < .6:
        return pick(r, f'第 {a} 列第 {b} 行，用数对怎么写？', f'({a}，{b})', [f'({b}，{a})', f'({a}，{a})'], ['先写列，再写行', f'列是 {a}，行是 {b}', f'写作 ({a}，{b})'], '数对先写列，还是先写行？')
    c = r.choice([x for x in range(1, 9) if x not in (a, b)])
    return pick(r, f'哪个位置和 ({a}，{b}) 在同一列？', f'({a}，{c})', [f'({c}，{b})', f'({b}，{a})'], ['第一个数表示列', f'({a}，{c}) 的第一个数也是 {a}'], '看第一个数是不是相同。')


@gen('P28')
def _(r):
    h, m, a, b, c, w = r.choice([6, 7]), r.choice([0, 10, 20, 30]), 5, r.choice([5, 10]), r.choice([15, 20]), r.choice([15, 20, 25])

    def t(x):
        x += h * 60 + m
        return f'{x // 60}:{x % 60:02d}'
    s = a + b + c + w
    return pick(r, f'{t(0)} 起床。整理床铺 {a} 分钟，洗漱 {b} 分钟，吃早饭 {c} 分钟，听广播 {c} 分钟，走路上学 {w} 分钟。最早几点到学校？', t(s), [t(s + c), t(s - c)],
                ['吃早饭时可以听广播，只算一次', f'{a} ＋ {b} ＋ {c} ＋ {w} ＝ {s} 分钟', f'{t(0)} 过 {s} 分钟是 {t(s)}'], '哪两件事可以同时做？有没有漏掉一件？')


@gen('P29')
def _(r):
    cap, m = r.choice([2, 2, 3]), r.choice([2, 3, 4, 5])
    n = r.choice([3, 5, 7] if cap == 2 else [4, 5, 7])
    k = -(-2 * n // cap)
    return fill(f'平底锅每次最多煎 {cap} 条鱼，两面都要煎，每面 {m} 分钟。煎 {n} 条鱼至少要几分钟？', F(k * m), [f'{n} 条鱼一共有 {2 * n} 面', f'每次煎 {cap} 面，要 {k} 次', f'{k} × {m} ＝ {k * m}'], '数一数一共有几面。', '分钟')


@gen('P30')
def _(r):
    g, k = r.choice([5, 10, 20, 30]), r.randint(4, 12)
    if r.random() < .6:
        return fill(f'一条路长 {g * k} 米，每隔 {g} 米装一盏路灯，两端都装。一共要几盏？', F(k + 1), [f'段数：{g * k} ÷ {g} ＝ {k}', f'两端都装，要加 1：{k + 1} 盏'], '求出的是段数，两端都装要加几？', '盏')
    return fill(f'圆形花坛一圈长 {g * k} 米，每隔 {g} 米装一盏灯。一共要几盏？', F(k), [f'段数：{g * k} ÷ {g} ＝ {k}', '围成一圈，盏数和段数相等'], '围成一圈，头和尾是同一盏。', '盏')


@gen('P31')
def _(r):
    a, b = r.choice([(54, 72), (40, 60), (50, 75), (60, 80), (45, 60)])
    m, k = math.lcm(a, b), r.choice([5, 10, 15, 20])
    n = m // a + m // b - 1
    return fill(f'两人从同一点出发，绕环形路走一圈，都回到出发点。步长分别是 {a} 厘米和 {b} 厘米，一共留下 {n * k} 个脚印（重合的算 1 个）。这条路长多少米？', F(m * k, 100),
                [f'每 {m} 厘米重合一次', f'这一段有 {m // a} ＋ {m // b} − 1 ＝ {n} 个脚印', f'{n * k} ÷ {n} ＝ {k} 段，{m} × {k} ＝ {m * k} 厘米 ＝ {fmt(F(m * k, 100))} 米'], '先找第一次重合的地方，再看单位是不是米。', '米')


@gen('H1')
def _(r):
    a, b, c = d(r, 1.11, 9.99, '0.01'), dd(r, 1.1, 20.9), dd(r, .11, .99, '0.01')
    s = [fmt(a), fmt(b), fmt(c)]

    def line(v):
        return f'{v[0]} × {v[1]} − {v[2]}'
    bad = set()
    while len(bad) < 3:
        i = r.randrange(3)
        t = s[i]
        j = r.choice([x for x in range(len(t)) if t[x] != '.'])
        k = r.randrange(3)
        if k == 0 and len(t) > 3 and not t.endswith('.', 0, j):
            u = t[:j] + t[j + 1:]
        elif k == 1 and j + 1 < len(t) and t[j + 1] != '.':
            u = t[:j] + t[j + 1] + t[j] + t[j + 2:]
        else:
            u = t[:j] + str((int(t[j]) + r.randint(1, 8)) % 10) + t[j + 1:]
        if u != t and u[0] != '.' and u[-1] != '.' and u.count('.') == t.count('.'):
            bad.add(line(s[:i] + [u] + s[i + 1:]))
    return pick(r, f'原题是 {line(s)}。哪一行抄对了？', line(s), sorted(bad), ['手指着数字，一个一个对', f'正确的是 {line(s)}'], '一个数字一个数字地对。')


@gen('H2')
def _(r):
    x, k, q = dd(r, 1.1, 2.4), r.choice([3, 4, 5]), r.choice([F(r.randint(11, 40)), F(r.randint(11, 40)) + F(1, 2)])
    b = dd(r, .11, .89, '0.01')
    y = x * k
    return fill(f'{fmt(y * q)} ÷ [{k} × ({fmt(x + b)} − {fmt(b)})] ＝ ？', q, [f'小括号：{fmt(x + b)} − {fmt(b)} ＝ {fmt(x)}', f'中括号：{k} × {fmt(x)} ＝ {fmt(y)}', f'最后一步也要算：{fmt(y * q)} ÷ {fmt(y)} ＝ {fmt(q)}'], '算到最后一个得数了吗？')


def make(code, r=None):
    r = r or random.Random()
    q = GEN[code](r)
    q.update(item=code, kind='short', rule=ITEMS[code]['rule'], small=ITEMS[code]['small'])
    return q


def check_steps(sol):
    """解答里每个完整的等式都要成立，供测试使用。"""
    import re
    bad = []
    for line in sol:
        for m in re.finditer(r'[(\d][\d.()\[\] ＋−×÷]*[＋−×÷][\d.()\[\] ＋−×÷]*＝ ?\d+(?:\.\d+)?(?!\d*[.…])', line):
            e = m[0]
            if re.search(r'[□＋−×÷]\s*$', line[:m.start()]):      # “□ × 3 ＋ 1 ＝ 10”要整个看，不能从 3 开始截
                continue
            a, b = e.split('＝')
            if value(a) != value(b):
                bad.append(e)
    return bad
