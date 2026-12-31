"""和 DeepSeek 有关的全部调用。它只负责看图、找错因、换故事和讲解；对错和级别由程序决定。"""
import base64
import io
import json
import logging
import re
import urllib.error
import urllib.request

from PIL import Image, ImageOps

from . import config
from . import settings
from .catalog import ITEMS

log = logging.getLogger('ai')


class AIError(Exception):
    """message 可以直接给家长看。"""


def _request(path, body=None, timeout=280):
    key = config.api_key()
    if not key:
        raise AIError('还没有设置 DeepSeek Key，请在 .env 里填写。')
    req = urllib.request.Request(config.BASE_URL + path, data=json.dumps(body).encode() if body else None,
                                 headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as f:
            return json.load(f)
    except urllib.error.HTTPError as e:
        log.warning('deepseek http %s %s', e.code, e.read()[:300])
        raise AIError({401: 'DeepSeek Key 无效，请检查 .env。', 402: 'DeepSeek 余额不足，请先充值。',
                       429: 'DeepSeek 太忙，请过一会儿再试。'}.get(e.code, f'DeepSeek 返回错误（{e.code}），请稍后再试。')) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning('deepseek network %r', e)
        raise AIError('连不上 DeepSeek，请检查网络后再试。') from e


def balance():
    r = _request('/user/balance', timeout=15)
    b = (r.get('balance_infos') or [{}])[0]
    return {'ok': bool(r.get('is_available')), 'balance': b.get('total_balance', '0'), 'currency': b.get('currency', 'CNY')}


def chat(system, content, think=False, max_tokens=16000):
    body = {'model': config.MODEL, 'max_tokens': max_tokens, 'response_format': {'type': 'json_object'},
            'thinking': {'type': 'enabled' if think else 'disabled'},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': content}]}
    if think:
        body['reasoning_effort'] = 'high'
    r = _request('/chat/completions', body)
    c = r['choices'][0]
    log.info('deepseek usage %s finish=%s', json.dumps(r.get('usage', {})), c.get('finish_reason'))
    if c.get('finish_reason') == 'length':
        raise AIError('这一页内容太多，没有读完。请分成两张拍。')
    text = re.sub(r'^\s*```(?:json)?|```\s*$', '', c['message'].get('content') or '')
    try:
        return json.loads(text)
    except ValueError as e:
        raise AIError('DeepSeek 返回的内容不完整，请再试一次。') from e


def _part(img):
    if max(img.size) > 2000:
        img = img.copy()
        img.thumbnail((2000, 2000))
    b = io.BytesIO()
    img.convert('RGB').save(b, 'JPEG', quality=88)
    return {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()}}


READ = '''你是抄写员，负责把一张小学数学卷的照片原样抄成 JSON。你只抄写，不解题，不判断对错。

最重要的规则：学生写错了，就照着错的抄。绝不能把正确答案当成学生写的字。你抄的内容和正确答案不同是正常的，因为这是一张错很多的卷子。

1. 每个小题一条，不漏题。照片按块给出，相邻两块有重叠，重叠处不要重复抄。只露出半句的题，用看得完整的那一块。
2. text：印刷体题目原样抄，用普通文字和 Unicode 符号，不用 LaTeX。选择题带上选项。
3. student：学生第一次写的内容，过程和得数都抄。没写就填空字符串。
4. fix：订正的内容，照字迹抄。写着“订”“订:”的，或明显是后来补在旁边空白处的，都算订正。没有就填空字符串。
5. pen：只描述红笔在这道题上画了什么形状：cross 是叉（两笔交叉，或像 X、α、d 的一团红色短笔画），tick 是勾（一条很长、不打圈的斜线，常常划过好几道题），none 是没有，unclear 是看不准。只要笔画自己绕了圈或有交叉点，像 α、d、R、9、ℓ，就是 cross，不是 tick。算式看起来对、没有订正，都不能作为判成 tick 的理由；看不准就填 unclear。
6. unsure：看不清、被涂改、被红笔盖住、有两种读法的字，写明位置和可能的读法。宁可多写。
7. full：小题满分，填整数。只写了大题总分、又能平分成整数时就平分；分不匀或不知道就填 null。

输出：{"title":"","questions":[{"no":"","section":"","text":"","full":null,"student":"","fix":"","pen":"none","unsure":[]}]}'''

ANALYSE = '''你在帮家长分析一张上海五年级（五四制）数学卷的错题。下面是抄好的题目、学生第一次写的 student、订正 fix、红笔 pen。
每道题输出一条，i 和输入相同：
- answer：你自己算出的正确答案，简短写。题目需要看图才能算的，填空字符串。
- item：从代号表里选最贴切的一个；都不合适填空字符串。应用题优先选 T 开头的；知道总钱数、先去掉一部分再求另一部分的（买东西、电费）选 T3。
- fix_ok：订正对不对，true 或 false；没有订正或不知道填 null。
- cause：pen 是 cross 或 student 明显错的题才填：method 方法或概念错；copy 抄错数；unfinished 没算完；pending 第一次空着。其他填 none。
- step：只有应用题的错题填，1 圈问题 2 找1份或总数 3 画图 4 写等式 5 倒推 6 代回；空着或不知道填 0。
- note：一句话说清 student 里第一处出错的地方，不超过 30 个字；没有错填空字符串。
代号表：
%CODES%
输出 JSON：{"items":[{"i":0,"answer":"","item":"","fix_ok":null,"cause":"none","step":0,"note":""}]}'''


def _cut(path, rows):
    img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    w, h = img.size
    cols = [(0, .54, '左'), (.46, 1, '右')] if w > h * 1.15 else [(0, 1, '')]
    bands = [(0, 1, '')] if rows == 1 else [(0, .56, '上'), (.44, 1, '下')]
    out = []
    for a, b, cn in cols:
        for t, d, rn in bands:
            p = img.crop((int(w * a), int(h * t), int(w * b), int(h * d)))
            if max(p.size) < 1500:                       # 小图放大一些，手写小数点更容易看清
                k = 1500 / max(p.size)
                p = p.resize((int(p.width * k), int(p.height * k)), Image.LANCZOS)
            out += [{'type': 'text', 'text': f'{cn}{rn}块：' if cn or rn else '整页：'}, _part(p)]
    return out


def read_page(path, rows=2, think=True):
    r = chat(READ, _cut(path, rows) + [{'type': 'text', 'text': '请按规则抄写这一页，只抄写，不解题。'}], think=think, max_tokens=60000)
    qs = [q for q in r.get('questions') or [] if isinstance(q, dict) and str(q.get('text') or '').strip()]
    if not qs:
        raise AIError('这张照片里没有认出题目，请把纸压平、对准后重拍。')
    return {'title': str(r.get('title') or '')[:60], 'questions': qs}


def analyse(questions):
    slim = [{'i': i, **{k: q.get(k) for k in ('no', 'text', 'student', 'fix', 'pen')}} for i, q in enumerate(questions)]
    codes = '\n'.join(f"{c} {x['name']}：{x['rule']}" for c, x in ITEMS.items() if x['kind'] in ('point', 'type'))
    r = chat(ANALYSE.replace('%CODES%', codes), json.dumps(slim, ensure_ascii=False), think=True, max_tokens=60000)
    return {x['i']: x for x in r.get('items') or [] if isinstance(x, dict) and isinstance(x.get('i'), int)}


ONE = '''你在帮家长看一道小学应用题的手写作业照片。只抄写学生写的内容，写错了也照抄，不要替他改正。
输出 JSON：{"drawn":是否画了图,"work":"学生写的算式，照抄","final":"最后得数，只写数字，没写就空字符串","unit":"学生写的单位","step":0,"note":"","unsure":[]}
step：如果做错了，填第一处出错的步骤，1 圈问题 2 找1份或总数 3 画图 4 写等式 5 倒推或计算 6 代回和单位；做对了填 0。
note：一句话说清错在哪里，不超过 30 个字。看不清的字写进 unsure。'''

MANY = '''你在帮家长看一张小学数学小卷的照片。题目已经给出，照片里是学生的手写作答。只抄写，不要替学生改正。
每道题输出一条，i 和输入相同：final 是学生的最后得数，填空题只写数字，选择题写选中的那一项的完整内容，没写就填空字符串；step 只有应用题做错时填，1 圈问题 2 找1份或总数 3 画图 4 写等式 5 倒推或计算 6 代回和单位，其他填 0；note 一句话说错在哪里；unsure 写看不清的地方。
输出 JSON：{"items":[{"i":0,"final":"","step":0,"note":"","unsure":[]}]}'''

TELL = '''你给一名数学基础薄弱的上海五年级学生讲题。他刚做错了一道题。
要求：
- 正好 3 句话，每句不超过 40 个字，口气平和，不夸张，不批评。
- %SCOPE%第 1 句根据“哪里不对”，帮他看出自己的答案有问题；第 2 句把“小例子”换成更好懂的说法，里面的数字和得数必须照抄，不能另编例子；第 3 句回到原题，只提示“第一步”，用问句结尾。
- 每句话都要完全正确，没把握的话不要说。
- 不能说出原题的最后答案。
- 不知道的数写 □。不要出现：方程、移项、未知数、设、负数、公式变形。
输出 JSON：{"screens":["","",""]}'''
AUDIT = '''你是严格的小学数学审稿人。检查讲给五年级学生的 3 句话：数学上有没有任何错误或说不通的地方，例子的数字和得数对不对，学生能不能看懂。只要有一处不对或含糊，ok 就填 false。
输出 JSON：{"ok":true,"why":""}'''
BANNED = tuple(settings.BANNED) + ('$', '\\')


def _step(v):
    return v if isinstance(v, int) and 0 <= v <= 6 else 0


def grade_one(path, q):
    r = chat(ONE, _cut(path, 1) + [{'type': 'text', 'text': '题目：' + q['q'] + '\n请抄写学生的作答，输出 JSON。'}], think=True, max_tokens=20000)
    m = re.search(r'\d+(?:\.\d+)?', str(r.get('final') or ''))
    return dict(drawn=bool(r.get('drawn')), work=str(r.get('work') or '')[:600], final=m.group(0) if m else '', unit=str(r.get('unit') or '')[:20],
                step=_step(r.get('step')), note=str(r.get('note') or '')[:80], unsure=[str(u)[:120] for u in r.get('unsure') or []][:5])


def grade_many(paths, questions):
    parts = []
    for p in paths:
        parts += _cut(p, 2)
    slim = [dict(i=i, 题目=q['q'], 选项=q.get('opts') or []) for i, q in enumerate(questions)]
    r = chat(MANY, parts + [{'type': 'text', 'text': '题目：' + json.dumps(slim, ensure_ascii=False)}], think=True, max_tokens=30000)
    out = {}
    for x in r.get('items') or []:
        if isinstance(x, dict) and isinstance(x.get('i'), int) and 0 <= x['i'] < len(questions):
            f = str(x.get('final') or '').strip()
            if not questions[x['i']].get('opts'):
                m = re.search(r'\d+(?:\.\d+)?', f)
                f = m.group(0) if m else ''
            out[x['i']] = dict(final=f, step=_step(x.get('step')), note=str(x.get('note') or '')[:80], unsure=[str(u)[:120] for u in x.get('unsure') or []][:4])
    return out


def explain(q, said, first='', scope=''):
    """first：系统已经认出的错因。给了它，第 1 句就照用，不让模型去猜学生是怎么想的。"""
    from .short import check_steps
    info = dict(题目=q['q'], 正确答案=q['ans'], 第一步=q['sol'][0], 小例子=q.get('small') or q['rule'], 用到的规则=q['rule'])
    info.update({'第1句（已经写好，照抄）': first} if first else dict(学生的答案=said, 哪里不对=q.get('why', '')))
    ask = json.dumps(info, ensure_ascii=False)
    system = TELL.replace('%SCOPE%', f'教材范围：{scope}。只用这里的说法，不超出五年级上册。' if scope else '')
    for _ in range(2):
        s = [str(x).strip() for x in chat(system, ask, think=True, max_tokens=8000).get('screens') or []]
        if len(s) != 3:
            continue
        s[0] = first or s[0]
        leak = any(re.search(r'(?:＝|=|是|得)\s*' + re.escape(q['ans']) + r'(?![\d.])', x) for x in s)
        if all(4 <= len(x) <= 60 for x in s[1 if first else 0:]) and not leak and not any(b in x for b in BANNED for x in s) and not any(settings.banned(x) for x in s) and not check_steps([x.replace('=', '＝') for x in s]):
            note = ('\n教材范围：' + scope if scope else '') + '\n要审的 3 句话：' + json.dumps(s, ensure_ascii=False)
            if chat(AUDIT, ask + note, think=True, max_tokens=8000).get('ok') is True:
                return s
    raise AIError('这次没有讲好，请看上面的讲解，或者问问家长。')


def scenes(grp, sample):
    keys = {'mul': 'a 和 b 是两样可以比较数量的东西，a 是 1 份、b 有几倍那么多，m 固定写“数量”，u 是单位',
            'sum': 'x 和 y 是一次买的两样东西，x 每件卖 6 到 13 元，y 每件卖 2 到 5 元，要符合实际价格，cx 和 cy 是它们的量词，都能数成整数',
            'avg': 's 是地点，v 是动词，t 是东西，u 是单位，每天几十到一百多'}[grp]
    s = {k: v for k, v in sample.items() if isinstance(v, str)}
    r = chat('你为小学五年级应用题想生活场景。名字简短、常见，两样东西的数量关系要合理。只给名字和单位，不要数字。输出 JSON：{"items":[...]}',
             f'格式例子：{json.dumps(s, ensure_ascii=False)}。说明：{keys}。请想 5 个不同的新场景，输出 JSON。', max_tokens=1500)
    return [x for x in r.get('items') or [] if isinstance(x, dict)][:5]


def solve(text):
    r = chat('你做小学数学题。只输出 JSON：{"answer":"最后得数，只写数字"}', text, think=True, max_tokens=8000)
    m = re.search(r'\d+(?:\.\d+)?', str(r.get('answer') or ''))
    return m.group(0) if m else ''
