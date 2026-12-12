# -*- coding: utf-8 -*-
"""Stage 10B 定向测试：门户 C8 只读预算汇聚（真实文件、不虚构、不泄密、零写入）。

在临时端口启动真实门户 Handler（stdlib ThreadingHTTPServer），以真实 HTTP 验证：
- /api/budget 覆盖 01–08；01 台账数字与磁盘 external_budget.json 逐字段一致；
- 无台账项目不出现任何虚构用量数字；响应不含 runtime.env 凭据；
- 读取前后台账文件字节与 mtime 不变（只读）；缺失目录优雅降级；
- /api/status 既有行为回归（8 项目实时探测，不要求服务在跑）。
"""
import importlib.util
import json
import threading
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('portal_server_stage10b', ROOT / 'portal/server.py')
portal_server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(portal_server)


@pytest.fixture(scope='module')
def portal_url():
    server = ThreadingHTTPServer(('127.0.0.1', 0),
                                 partial(portal_server.Handler, directory=str(ROOT / 'portal')))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_address[1]}'
    server.shutdown()
    server.server_close()


def get_response(url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url, timeout=15)


def get_json(url):
    with get_response(url) as response:
        assert response.status == 200
        return json.loads(response.read())


def test_budget_covers_all_eight_projects(portal_url):
    data = get_json(f'{portal_url}/api/budget')
    assert [item['id'] for item in data['projects']] == [f'{n:02}' for n in range(1, 9)]
    assert data['note'] and '不虚构' in data['note']


def test_01_ledger_matches_real_files(portal_url):
    data = get_json(f'{portal_url}/api/budget')
    entry = next(item for item in data['projects'] if item['id'] == '01')
    assert entry['kind'] == 'file-ledger' and entry['mode'] == 'real-historical'
    files = sorted((ROOT / '01-ai-customer-service/customer-service').glob('.runtime*/external_budget.json'))
    assert files, '01 历史台账文件应存在'
    assert len(entry['ledgers']) == len(files)
    for path, ledger in zip(files, entry['ledgers']):
        raw = json.loads(path.read_text())
        assert ledger['runtime_dir'] == path.parent.name
        for key in ('max_requests', 'max_estimated_tokens', 'requests', 'reserved_tokens', 'actual_tokens'):
            assert ledger[key] == raw[key], (path, key)
    real3 = next(l for l in entry['ledgers'] if l['runtime_dir'] == '.runtime-real3')
    assert real3['requests'] > 0 and real3['actual_tokens'] > 0  # Round6 真实历史累计


def test_no_ledger_projects_have_no_fabricated_numbers(portal_url):
    data = get_json(f'{portal_url}/api/budget')
    for item in data['projects']:
        if item['id'] == '01':
            continue
        assert item['ledgers'] == []
        assert item['kind'] in ('no-ledger', 'in-memory-quota')
        assert 'requests' not in item and 'actual_tokens' not in item
        assert item['note']


def test_budget_response_leaks_no_credentials(portal_url):
    runtime_env = ROOT / '.runtime/runtime.env'
    if not runtime_env.exists():
        pytest.skip('本机无 runtime.env')
    with get_response(f'{portal_url}/api/budget') as response:
        text = response.read().decode()
    for line in runtime_env.read_text().splitlines():
        if '=' not in line or line.strip().startswith('#'):
            continue
        value = line.split('=', 1)[1].strip()
        if len(value) >= 8:
            assert value not in text, '响应不得包含凭据'


def test_budget_is_read_only(portal_url):
    files = sorted((ROOT / '01-ai-customer-service/customer-service').glob('.runtime*/external_budget.json'))
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files}
    get_json(f'{portal_url}/api/budget')
    for path, snapshot in before.items():
        assert (path.read_bytes(), path.stat().st_mtime_ns) == snapshot


def test_missing_root_degrades_gracefully(tmp_path):
    data = portal_server.collect_budget(tmp_path)
    entry = next(item for item in data['projects'] if item['id'] == '01')
    assert entry['ledgers'] == []
    assert len(data['projects']) == 8


def test_budget_no_store_cache_header(portal_url):
    with get_response(f'{portal_url}/api/budget') as response:
        assert response.headers.get('Cache-Control') == 'no-store'


def test_status_endpoint_regression(portal_url):
    states = get_json(f'{portal_url}/api/status')
    assert len(states) == 8
    for item in states:
        assert set(item) >= {'id', 'status', 'frontend', 'backend', 'scope'}
        assert item['status'] in ('available', 'stopped', 'error', 'unconfigured')
