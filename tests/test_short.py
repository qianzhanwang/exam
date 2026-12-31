"""短题：每个考点随机出 300 道，检查答案、选项和解答里的每个等式。"""
import random
import re
import unittest

from app import catalog, short
from app.expr import num, value


class ShortTest(unittest.TestCase):
    def test_every_point_has_generator(self):
        need = {c for c, x in catalog.ITEMS.items() if x['kind'] in ('point', 'habit')}
        self.assertEqual(need, set(short.GEN))

    def test_answers(self):
        for code in short.GEN:
            for seed in range(300):
                q = short.make(code, random.Random(seed))
                with self.subTest(code=code, seed=seed, q=q['q']):
                    if q['opts']:
                        self.assertEqual(q['opts'].count(q['ans']), 1)
                        self.assertGreaterEqual(len(set(q['opts'])), 3)
                    else:
                        self.assertGreater(num(q['ans']), 0)
                        self.assertLessEqual(len(q['ans']), 8)
                    self.assertEqual(short.check_steps(q['sol']), [])
                    m = re.fullmatch(r'([\d.()\[\] ＋−×÷]+) ＝ ？', q['q'])
                    if m:
                        self.assertEqual(value(m[1]), num(q['ans']))


if __name__ == '__main__':
    unittest.main()
