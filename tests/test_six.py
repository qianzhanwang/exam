"""应用题：每种题型随机出 400 道，检查等式、答案、六步的标准答案和常见错法。"""
import random
import re
import unittest

from app import six
from app.expr import num, value

TYPES = ('T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7')


class SixTest(unittest.TestCase):
    def test_all_types(self):
        for code in TYPES:
            for seed in range(400):
                noise = seed % 2 == 1
                q = six.make(code, random.Random(seed), noise=noise)
                with self.subTest(code=code, seed=seed, q=q['q']):
                    self.assertTrue(six.verify(q))
                    self.assertGreater(num(q['ans']), 0)
                    last = re.findall(r'\d+(?:\.\d+)?', q['sol'][-1])[-1]
                    self.assertEqual(num(last), num(q['ans']))
                    for line in q['sol']:
                        for e in re.findall(r'[(\d][\d.() ＋−×÷]*[＋−×÷][\d.() ＋−×÷]*＝ ?\d+(?:\.\d+)?', line):
                            a, b = e.split('＝')
                            self.assertEqual(value(a), value(b), e)
                    self.assertEqual('哪个数用不到' in str(q['steps'][1]), noise)
                    for s in q['steps']:
                        for m in s['micros']:
                            if m['k'] == 'choice':
                                self.assertGreaterEqual(len(m['opts']), 2)
                                self.assertEqual(m['opts'].count(m['ans']), 1)
                            if m['k'] == 'input':
                                e = six.EXPR.search(m['q'])
                                if e and '再' not in m['q'] and '段，' not in m['q']:
                                    self.assertEqual(value(e[1]), num(m['ans']), m['q'])
                            self.assertFalse(set(six.SECRET) & set(six.public(m)))
                    self.assertEqual(len(six.example(q)['steps']), 6)
                    # 撤掉提示以后，仍然能一步步做完
                    f = six.fade(q)['steps'][4]['micros']
                    self.assertTrue(all(six.check(m, six.solution(m))[0] for m in f))
                    for a, b in zip(f[::2], f[1::2]):
                        self.assertEqual(value(a['canon']), num(b['ans']))

    def test_variety(self):
        """每种题型都有多种说法，防止背模板。"""
        for code in TYPES:
            shapes = {re.sub(r'\d+(\.\d+)?', '#', six.make(code, random.Random(i))['q']) for i in range(600)}
            self.assertGreaterEqual(len(shapes), 9, code)

    def test_equation_step(self):
        """他原来的错法必须判错，换个写法必须判对。"""
        m = six.tiles('□ × 3 ＋ 1.8 ＝ 25.8', ['25.8', '3', '1.8', '□'], num('8'), '')
        for good in ('□ × 3 ＋ 1.8 ＝ 25.8', '25.8 ＝ 3 × □ ＋ 1.8', '(25.8 − 1.8) ÷ 3 ＝ □', '□ × 3 ＝ 25.8 − 1.8', '□ ＋ □ ＋ □ ＋ 1.8 ＝ 25.8'):
            self.assertTrue(six.check(m, good)[0], good)
        for bad in ('25.8 × 3 ＋ 1.8 ＝ □', '□ × 3 − 1.8 ＝ 25.8', '□ ＝ □', '□ × 3 ＝ 25.8', '25.8 ＋ ＝ □', '', None):
            self.assertFalse(six.check(m, bad)[0], bad)

    def find(self, code, word, **kw):
        return next(q for q in (six.make(code, random.Random(i), **kw) for i in range(200)) if word in q['q'] + q['eq'])

    def test_traps(self):
        """常见错法要说得出错在哪里。"""
        q = self.find('T1', '', reverse=True)
        _, _, n, _, e, _, B = six.tokens(q['eq'])
        m = q['steps'][3]['micros'][0]
        self.assertIn('你把', six.check(m, f'{B} × {n} ＋ {e} ＝ □')[1])
        self.assertIn('才是', six.check(m, f'□ × {n} − {e} ＝ {B}')[1])
        first = six.fade(q)['steps'][4]['micros'][0]
        ok, msg = six.check(first, f'{B} ÷ {n}')
        self.assertFalse(ok)
        self.assertIn('先做了除法', msg)
        self.assertEqual(six.skip(first, f'({B} − {e}) ÷ {n}'), 2)

        q = self.find('T5', '长方形')
        L, w = re.search(r'\((\d+) − (\d+)', q['eq']).groups()
        m = q['steps'][3]['micros'][0]
        self.assertTrue(six.check(m, f'({L} − {w} − {w}) × {w} ＝ □')[0])
        self.assertIn('两条', six.check(m, f'({L} − {w}) × {w} ＝ □')[1])

        q = self.find('T4', '', reverse=False, noise=True)
        a, _, b, c = re.findall(r'\d+', q['eq'])[:4]
        m = q['steps'][3]['micros'][0]
        self.assertTrue(six.check(m, f'({a} × 2 ＋ {b} ＋ {c}) ÷ 3 ＝ □')[0])
        self.assertIn('同一天', six.check(m, f'({a} ＋ {a} ＋ {b} ＋ {c}) ÷ 4 ＝ □')[1])
        self.assertIn('没有关系', six.check(m, f'({a} ＋ {a} ＋ {b} ＋ {c} ＋ {m["noise"]}) ÷ 3 ＝ □')[1])


if __name__ == '__main__':
    unittest.main()
