"""本地门户同源健康代理：仅探测固定端口，不受浏览器CORS误报影响。"""
import errno
import json
import secrets
import time
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

# 平台端口约定（Stage 0）：01=8000 02=8002 03=8003 共享=8004 07网关=8007；08 无运行服务。
PROJECTS = [(1, 8000, '/health'), (2, 8002, '/health'), (3, 8003, '/api/health'),
            (4, 8004, '/health'), (5, 8004, '/health'), (6, 8004, '/health'),
            (7, 8007, '/api/health'), (8, None, None)]
SSO_CODES = {}
# 01 正式客服 Web UI 与后端同源（8000 根路径返回 index.html），不再单独探测 3001 RTC。
FRONTEND_PORTS = {1: 8000}

# C8（Stage 10B）只读预算汇聚：仅读取 01 既有文件台账与各项目机制事实。
# 不虚构费用/Token 数字，不读取任何密钥，不修改各项目内部守卫与台账文件。
PLATFORM_ROOT = Path(__file__).resolve().parents[1]
BUDGET_COUNTER_FIELDS = ('max_requests', 'max_estimated_tokens', 'requests',
                         'reserved_tokens', 'actual_tokens')


def collect_02_usage(root=PLATFORM_ROOT):
    """只读汇聚 02 的 LLM 用量台账（Stage 11 落盘的 JSON Lines）。

    按 mode 如实分组统计 requests 与 total_tokens；offline 记录 Token 恒为 0，
    不虚构费用。文件不存在时返回 None，表示尚无调用记录。
    """
    path = root / '.runtime' / 'llm-usage-02.jsonl'
    if not path.is_file():
        return None
    totals = {}
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except OSError:
        return {'error': '台账文件不可读'}
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        mode = entry.get('mode')
        if mode not in ('real', 'offline'):
            continue
        bucket = totals.setdefault(mode, {'requests': 0, 'actual_tokens': 0})
        bucket['requests'] += 1
        tokens = entry.get('total_tokens')
        if isinstance(tokens, (int, float)):
            bucket['actual_tokens'] += int(tokens)
    return {'runtime_dir': '.runtime', 'by_mode': totals, 'entries': sum(
        bucket['requests'] for bucket in totals.values())}


def _budget_02_entry(root=PLATFORM_ROOT):
    """02 预算条目：有台账展示真实分组数字，无台账如实标注（Stage 11）。"""
    ledger = collect_02_usage(root)
    if ledger is None:
        return {'id': '02', 'kind': 'no-ledger', 'mode': 'not-yet-recorded', 'ledgers': [],
                'note': 'Stage 11 起 LLM 调用写入 .runtime/llm-usage-02.jsonl；当前尚无调用记录。'
                        '显式 CONTENT_AGENT_PROVIDER=offline 时产出合成内容，Token 记 0，不虚构。'}
    modes = sorted(ledger.get('by_mode', {}))
    return {'id': '02', 'kind': 'file-ledger', 'mode': '+'.join(modes) or 'empty',
            'ledgers': [ledger],
            'note': 'llm-usage-02.jsonl 为 02 逐次调用台账（只读展示）：offline 为显式离线替身调用，'
                    'Token 恒 0；real 为真实 Provider 历史累计。图片调用未纳入本台账。'}


def collect_budget(root=PLATFORM_ROOT):
    """汇聚各项目调用/Token 记录现状（只读）。

    数据来源：01 冻结版 external_budget.py 落盘的 .runtime*/external_budget.json
    （Round6 真实验收累计，白名单字段复制展示）；其余项目按实际代码如实标注
    机制与台账缺失，不代为查询需要项目密钥的接口，不编造数字。
    """
    ledgers = []
    live = root / '.runtime' / 'local-real-01' / 'external_budget.json'
    historical = sorted(root.glob('01-ai-customer-service/customer-service/.runtime*/external_budget.json'))
    for path in historical + ([live] if live.is_file() else []):
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            ledgers.append({'runtime_dir': path.parent.name, 'error': '台账文件不可读'})
            continue
        counters = {key: raw[key] for key in BUDGET_COUNTER_FIELDS
                    if isinstance(raw.get(key), (int, float))}
        ledgers.append({'runtime_dir': path.parent.name, **counters})
    projects = [
        {'id': '01', 'kind': 'file-ledger', 'mode': 'real' if live.is_file() else 'real-historical', 'ledgers': ledgers,
         'note': 'local-real-01 为本地真实启动器累计台账，其他目录为历史验收。数字按文件分别展示。'},
        _budget_02_entry(root),
        {'id': '03', 'kind': 'no-ledger', 'mode': 'depends-profile', 'ledgers': [],
         'note': 'ASR 和分析模式由 03 启动配置决定。浏览器 FFmpeg.wasm 导出为本地计算；无持久 Token 台账。'},
        {'id': '04', 'kind': 'no-ledger', 'mode': 'depends-profile', 'ledgers': [],
         'note': '知识发布可使用本地或远程 Embedding；业务操作审计需登录后在 04 查看。'},
        {'id': '05', 'kind': 'no-ledger', 'mode': 'no-model-calls', 'ledgers': [],
         'note': '素材接收/治理不调用模型；操作留痕见共享后端审计日志，需登录后查看。'},
        {'id': '06', 'kind': 'no-ledger', 'mode': 'depends-profile', 'ledgers': [],
         'note': '出题方式由启动配置决定，试卷保留生成方式；人工复核独立于模型出题，无持久 Token 台账。'},
        {'id': '07', 'kind': 'in-memory-quota', 'mode': 'not-aggregated', 'ledgers': [],
         'note': 'QuotaTracker 为内存级按项目×日计量，无持久台账；/api/quota/usage 需项目 X-API-Key，门户不持密钥、不代查。'},
        {'id': '08', 'kind': 'no-ledger', 'mode': 'no-runtime', 'ledgers': [],
         'note': '模型训练与微调项目，无运行服务与调用台账。'},
    ]
    return {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'projects': projects,
            'note': '只读汇聚：有台账展示真实数字，无台账如实标注；不虚构费用与 Token，不读取密钥。'}


def json_response(handler, payload, status=200):
    body = json.dumps(payload, ensure_ascii=False).encode()
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('Access-Control-Allow-Origin', '*')
    handler.send_header('Access-Control-Allow-Headers', 'Content-Type')
    handler.end_headers()
    handler.wfile.write(body)


def readiness_summary(root=PLATFORM_ROOT):
    """发布启动器的业务检查摘要。现场 HTTP 状态仍由 /api/status 即时探测。"""
    path = root / '.runtime' / 'platform-readiness.json'
    try:
        with path.open(encoding='utf-8') as handle:
            payload = json.loads(handle.read(65536))
        timestamp = payload['generated_at']
        checks = payload['checks']
        if not isinstance(timestamp, str) or not isinstance(checks, list):
            raise ValueError()
        fields = ('project', 'name', 'state', 'detail')
        return {'generated_at': timestamp, 'checks': [
            {key: row[key] for key in fields} for row in checks if isinstance(row, dict)
            and all(isinstance(row.get(key), str) for key in fields)
        ]}
    except (OSError, ValueError, KeyError, TypeError):
        return {'generated_at': None, 'checks': []}


def probe(url, expect_json=False):
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=2) as response:
            body = response.read(65536)
            if expect_json:
                data = json.loads(body)
                if data.get('configured') is False:
                    return 'unconfigured'
                if data.get('status') not in ('ok', 'healthy'):
                    return 'error'
            return 'available'
    except HTTPError:
        return 'error'
    except URLError as exc:
        return 'stopped' if getattr(exc.reason, 'errno', None) == errno.ECONNREFUSED else 'error'
    except (TimeoutError, OSError, ValueError):
        return 'error'


def check(project):
    number, port, path = project
    frontend = probe(f'http://127.0.0.1:{FRONTEND_PORTS.get(number, 3000 + number)}/')
    backend = probe(f'http://127.0.0.1:{port}{path}', True) if port else 'unconfigured'
    status = 'available' if frontend == backend == 'available' else (
        'error' if 'error' in (frontend, backend) else
        'stopped' if 'stopped' in (frontend, backend) else 'unconfigured')
    return {'id': f'{number:02}', 'status': status, 'frontend': frontend, 'backend': backend,
            'scope': 'HTTP存活检查；不代表模型和业务验收'}


class Handler(SimpleHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()

    def do_POST(self):
        if self.path != '/api/sso/login':
            self.send_error(404); return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            payload = json.loads(self.rfile.read(length) or b'{}')
            request = Request('http://127.0.0.1:8004/api/auth/login',
                               data=json.dumps(payload).encode(),
                               headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(request, timeout=8) as response:
                login = json.loads(response.read())
            code = secrets.token_urlsafe(24)
            SSO_CODES[code] = (time.time() + 60, login['access_token'])
            json_response(self, {'code': code, 'user': login.get('user')})
        except Exception:
            json_response(self, {'detail': '登录失败'}, 401)

    def do_GET(self):
        if self.path == '/api/readiness':
            json_response(self, readiness_summary()); return
        if self.path == '/api/budget':
            json_response(self, collect_budget()); return
        if self.path.startswith('/api/sso/consume'):
            from urllib.parse import parse_qs, urlparse
            code = parse_qs(urlparse(self.path).query).get('code', [''])[0]
            entry = SSO_CODES.pop(code, None)
            if not entry or entry[0] < time.time():
                json_response(self, {'detail': 'SSO code无效或已过期'}, 401); return
            json_response(self, {'access_token': entry[1]}); return
        if self.path != '/api/status':
            return super().do_GET()
        with ThreadPoolExecutor(max_workers=4) as pool:
            body = json.dumps(list(pool.map(check, PROJECTS)), ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    handler = partial(Handler, directory=str(Path(__file__).resolve().parent))
    ThreadingHTTPServer(('127.0.0.1', 3000), handler).serve_forever()
