"""所有配置集中在这里。Key 只在服务器端读取，不会发给网页。"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get('DATA_DIR', ROOT / 'data'))
MODEL = os.environ.get('DEEPSEEK_MODEL', 'deepseek-flash')
BASE_URL = os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com')
TZ_HOURS = 8
ACCESS_CODE = os.environ.get('ACCESS_CODE', '').strip()      # 放到公网时必须设置；家里局域网可以不设


def api_key():
    for k, v in os.environ.items():
        if k.lstrip('\ufeff') == 'DEEPSEEK_API_KEY' and v.strip():
            return v.strip().strip('"\'')
    for f in (ROOT / '.env', ROOT.parent / '.env'):      # 不用 Docker 时直接读文件
        if f.is_file():
            for line in f.read_text('utf-8-sig').splitlines():
                k, _, v = line.partition('=')
                if k.strip() == 'DEEPSEEK_API_KEY' and v.strip():
                    return v.strip().strip('"\'')
    return ''
