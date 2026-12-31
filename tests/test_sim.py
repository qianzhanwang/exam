"""模拟孩子连续练 28 天。检查练习每天都打得开、丢过分的项目都轮得到、题量合适、会了能升级。"""
import collections
import os
import pathlib
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

os.environ.setdefault('DATA_DIR', tempfile.mkdtemp())

from app import config, db, service, six  # noqa: E402

try:
    from app import seed
except ImportError:
    seed = None

TYPES = [f'T{i}' for i in range(1, 8)]


class X:
    """每次操作单独提交，和真实使用一样。"""

    def __getattr__(self, name):
        def f(*a, **k):
            with db.tx() as c:
                return getattr(service, name)(c, *a, **k)
        return f


X = X()


def run(p, days=28, grade=True, seed_=1, mini=True):
    rnd, day = random.Random(seed_), [datetime(2027, 1, 1, 19, tzinfo=timezone(timedelta(hours=8)))]
    out = dict(first={}, taps=[], levels=[], stages=[], seen=collections.Counter())
    with mock.patch.object(config, 'DATA', pathlib.Path(tempfile.mkdtemp())), mock.patch.object(service, 'now', lambda: day[0]), mock.patch.object(service, 'rng', random.Random(seed_ + 100)):
        db.init()
        with db.tx() as c:
            seed.load(c)
            out['lost'] = [k for k, v in service.fold(c).items() if v['lost'] > 0]
        for d in range(1, days + 1):
            qid, taps = X.start_quiz('daily')['id'], 0
            while True:
                items = X.load_quiz(qid)['items']
                i = next((k for k, x in enumerate(items) if not service.closed(x)), None)
                if i is None:
                    break
                it, taps = items[i], taps + 1
                q, st = it['q'], it['st']
                code = q['item']
                good = p(code, q)
                if it['kind'] == 'short':
                    out['seen'][code] += not st.get('retry')
                    bad = '77777' if not q['opts'] else rnd.choice([o for o in q['opts'] if o != q['ans']])
                    X.answer_short(qid, i, q['ans'] if rnd.random() < good else bad, False, 5)
                elif it['kind'] == 'paper':
                    taps -= 1
                    X.paper_photo(qid, i, 'x.jpg')
                    if grade:
                        X.paper_confirm(qid, i, 'ok' if rnd.random() < good else 'wrong', 4)
                else:
                    plan = service._plan(st)
                    pos = st.get('pos') or [plan[0], 0]
                    out['seen'][code] += it['kind'] == 'six' and not st.get('pos')
                    m = q['steps'][pos[0] - 1]['micros'][pos[1]]
                    X.answer_six(qid, i, pos[0], pos[1], six.solution(m) if rnd.random() < good ** (1 / 6) else '乱写', False, 5)
                if code not in out['first'] and it['kind'] != 'drill':
                    out['first'][code] = d
            out['taps'].append(taps)
            if mini and d % 7 == 0:
                mid = X.mini_create(d == 28)
                X.mini_confirm(mid, [dict(result='ok' if rnd.random() < p(q['item'], q) else 'wrong') for q in X.get_paper(mid)['data']['questions']])
            with db.tx() as c:
                f = service.fold(c)
                out['levels'].append([f[t]['level'] for t in TYPES])
                out['stages'].append([service.stage(c, t) for t in TYPES])
                out['state'] = f
            day[0] += timedelta(days=1)
    return out


KIDS = dict(都会=lambda k, q: 1, 六成会=lambda k, q: .6, 三成会=lambda k, q: .3, 乱猜=lambda k, q: 1 / len(q['opts']) if q.get('opts') else .02)


class SimTest(unittest.TestCase):
    def test_month(self):
        if not seed:
            self.skipTest('仓库里没有考卷数据')
        for name, p in KIDS.items():
            for s in range(3):
                with self.subTest(kid=name, seed=s):
                    r = run(p, seed_=s)
                    late = [k for k in r['lost'] if r['first'].get(k, 99) > 28]
                    self.assertEqual(late, [])
                    self.assertLessEqual(max(r['first'][k] for k in r['lost'] if k[0] != 'T'), 21)
                    self.assertLessEqual(sum(r['taps']) / 28, 36)
                    good = sum((r['state'][k]['level'] or 0) >= 3 for k in r['lost'])
                    if name == '都会':
                        self.assertGreaterEqual(good, len(r['lost']) * .7)
                    if name == '乱猜':
                        self.assertLessEqual(good, 3)

    def test_no_parent(self):
        if not seed:
            self.skipTest('仓库里没有考卷数据')
        """家长一直不批改，也不出小卷，练习仍然能轮换下去。"""
        r = run(KIDS['六成会'], grade=False, mini=False)
        self.assertTrue(set(r['lost']) <= set(r['first']))


if __name__ == '__main__':
    unittest.main()
