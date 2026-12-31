"""规则和完整流程：录卷 → 练习 → 小卷 → 错题库更新 → 撤销。DeepSeek 用假数据代替。"""
import io
import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

os.environ['DATA_DIR'] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import ai, db, rules, service, six  # noqa: E402

try:
    from app import seed
except ImportError:
    seed = None
from app.main import app  # noqa: E402


def jpg():
    b = io.BytesIO()
    Image.new('RGB', (300, 200), 'white').save(b, 'JPEG')
    return b.getvalue()


class RuleTest(unittest.TestCase):
    def test_design_example(self):
        """设计方案第二节的例子，每一步的级别和优先分都要一致。"""
        s, got = dict(rules.START), []
        plan = [('school', 'wrong', 1, 5), ('screen', 'hint', 1, 0), ('screen', 'ok', 1, 0), None, ('screen', 'wrong', 2, 0),
                ('screen', 'ok', 2, 0), ('paper', 'ok', 3, 0), ('mini', 'ok', 3, 0)]
        day = 1
        for p in plan:
            if p:
                day = p[2]
                s = rules.apply(s, dict(kind=p[0], result=p[1], lost=p[3], day=f'2027-01-0{day}'), 2)
            else:
                day = 2
            got.append((rules.LEVELS[s['level']], rules.priority(s, 'A', f'2027-01-0{day}')))
        self.assertEqual(got, [('不会', 5), ('有提示会', 4), ('自己会', 2.5), ('自己会', 4.5), ('有提示会', 4.8), ('自己会', 3.0), ('隔天会', 1.2), ('混卷会', 0)])

    def test_caps(self):
        s = dict(rules.START, level=2, ok_day='2027-01-01')
        ev = dict(result='ok', day='2027-01-05')
        self.assertEqual(rules.apply(s, dict(ev, kind='screen'), 2)['level'], 2)       # 应用题光点屏幕，不算隔天会
        self.assertEqual(rules.apply(s, dict(ev, kind='paper'), 2)['level'], 3)
        s3 = dict(s, level=3)
        self.assertEqual(rules.apply(s3, dict(ev, kind='screen'))['level'], 3)
        self.assertEqual(rules.apply(s3, dict(ev, kind='mini'))['level'], 4)
        self.assertEqual(rules.apply(s3, dict(ev, kind='school', result='wrong', lost=3))['level'], 0)
        self.assertEqual(rules.apply(dict(s, ok_day='2027-01-05'), dict(ev, kind='screen'))['level'], 2)

    def test_type_goes_up_next_day(self):
        """当天先屏幕后纸笔，连续两天都做对，应用题要能升到“隔天会”。"""
        s, got = dict(rules.START, level=0, lost=5.0), []
        for d in (1, 2):
            for kind in ('screen', 'paper'):
                s = rules.apply(s, dict(kind=kind, result='ok', day=f'2027-01-0{d}'), 2)
            got.append(s['level'])
        self.assertEqual(got, [2, 3])

    def test_exam_once_is_not_mastery(self):
        """考卷上只对一次，不算完全会；选择判断可能是猜的，再低一级，而且第二天就复习。"""
        ok, luck = (rules.apply(dict(rules.START), dict(kind='school', result=r, lost=0, day='2027-01-01')) for r in ('ok', 'maybe'))
        self.assertEqual((ok['level'], luck['level'], luck['due']), (3, 2, '2027-01-02'))


class FlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = TestClient(app)
        cls.c = cls.ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def lib(self):
        return {x['code']: x for x in self.ok(self.c.get('/api/parent'))['items']}

    def inner(self, qid, i):
        with db.tx() as c:
            return service.load_quiz(c, qid)['items'][i]

    def run_six(self, qid, i, wrong_step=None):
        it = self.inner(qid, i)
        plan = [it['st']['step']] if it['st'].get('step') else it['st']['plan']
        pos, out = it['st'].get('pos') or [plan[0], 0], {}
        while not out.get('finished'):
            m = it['q']['steps'][pos[0] - 1]['micros'][pos[1]]
            url = f'/api/quiz/{qid}/{i}/step'
            if pos[0] == wrong_step and pos[1] == 0:
                r = self.ok(self.c.post(url, json=dict(step=pos[0], micro=pos[1], val='乱写')))
                self.assertFalse(r['ok'])
                out = self.ok(self.c.post(url, json=dict(step=pos[0], micro=pos[1], val='乱写')))
                self.assertTrue(out['solution'] and out['small'])
            else:
                out = self.ok(self.c.post(url, json=dict(step=pos[0], micro=pos[1], val=six.solution(m), secs=3)))
                self.assertTrue(out['ok'])
            pos = out['pos'] if not out.get('finished') else pos
        return out

    def daily(self, **stages):
        """指定每种应用题的段，再开一份新的每日练习。"""
        with db.tx() as c:
            c.execute("UPDATE quizzes SET kind='old' WHERE done=0")
            db.put_setting(c, 'stages', json.dumps({k: dict(s=v, bad=0) for k, v in stages.items()}))
        return self.ok(self.c.post('/api/quiz', json={'kind': 'daily'}))

    def test_00_flow(self):
        if not seed:
            self.skipTest('仓库里没有考卷数据')
        c = self.c
        self.assertEqual(c.get('/api/parent').status_code, 401)
        self.assertEqual(c.get('/health').status_code, 200)
        self.assertFalse(self.ok(c.get('/api/auth'))['ok'])
        self.ok(c.post('/api/auth', json={'pin': '2468'}))
        self.assertEqual(self.ok(c.get('/api/auth')), {'set': True, 'ok': True})
        self.assertEqual(c.post('/api/auth', json={'pin': '1111'}).status_code, 403)
        self.ok(c.delete('/api/auth'))
        self.assertEqual(c.get('/api/parent').status_code, 401)
        self.ok(c.post('/api/auth', json={'pin': '2468'}))

        # 录入的考卷：满分 100，估得 26，丢分合计 74；选择判断题做对的，不当作已经会了
        p = self.ok(c.get('/api/parent'))['school'][0]
        self.assertEqual((p['full'], p['got'], p['n']), (100, 26, 43))
        lib = self.lib()
        self.assertEqual(sum(x['lost'] for x in lib.values()), 74)
        self.assertEqual([lib[k]['priority'] for k in ('T1', 'T3', 'P09', 'P31', 'H2')], [5, 3, 3, .6, 5])
        self.assertEqual([lib[k]['level'] for k in ('P26', 'P25', 'P07')], [2, 2, 3])

        # 第一天：热身题是基础的、会做的；新考点和应用题都先看例题；没有纸笔题
        q = self.daily()
        qid, items = q['id'], q['items']
        self.assertNotIn('"goal"', c.get(f'/api/quiz/{qid}').text)
        self.assertEqual([x['kind'] for x in items], ['short'] * 5 + ['six'])
        self.assertIn(items[0]['item'], ('P02', 'P05', 'P07', 'P16'))
        self.assertTrue(all(x['learn'] for x in items[1:5]) and not items[0]['learn'])
        self.assertEqual(len(items[5]['example']['steps']), 6)
        self.assertEqual(self.ok(c.post('/api/quiz', json={'kind': 'daily'}))['id'], qid)

        # 答错：先讲，刷新后仍要讲和重做，重做完才到下一题
        it = self.inner(qid, 1)
        code, right = it['q']['item'], it['q']['ans']
        before = self.lib()[code]
        bad = '99999' if not it['q']['opts'] else next(o for o in it['q']['opts'] if o != right)
        r = self.ok(c.post(f'/api/quiz/{qid}/1/answer', json={'val': bad}))
        self.assertTrue(not r['ok'] and len(r['explain']) == 3 and r['added'] and 'ans' not in r)
        again = self.ok(c.get(f'/api/quiz/{qid}'))['items'][1]
        self.assertEqual((again['result'], again['teach']), (None, r['explain']))
        self.assertEqual(self.lib()[code]['wrongs'], before['wrongs'] + 1)
        self.assertTrue(self.ok(c.post(f'/api/quiz/{qid}/1/answer', json={'val': right}))['ok'])
        self.assertEqual(c.post(f'/api/quiz/{qid}/1/answer', json={'val': '1'}).status_code, 409)
        q = self.ok(c.get(f'/api/quiz/{qid}'))
        self.assertEqual((q['items'][1]['result'], q['items'][5]['item']), ('wrong', code))
        for x in q['items']:
            if x['kind'] == 'short' and not x['result']:
                self.ok(c.post(f'/api/quiz/{qid}/{x["i"]}/answer', json={'val': self.inner(qid, x['i'])['q']['ans']}))
        self.assertEqual(self.ok(c.get(f'/api/quiz/{qid}'))['items'][2]['result'], 'hint')      # 看着例题做对，只算“有提示会”
        out = self.run_six(qid, 6, wrong_step=4)
        self.assertEqual((out['result'], out['stuck']), ('wrong', 4))
        self.assertTrue(self.ok(c.get(f'/api/quiz/{qid}'))['done'])
        self.assertEqual(self.ok(c.get('/api/parent'))['week'][0]['n'], 7)

        # 小卷改变优先分，撤销后恢复原样；重新批改不会重复计分
        lib0 = self.lib()
        mid = self.ok(c.post('/api/parent/mini'))['id']
        m = self.ok(c.get(f'/api/parent/mini/{mid}'))
        self.assertEqual(len(m['questions']), 10)
        self.assertEqual(c.post(f'/api/parent/mini/{mid}', json={'marks': []}).status_code, 400)
        marks = [{'result': r} for r in ['ok', 'wrong', 'blank', 'copy', 'unfinished', 'notime', 'ok', 'ok', 'wrong', 'ok']]
        self.ok(c.post(f'/api/parent/mini/{mid}', json={'marks': marks}))
        lib1 = self.lib()
        self.assertNotEqual(lib1, lib0)
        self.ok(c.post(f'/api/parent/mini/{mid}', json={'marks': marks}))
        self.assertEqual(self.lib(), lib1)
        logs = [e for e in self.ok(c.get('/api/parent/log')) if e['kind'] == '小卷']
        self.assertEqual((len(logs), sum(e['undone'] == 2 for e in logs)), (22, 11))
        self.assertEqual(c.post(f'/api/parent/log/{next(e["id"] for e in logs if e["undone"] == 2)}').status_code, 409)
        for e in logs:
            if not e['undone']:
                self.ok(c.post(f'/api/parent/log/{e["id"]}'))
        self.assertEqual(self.lib(), lib0)

        # 整卷：22 题，满分 100，记下用时和空了几题
        fid = self.ok(c.post('/api/parent/mini', json={'full': True, 'mins': 60}))['id']
        f = self.ok(c.get(f'/api/parent/mini/{fid}'))
        self.assertEqual((len(f['questions']), sum(x['full'] for x in f['questions']), f['mins']), (22, 100, 60))
        self.ok(c.post(f'/api/parent/mini/{fid}', json={'marks': [{'result': 'ok'}] * 16 + [{'result': 'notime'}] * 6, 'used': 55}))
        s = next(x for x in self.ok(c.get('/api/parent'))['mini'] if x['id'] == fid)
        self.assertEqual((s['score'], s['blank'], s['used']), (64, 6, 55))
        self.ok(c.delete(f'/api/parent/paper/{fid}'))
        self.assertEqual(self.lib(), lib0)

    def test_scaffold(self):
        """提示逐段撤掉：带着做 → 自己写算式 → 屏幕上只写等式和倒推，其他在纸上做。"""
        c = self.c
        self.ok(c.post('/api/auth', json={'pin': '2468'}))
        all_ = {f'T{i}': 1 for i in range(1, 8)}
        q = self.daily(**all_)
        kinds = [x['kind'] for x in q['items']]
        self.assertTrue('drill' in kinds and 'paper' not in kinds)
        s = q['items'][-1]
        self.assertFalse(s['example'] or any(m['k'] == 'expr' for m in s['steps'][4]['micros']))
        self.assertEqual(self.run_six(q['id'], s['i'])['result'], 'ok')
        with db.tx() as x:
            self.assertEqual(service.stage(x, s['item']), 2)

        q = self.daily(**{k: 2 for k in all_})
        self.assertEqual([x['kind'] for x in q['items']][-2:], ['six', 'paper'])
        s = q['items'][-2]
        self.assertTrue(all(m['k'] == 'expr' or m.get('after') for m in s['steps'][4]['micros']))
        self.assertEqual(self.run_six(q['id'], s['i'])['result'], 'ok')

        q = self.daily(**{k: 3 for k in all_})
        s, w = q['items'][-2:]
        self.assertEqual(([x['step'] for x in s['steps']], w['kind']), ([4, 5, 6], 'paper'))
        self.assertNotEqual(s['item'], w['item'])
        self.assertEqual(self.run_six(q['id'], s['i'], wrong_step=5)['result'], 'wrong')
        with db.tx() as x:
            self.assertEqual(service.stage(x, s['item']), 2)

        # 纸笔题：DeepSeek 不可用时也能由家长批改；识读中断后可以重试；晚一天批改，按交上来那天算
        i, qid = w['i'], q['id']
        with mock.patch.object(ai, '_request', side_effect=ai.AIError('DeepSeek 余额不足，请先充值。')):
            self.ok(c.post(f'/api/quiz/{qid}/{i}/photo', content=jpg(), headers={'Content-Type': 'image/jpeg'}))
        one = next(x for x in self.ok(c.get('/api/parent/work')) if x['quiz'] == qid)
        self.assertIn('余额不足', one['ai_error'])
        self.assertEqual(c.get('/api/photos/' + one['photo']).status_code, 200)
        with db.tx() as x:
            d = service.load_quiz(x, qid)
            d['items'][i]['st'].update(ai=None, ai_error='')
            service.save_quiz(x, qid, d)
            service.recover(x)
        self.assertIn('中断', next(x for x in self.ok(c.get('/api/parent/work')) if x['quiz'] == qid)['ai_error'])
        with mock.patch.object(ai, 'grade_one', return_value=dict(drawn=True, work='', final=self.inner(qid, i)['q']['ans'], unit='', step=0, note='', unsure=[])):
            self.ok(c.post(f'/api/parent/work/{qid}/{i}/read'))
        self.assertTrue(next(x for x in self.ok(c.get('/api/parent/work')) if x['quiz'] == qid)['ai']['ok'])
        self.ok(c.post(f'/api/parent/work/{qid}/{i}', json={'result': 'ok', 'step': 0}))
        self.assertEqual(c.post(f'/api/quiz/{qid}/{i}/photo', content=b'not a photo').status_code, 400)

    def test_flag(self):
        """答错后点“题有问题”，不能把错题抹掉；家长判断后才作废。"""
        c = self.c
        self.ok(c.post('/api/auth', json={'pin': '2468'}))
        d, lib0 = self.daily(), self.lib()
        q = self.inner(d['id'], 1)['q']
        bad = '99999' if not q['opts'] else next(o for o in q['opts'] if o != q['ans'])
        url = f'/api/quiz/{d["id"]}/1'
        self.ok(c.post(url + '/answer', json={'val': bad}))
        lib1 = self.lib()
        self.ok(c.post(url + '/flag'))
        self.assertEqual(self.lib(), lib1)
        self.assertTrue(any(x.get('flagged') for x in self.ok(c.get('/api/parent'))['todo']))
        self.ok(c.post(f'/api/parent/flag/{d["id"]}/1', json={'bad': True}))
        self.assertEqual(self.lib(), lib0)
        self.assertFalse(any(x.get('flagged') for x in self.ok(c.get('/api/parent'))['todo']))

    def test_rebook_keeps_progress(self):
        """练了几天后再改考卷重新入库，练出来的级别不能清掉。"""
        c = self.c
        self.ok(c.post('/api/auth', json={'pin': '2468'}))
        mid = self.ok(c.post('/api/parent/school', json={'images': [self.ok(c.post('/api/parent/photo', content=jpg()))['name']]}))['id']
        with db.tx() as x:
            from app import service as s
            qs = [s.clean_question(dict(no='1', text='1.8×0.3', full=2, got=1, item='P13', cause='method'))]
            p = s.get_paper(x, mid, 'school')
            p['data']['questions'] = qs
            s.save_paper_questions(x, mid, p['data'])
            x.execute("UPDATE papers SET status='draft' WHERE id=?", (mid,))      # 相当于识读完了、家长还没确认
        body = dict(title='练习卷', actual=1.5, questions=qs, confirm=True)
        self.ok(c.put(f'/api/parent/school/{mid}', json=body))                     # 先把卷子入库，再开始练
        with db.tx() as x:
            for d in ('2099-01-01', '2099-01-02', '2099-01-03'):
                service.add_event(x, 'P13', 'screen', 'ok', '测试', 'tmp', day=d)
        lib0 = self.lib()
        self.assertEqual(lib0['P13']['level'], 3)
        self.ok(c.put(f'/api/parent/school/{mid}', json=body))                     # 内容没改，只重新确认一次
        self.assertEqual(self.lib(), lib0)
        self.ok(c.delete(f'/api/parent/paper/{mid}'))
        with db.tx() as x:
            service.void(x, 'tmp')

    def test_school_import(self):
        if not seed:
            self.skipTest('仓库里没有考卷数据')
        c = self.c
        self.ok(c.post('/api/auth', json={'pin': '2468'}))
        lib0 = self.lib()
        name = self.ok(c.post('/api/parent/photo', content=jpg()))['name']
        page = dict(title='单元卷', questions=[
            dict(no='1', text='3.6÷0.09', full=2, student='0.4', fix='', pen='cross', unsure=[]),
            dict(no='2', text='鸟巢…', full=5, student='', fix='8', pen='cross', unsure=[]),
            dict(no='3', text='1.8×0.3', full=2, student='0.54', fix='', pen='tick', unsure=[])])
        info = {0: dict(answer='40', item='P06', cause='method', step=0, note='没估'), 1: dict(answer='8', item='T2', cause='method', step=4), 2: dict(answer='0.54', item='P07', cause='method')}
        with mock.patch.object(ai, 'read_page', return_value=page), mock.patch.object(ai, 'analyse', return_value=info):
            pid = self.ok(c.post('/api/parent/school', json={'images': [name]}))['id']
        p = self.ok(c.get(f'/api/parent/school/{pid}'))
        self.assertEqual((p['status'], [q['got'] for q in p['data']['questions']], [q['cause'] for q in p['data']['questions']]), ('draft', [0, 0, 2], ['method', 'pending', 'none']))
        self.assertEqual(self.lib(), lib0)                                  # 家长核对前不入库
        body = dict(title='单元卷', questions=p['data']['questions'], actual=2, confirm=True)
        for _ in range(2):                                                  # 重复入库只算一次
            self.ok(c.put(f'/api/parent/school/{pid}', json=body))
        lib = self.lib()
        self.assertEqual((lib['P06']['lost'], lib['T2']['level'], lib['T2']['lost']), (2.5, 0, 5))   # 2 ＋ 旧丢分 1 的一半
        extra = dict(body, questions=body['questions'] + [dict(no='4', text='行程问题', full=5, got=0, item='', cause='method')])
        self.ok(c.put(f'/api/parent/school/{pid}', json=extra))              # 不属于现有考点的题，不挡住整张卷
        self.assertEqual(self.lib()['Z0']['lost'], 5)
        self.ok(c.delete(f'/api/parent/paper/{pid}'))
        self.assertEqual(self.lib(), lib0)

        with mock.patch.object(ai, 'read_page', side_effect=ai.AIError('没有认出题目')):
            pid = self.ok(c.post('/api/parent/school', json={'images': [name]}))['id']
        p = self.ok(c.get(f'/api/parent/school/{pid}'))
        self.assertEqual(p['status'], 'error')
        self.ok(c.delete(f'/api/parent/paper/{pid}'))

    def test_parallel(self):
        """几台设备同时用，不卡住、不丢记录。"""
        from concurrent.futures import ThreadPoolExecutor
        c = self.c
        self.ok(c.post('/api/auth', json={'pin': '2468'}))

        def n():
            with db.tx() as x:
                return x.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
        a = n()
        with ThreadPoolExecutor(50) as ex:
            rs = list(ex.map(lambda k: (c.post('/api/cards', json=dict(item='P01', ok=1, secs=1)) if k % 2 else c.get('/api/parent')).status_code, range(200)))
        self.assertEqual(set(rs), {200})
        self.assertEqual(n(), a + 100)

    def test_explain_app_question(self):
        """应用题也能换个说法讲，讲的是卡住的那一步。"""
        q = self.daily(T1=1)
        i = q['items'][-1]['i']
        url = f'/api/quiz/{q["id"]}/{i}'
        self.assertEqual(self.c.post(url + '/explain').status_code, 400)
        self.ok(self.c.post(url + '/step', json=dict(step=1, micro=0, val='乱写')))
        with mock.patch.object(ai, 'explain', return_value=['a', 'b', 'c']) as e:
            self.ok(self.c.post(url + '/explain'))
        self.assertIn('圈问题', e.call_args[0][0]['sol'][0])

    def test_upgrade_old_db(self):
        """旧版数据库能平滑升级：先备份，练习记录都保留。"""
        import pathlib
        from app import config
        keep, config.DATA = config.DATA, pathlib.Path(tempfile.mkdtemp())
        try:
            x = sqlite3.connect(config.DATA / 'trainer.db')
            x.executescript(db.MIGRATIONS[0] + 'PRAGMA user_version=1;')
            x.execute("INSERT INTO events(day,at,item,kind,result,reason,ref) VALUES('2026-12-31','','P26','screen','wrong','旧记录','q1.0')")
            x.execute("INSERT INTO quizzes(day,kind,data) VALUES('2026-12-31','daily','{\"items\": []}')")
            x.commit(), x.close()
            db.init()
            with db.tx() as c:
                service.upgrade(c)
                if seed:
                    seed.load(c)
                service.recover(c)
                self.assertEqual(service.fold(c)['P26']['wrongs'], 1)
                self.assertEqual(c.execute('SELECT kind FROM quizzes').fetchone()[0], 'old')
            self.assertTrue((config.DATA / 'backup' / 'before-v2.db').exists())
            db.backup('2027-01-01')
            self.assertTrue((config.DATA / 'backup' / '2027-01-01.db').exists())
        finally:
            config.DATA = keep

    def test_access_code(self):
        """设了访问码以后，没输过的设备什么都看不到，也改不了。"""
        from app import config
        with mock.patch.object(config, 'ACCESS_CODE', 'abc-测试-789'):
            x = TestClient(app)
            for path in ('/', '/main.js', '/api/home', '/api/auth', '/api/parent'):
                self.assertEqual(x.get(path).status_code, 401, path)
            self.assertEqual(x.post('/api/auth', json={'pin': '2468'}).status_code, 401)
            self.assertEqual(x.post('/api/quiz', json={'kind': 'daily'}).status_code, 401)
            self.assertEqual(x.get('/health').status_code, 200)
            self.assertEqual(x.get('/', headers={'Cookie': 'ac=bad'}).status_code, 401)
            self.assertEqual(x.post('/enter', data={'code': 'wrong'}).status_code, 403)
            self.assertEqual(x.post('/enter', content=b'code=' + b'a' * 5000).status_code, 413)
            self.assertEqual(x.post('/enter', data={'code': 'abc-测试-789'}).status_code, 200)
            self.assertEqual(x.get('/api/home').status_code, 200)
            self.assertEqual(x.get('/api/parent').status_code, 401)          # 家长页仍要家长密码

    def test_textbook_words(self):
        """讲解只按沪教版五上的说法；超纲词被拦，正常的“第三题”“甲数”不误伤。"""
        from app import settings
        self.assertTrue(all(settings.scope(k) for k in ('P06', 'P23', 'T1', 'H2')))
        for bad in ('用方程来想', '把质数找出来', '等式两边同时乘 2', 'x ＝ 5'):
            self.assertTrue(settings.banned(bad), bad)
        for good in ('这是第三题，甲数是 5', '看最大的数', '用 3 乘 5 得 15'):
            self.assertFalse(settings.banned(good), good)
        import pathlib
        six_py = (pathlib.Path(__file__).parents[1] / 'app' / 'six.py').read_text('utf-8').replace('两边都是先乘', '')
        self.assertNotIn('两边都', six_py)

    def test_check_steps(self):
        from app.short import check_steps
        self.assertEqual(check_steps(['□×3＋1＝10，先拿掉 1', '4 × 3 ＝ 12']), [])
        self.assertEqual(len(check_steps(['4 × 3 ＝ 13'])), 1)

    def test_explain_guard(self):
        """讲解里泄露答案、算错或超纲时不能给孩子看。"""
        q = dict(q='3.6 ÷ 0.09 ＝ ？', ans='40', sol=['x'], rule='r')
        good = ['你算的是 0.4，比 3.6 小，可能吗？', '看小的：0.6 ÷ 0.02 ＝ 30，商变大了。', '0.09 有两位小数，两个数先乘几？']
        for bad in (['答案是 40。', '看小的例子。', '再试试看？'], ['看一看。对吗？', '0.6 ÷ 0.02 ＝ 3，对吧。', '先乘几呢？'], ['用方程来想。', '看小的例子。', '先乘几呢？']):
            with mock.patch.object(ai, 'chat', return_value={'screens': bad}), self.assertRaises(ai.AIError):
                ai.explain(q, '0.4')
        with mock.patch.object(ai, 'chat', side_effect=[{'screens': good}, {'ok': True}]):
            self.assertEqual(ai.explain(q, '0.4'), good)
        with mock.patch.object(ai, 'chat', side_effect=[{'screens': good}, {'ok': False}] * 2), self.assertRaises(ai.AIError):
            ai.explain(q, '0.4')


if __name__ == '__main__':
    unittest.main()
