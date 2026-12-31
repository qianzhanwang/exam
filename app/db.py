"""SQLite。单进程、单文件，写操作用一把锁排队；挂载在 Windows 文件夹里也能稳定工作，所以不用 WAL。"""
import json
import shutil
import sqlite3
import threading
from contextlib import contextmanager

from . import config

LOCK = threading.RLock()
MIGRATIONS = ['''
CREATE TABLE settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE tokens(token TEXT PRIMARY KEY, expires REAL NOT NULL);
CREATE TABLE papers(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL,
  error TEXT NOT NULL DEFAULT '', day TEXT NOT NULL, actual REAL, data TEXT NOT NULL);
CREATE TABLE events(id INTEGER PRIMARY KEY, day TEXT NOT NULL, at TEXT NOT NULL, item TEXT NOT NULL, kind TEXT NOT NULL,
  result TEXT NOT NULL, lost REAL NOT NULL DEFAULT 0, reason TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', undone INTEGER NOT NULL DEFAULT 0);
CREATE INDEX events_ref ON events(ref);
CREATE TABLE quizzes(id INTEGER PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL);
CREATE INDEX quizzes_day ON quizzes(day, kind);
CREATE TABLE steps(id INTEGER PRIMARY KEY, day TEXT NOT NULL, step INTEGER NOT NULL, type TEXT NOT NULL, ok INTEGER NOT NULL, secs REAL NOT NULL, ref TEXT NOT NULL);
CREATE TABLE cards(id INTEGER PRIMARY KEY, day TEXT NOT NULL, item TEXT NOT NULL, ok INTEGER NOT NULL, secs REAL NOT NULL);
CREATE TABLE scenes(id INTEGER PRIMARY KEY, grp TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(grp, data));
''', '''
-- seq 是记录生效的先后。补批改、重新入库时沿用原来的位置，后面练出来的进度才不会被盖掉
ALTER TABLE events ADD COLUMN seq REAL;
UPDATE events SET seq=id;
''']


@contextmanager
def tx():
    with LOCK:
        c = sqlite3.connect(config.DATA / 'trainer.db', timeout=20)
        c.row_factory = sqlite3.Row
        try:
            c.execute('PRAGMA foreign_keys=ON')
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()


def init():
    (config.DATA / 'photos').mkdir(parents=True, exist_ok=True)
    (config.DATA / 'backup').mkdir(exist_ok=True)
    f = config.DATA / 'trainer.db'
    with tx() as c:
        v = c.execute('PRAGMA user_version').fetchone()[0]
        if 0 < v < len(MIGRATIONS):                     # 升级前先留一份
            shutil.copy(f, config.DATA / 'backup' / f'before-v{len(MIGRATIONS)}.db')
        for i, sql in enumerate(MIGRATIONS[v:], v + 1):
            c.executescript(sql)
            c.execute(f'PRAGMA user_version={i}')


def backup(day):
    """每天备份一次错题库，留最近 7 份。"""
    d = config.DATA / 'backup'
    to = d / f'{day}.db'
    with LOCK:
        if to.exists():
            return
        a, b = sqlite3.connect(config.DATA / 'trainer.db'), sqlite3.connect(to)
        try:
            a.backup(b)
        finally:
            a.close(), b.close()
        for old in sorted(d.glob('2*.db'))[:-7]:
            old.unlink()


def dump(x):
    return json.dumps(x, ensure_ascii=False)


def setting(c, k, default=''):
    r = c.execute('SELECT v FROM settings WHERE k=?', (k,)).fetchone()
    return r['v'] if r else default


def put_setting(c, k, v):
    c.execute('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, str(v)))
