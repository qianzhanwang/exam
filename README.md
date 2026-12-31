# 数学训练本

家庭用的小学数学训练系统（按沪教版五四制五年级上册）：录考卷、记错题、每日练习、应用题六步、讲题、出小卷。
技术：FastAPI、SQLite、DeepSeek（`deepseek-flash`）、一个 Docker 容器。网页不需要编译。

## 启动

1. 把 `.env.example` 复制成 `.env`，在项目文件夹或它的上一层写好 `DEEPSEEK_API_KEY=你的Key`。
2. 双击 `start.bat`。装了 Docker 就用 Docker，没装就直接用 Python 运行。
3. 电脑打开 http://localhost:8000 ，手机或平板连同一个 Wi-Fi，打开窗口里显示的地址。
   第一次运行时，Windows 防火墙会问是否允许访问，选“专用网络”并允许。

也可以手动运行：`docker compose up -d --build`；停止：`docker compose down`。
下载 `python:3.13-slim` 失败时，请在 Docker Desktop 里设置可用的镜像加速地址。

## 数据

全部在 `data/` 里：`trainer.db` 是错题库，`photos/` 是照片。先停止系统，再复制这个文件夹，就是备份。
系统每天自动把错题库备份到 `data/backup/`，留最近 7 份；从旧版升级前也会先备份一份 `before-v2.db`。
`data/` 已写进 `.gitignore`，不会提交到代码仓库：里面有考卷、孩子的作答和照片。
照片和题目会发给 DeepSeek 识读，其他数据不离开这台电脑。放到公网时必须设置 `ACCESS_CODE`（访问码），每台设备输一次；家里局域网可以不设。

忘记家长密码：停止系统后，在本文件夹运行
`.venv\Scripts\python -c "import sqlite3;c=sqlite3.connect('data/trainer.db');c.execute('delete from settings where k=\'pin\'');c.commit()"`，再打开家长页重新设置。

## 云服务器

放在服务器上时，用这台电脑上副本的 `math-trainer` 文件夹。目录里的 `.env` 要有 `DEEPSEEK_API_KEY`、`ACCESS_CODE`、`PORT`。设了 `ACCESS_CODE` 就必须先输访问码，放到公网前一定要设。

- 启动或改过 `.env` 后生效：`docker compose up -d --build`
- 看日志：`docker compose logs --tail 100`
- 下载整份数据到电脑（先停再复制）：在服务器运行 `docker compose stop`，在电脑运行 `scp -r 用户名@服务器地址:目录/data ./math-backup`，再在服务器运行 `docker compose start`
- 用 http 访问时内容不加密，长期使用应配域名和 HTTPS。

## 每天练什么

- 5 道短题：1 道会做的热身，2 个主攻考点，1 道到期复习，1 道很久没练的。没学过的先看例题。
- 应用题每次主攻 1 种，提示分四段撤掉：看例题 → 带着做六步 → 倒推自己写算式，另加纸笔题 → 屏幕上只写等式和倒推，其他在纸上做。
- 每个主攻点最多连练 4 天就换下一个，歇 10 天再回来。
- 小卷（10 题）主要考练过的；整卷（22 题、100 分）限时做，看总分和空着几题。

## 教材

按沪教版（五四制）五年级上册（2024 新教材）的单元整理。练习题的生成器在 `app/short.py`、`app/six.py`，讲解时把考点的教材位置交给模型，并拦下“方程”“质数”等超纲说法。目前只对照了网上的新教材目录，没有逐课核对课本原页。

## 隐私

服务只给自己家里用。放公网前必须设 `ACCESS_CODE`，最好启用 HTTPS；不要用真题照片以外的孩子信息。

## 许可

MIT，见 `LICENSE`。

## 代码

| 文件 | 内容 |
|---|---|
| `app/catalog.py` | 31 个考点、7 种应用题、2 个做题习惯 |
| `app/settings.py` | 每个考点在教材里的位置和说法，讲解时用来限制超纲 |
| `app/seed.py` | 第一次启动时放入的考卷数据，属于家庭隐私，没有提交；有它时程序会自动导入 |
| `app/rules.py` | 级别、优先分、复习日期、六步过关标准 |
| `app/short.py`、`app/six.py` | 出题和验算 |
| `app/ai.py` | DeepSeek 的提示词和调用 |
| `app/service.py`、`app/main.py` | 业务流程、接口 |
| `web/` | 页面 |

`tests/test_sim.py` 模拟四种水平的孩子各练 28 天，检查练习每天打得开、丢分的考点都轮得到。

测试：`pip install httpx` 后运行 `python -m unittest discover -s tests -t .`
