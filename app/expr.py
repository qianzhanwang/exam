"""小学算式的解析与验算，全程用分数，不用 eval。"""
import re
from fractions import Fraction as F

TOKEN = re.compile(r'\d+(?:\.\d+)?|[+\-*/()=□]')
TRANS = str.maketrans({'＋': '+', '−': '-', '－': '-', '–': '-', '×': '*', '·': '*', '÷': '/', '＝': '=',
                       '（': '(', '）': ')', '[': '(', ']': ')', '［': '(', '］': ')', 'x': '□', 'X': '□'})


class ExprError(ValueError):
    pass


def tokens(s):
    s = re.sub(r'\s', '', str(s).translate(TRANS))
    out = TOKEN.findall(s)
    if ''.join(out) != s:
        raise ExprError('算式里有不认识的符号')
    return out


def _parse(toks, box):
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def take():
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def atom():
        t = peek()
        if t is None:
            raise ExprError('算式没写完')
        if t == '(':
            take()
            v = add()
            if peek() != ')':
                raise ExprError('括号没有配对')
            take()
            return v
        if t == '□':
            take()
            if box is None:
                raise ExprError('还有不知道的数')
            return F(box)
        if re.match(r'\d', t):
            return F(take())
        raise ExprError('算式的写法不对')

    def mul():
        v = atom()
        while peek() in ('*', '/'):
            op, r = take(), atom()
            if op == '/' and r == 0:
                raise ExprError('不能除以 0')
            v = v * r if op == '*' else v / r
        return v

    def add():
        v = mul()
        while peek() in ('+', '-'):
            op, r = take(), mul()
            v = v + r if op == '+' else v - r
        return v

    v = add()
    if pos != len(toks):
        raise ExprError('算式的写法不对')
    return v


def value(s, box=None):
    return _parse(tokens(s), box)


def balanced(eq, box):
    """等式两边是否相等；没有等号时报错。"""
    t = tokens(eq)
    if t.count('=') != 1:
        raise ExprError('等式里要有一个等号')
    i = t.index('=')
    return _parse(t[:i], box) == _parse(t[i + 1:], box)


def num(s):
    """把学生输入的数变成分数，允许带空格；不是数就返回 None。"""
    m = re.fullmatch(r'\s*(\d+(?:[.．]\d+)?)\s*', str(s).translate(str.maketrans('０１２３４５６７８９。', '0123456789.')))
    return F(m.group(1).replace('．', '.')) if m else None


def fmt(v):
    """分数转成小数写法；除不尽时报错，避免题目里出现无限小数。"""
    v = F(v)
    if v < 0:
        return '−' + fmt(-v)
    for k in range(7):
        n = v * 10 ** k
        if n.denominator == 1:
            s = str(n.numerator)
            return s if k == 0 else (s.zfill(k + 1)[:-k] + '.' + s.zfill(k + 1)[-k:])
    raise ExprError('除不尽')


def half_up(v, k):
    n = F(v) * 10 ** k
    q = (2 * n.numerator + n.denominator) // (2 * n.denominator)
    s = str(q).zfill(k + 1)
    return s[:-k] + '.' + s[-k:] if k else s
