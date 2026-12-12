"""无需原库、个人账号或模型密钥的隔离浏览器演示。

使用现有 01/03/04/05/06 页面与真实回环业务接口。独立 PostgreSQL、
切片 SQLite 和本地素材目录仅存合成数据；临时账号密码只输出到启动终端。
前台进程退出时只关闭自己启动的服务，保留日志与合成验收记录。
"""
import argparse
import contextlib
from datetime import datetime, timezone
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import subprocess
import sys
from threading import Thread
from urllib.parse import quote

import httpx

from interview_acceptance import (
    CLIP, CLIP_START, ROOT, SHARED, isolated_postgres, local_port, postgres_bin, running_process, service,
)

DOCS = ROOT / 'docs/demo'
FIXTURE = DOCS / 'fixtures/synthetic-thermos.mp4'
CUSTOMER = ROOT / '01-ai-customer-service/customer-service'
FRONTENDS = {
    '03': ('03-live-clipping-agent', '/tasks'),
    '04': ('04-data-platform', '/knowledge'),
    '05': ('05-ai-asset-center', '/materials'),
    '06': ('06-sales-assessment', '/quiz'),
}
SKU = 'OFFLINE-THERMOS-500ML'
PRODUCT = 'OFFLINE-THERMOS'


def check_requirements():
    """在创建运行目录和数据库前找齐本轮已有依赖。"""
    node = shutil.which('node')
    executables = [project / '.venv/bin/python' for project in (SHARED, CLIP, CUSTOMER)]
    assets = [ROOT / project / 'frontend/node_modules/vite/bin/vite.js' for project, _ in FRONTENDS.values()]
    missing = [str(path.relative_to(ROOT)) for path in [*executables, *assets, FIXTURE] if not path.is_file()]
    if not node:
        missing.append('Node.js')
    if missing:
        raise RuntimeError('缺少演示依赖：' + '、'.join(missing) + '。请按 README 的依赖段准备。')
    bin_dir = postgres_bin()
    pg_config = bin_dir / 'pg_config'
    if pg_config.is_file():
        sharedir = subprocess.check_output([str(pg_config), '--sharedir'], text=True, timeout=5).strip()
        if not (Path(sharedir) / 'extension/vector.control').is_file():
            raise RuntimeError('指定的 PostgreSQL 未安装 pgvector 扩展。')
    return node


def database_url(host, port, user, password, name):
    return f'postgresql+psycopg2://{quote(user, safe="")}:{quote(password, safe="")}@{host}:{port}/{name}'


def allocate_ports(names):
    """避免同一启动计划内部端口碰撞，实际监听仍以服务就绪检查为准。"""
    result = {}
    for name in names:
        port = local_port()
        while port in result.values():
            port = local_port()
        result[name] = port
    return result


def seed_catalog(url, env, sales_password):
    """只通过临时共享实例 API 供给演示角色及 SKU，库存记录保持真实时效语义。"""
    with httpx.Client(base_url=url, trust_env=False, timeout=8) as client:
        def post(path, data):
            response = client.post(path, json=data)
            response.raise_for_status()
            return response.json()

        login = post('/api/auth/login', {'username': 'stage1-admin', 'password': env['STAGE1_ADMIN_PASSWORD']})
        post('/api/auth/register', {'username': 'offline-sales', 'password': sales_password})
        client.headers['Authorization'] = 'Bearer ' + login['access_token']
        admin_id = login['user']['id']
        post(f'/api/rbac/users/{admin_id}/roles', {'roles': ['super_admin', 'customer_service']})
        accounts = client.get('/api/rbac/users')
        accounts.raise_for_status()
        sales = next(user for user in accounts.json() if user['username'] == 'offline-sales')
        post(f"/api/rbac/users/{sales['id']}/roles", {'roles': ['sales']})
        post(f"/api/rbac/users/{sales['id']}/systems", {'systems': ['06']})
        product = post('/api/catalog/products', {
            'product_code': PRODUCT, 'name': '合成演示保温杯', 'category': '离线演示',
            'description': '本地演示专用合成商品。',
        })
        post('/api/catalog/skus', {
            'product_id': product['id'], 'sku_code': SKU, 'name': '500 ml', 'attributes': {'capacity_ml': '500'},
        })


class Guide(BaseHTTPRequestHandler):
    """演示导航仅暴露固定静态资源和回环地址，账号密码由终端提供。"""
    def __init__(self, *args, manifest, **kwargs):
        self.manifest = manifest
        super().__init__(*args, **kwargs)

    def do_GET(self):
        assets = {
            '/': (DOCS / 'offline-guide.html', 'text/html; charset=utf-8'),
            '/styles.css': (ROOT / 'portal/styles.css', 'text/css; charset=utf-8'),
            '/sample.mp4': (FIXTURE, 'video/mp4'),
        }
        if self.path == '/api/demo':
            payload = json.dumps(self.manifest, ensure_ascii=False).encode()
            mime = 'application/json; charset=utf-8'
        elif self.path in assets:
            path, mime = assets[self.path]
            payload = path.read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if self.path == '/sample.mp4':
            self.send_header('Content-Disposition', f'attachment; filename="{FIXTURE.name}"')
        self.end_headers()
        self.wfile.write(payload)


def local_url(port, path=''):
    return f'http://127.0.0.1:{port}{path}'


def start_demo(node, check_only, browser_check):
    import psycopg2
    from psycopg2 import sql

    work = ROOT / '.runtime/browser-demo' / secrets.token_hex(6)
    work.mkdir(mode=0o700, parents=True)
    sales_password = secrets.token_urlsafe(16)
    with contextlib.ExitStack() as stack:
        host, db_port, db_user, db_password = stack.enter_context(isolated_postgres(work))
        name = 'ecommerce_ai_browser_demo'
        with contextlib.closing(psycopg2.connect(host=host, port=db_port, user=db_user, password=db_password,
                                                 dbname='postgres', connect_timeout=4)) as db:
            db.autocommit = True
            with db.cursor() as cursor:
                cursor.execute(sql.SQL('create database {}').format(sql.Identifier(name)))

        ports = allocate_ports(('shared', 'clip', '01', *FRONTENDS))
        shared_url = local_url(ports['shared'])
        env = {key: value for key, value in os.environ.items()
               if key in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'TZ', 'TMPDIR'}}
        env.update(
            DATABASE_URL=database_url(host, db_port, db_user, db_password, name),
            ECOMMERCE_DB_HOST=host, ECOMMERCE_DB_PORT=str(db_port), ECOMMERCE_DB_USER=db_user,
            ECOMMERCE_DB_PASSWORD=db_password, ECOMMERCE_DB_NAME=name, STAGE1_DB_NAME=name,
            AI_SALE_JWT_SECRET_KEY=secrets.token_urlsafe(40), STAGE1_ADMIN_PASSWORD=secrets.token_urlsafe(20),
            SERVICE_CONTENT02_PASSWORD=secrets.token_urlsafe(20), SERVICE_LIVECLIP03_PASSWORD=secrets.token_urlsafe(20),
            SERVICE_MCP07_PASSWORD=secrets.token_urlsafe(20),
            MATERIAL_STORAGE_PROVIDER='local', MATERIAL_LOCAL_ROOT=str(work / 'materials'), AI_SALE_DEBUG='false',
            COMMERCE_EMBEDDING_PROVIDER='local', QUIZ_OFFLINE_MODE='true',
        )
        def api(project, port, process_env, args, health, log):
            stack.enter_context(service(project, args, dict(process_env, PYTHONPATH=str(project)),
                                        work / log, port, health, cwd=work))

        def uvicorn(port):
            return ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port)]

        api(SHARED, ports['shared'], env, uvicorn(ports['shared']), '/health', 'shared.log')
        provision = ROOT / 'scripts/provision_service_identity.py'
        subprocess.run([str(SHARED / '.venv/bin/python'), '-B', str(provision)],
                       cwd=work, env=env, check=True, capture_output=True, timeout=30)
        seed_catalog(shared_url, env, sales_password)
        clip_env = dict(env, DATABASE_URL=f'sqlite+aiosqlite:///{work / "clip.sqlite"}',
                        TEMP_DIR=str(work / 'temp'), STORAGE_DIR=str(work / 'clips'), OFFLINE_MOCK='true',
                        INTERVIEW_CLIP_PORT=str(ports['clip']), INTERVIEW_SCRIPTS=str(ROOT / 'scripts'),
                        INTERVIEW_CLIP_FIXTURE=str(FIXTURE), ASSET_CENTER_BASE_URL=shared_url,
                        ASSET_CENTER_USERNAME='svc-liveclip03', ASSET_CENTER_PASSWORD=env['SERVICE_LIVECLIP03_PASSWORD'])
        api(CLIP, ports['clip'], clip_env, ['-c', CLIP_START], '/api/health', '03.log')
        customer_env = dict(env, CS_MODE='integrated', CS_RUNTIME_DIR=str(work / '01'),
                            CS_ALLOW_PAID_API='0', CS_ALLOW_LANGSMITH_UPLOAD='0', CS_DEMO_IDENTITIES='0',
                            CS_EMBEDDING_PROVIDER='test-hash', CS_INTERVIEW_OFFLINE='1',
                            LLM_PROVIDER='mock', BUSINESS_API_BASE_URL=shared_url)
        api(CUSTOMER, ports['01'], customer_env, uvicorn(ports['01']), '/health', '01.log')
        with httpx.Client(trust_env=False, timeout=5) as client:
            tasks = client.get(local_url(ports['clip'], '/api/tasks'))
            tasks.raise_for_status()
            clip_task, = tasks.json()
            health = client.get(local_url(ports['01'], '/health')).json()
            if health.get('test_provider') is not True:
                raise RuntimeError('01 演示 Provider 未确认启用。')
        links = {'01': local_url(ports['01'])}
        for key, (project, path) in FRONTENDS.items():
            frontend = ROOT / project / 'frontend'
            target = local_url(ports['clip']) if key == '03' else shared_url
            target_key = 'VITE_CLIP_API_TARGET' if key == '03' else 'VITE_API_TARGET'
            frontend_env = dict(env, **{target_key: target}, NODE_OPTIONS='--dns-result-order=ipv4first')
            argv = [node, str(frontend / 'node_modules/vite/bin/vite.js'),
                    '--host', '127.0.0.1', '--strictPort', '--port', str(ports[key])]
            stack.enter_context(running_process(argv, frontend, frontend_env, work / f'{key}-ui.log', ports[key], path))
            links[key] = local_url(ports[key], f"/tasks/{clip_task['id']}" if key == '03' else path)

        manifest = {'profile': 'offline-demo', 'sku': SKU, 'product': PRODUCT, 'links': links,
                    'mode': '离线合成演示', 'started_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
        handler = partial(Guide, manifest=manifest)
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as guide:
            guide_url = local_url(guide.server_port)
            (work / 'endpoints.json').write_text(json.dumps(manifest | {'guide': guide_url}, ensure_ascii=False, indent=2))
            print(f'演示入口 {guide_url}\n运行日志 {work}', flush=True)
            if check_only:
                return
            if browser_check:
                worker = Thread(target=guide.serve_forever, daemon=True)
                worker.start()
                try:
                    test_env = dict(customer_env, DEMO_WORKSPACE=str(work),
                                    DEMO_TEST_ADMIN=env['STAGE1_ADMIN_PASSWORD'], DEMO_TEST_SALES=sales_password)
                    if os.environ.get('INTERVIEW_CHROMIUM_EXECUTABLE'):
                        test_env['INTERVIEW_CHROMIUM_EXECUTABLE'] = os.environ['INTERVIEW_CHROMIUM_EXECUTABLE']
                    result = subprocess.run([str(CUSTOMER / '.venv/bin/python'), '-B',
                                             str(ROOT / 'scripts/interview_browser_smoke.py')],
                                            cwd=ROOT, env=test_env, text=True, capture_output=True, timeout=150)
                    stderr = result.stderr.replace(env['STAGE1_ADMIN_PASSWORD'], '[临时密码]').replace(
                        sales_password, '[临时密码]')
                    (work / 'browser-smoke.log').write_text(result.stdout + stderr, encoding='utf-8')
                    print(result.stdout.strip(), flush=True)
                    if result.returncode:
                        raise RuntimeError('浏览器回归失败，见 browser-smoke.log。')
                finally:
                    guide.shutdown()
                    worker.join(timeout=5)
                return
            print(f"管理员 stage1-admin / {env['STAGE1_ADMIN_PASSWORD']}\n"
                  f"考生 offline-sales / {sales_password}\n"
                  "只用于本次合成演示。保持终端运行，Ctrl+C 关闭。", flush=True)
            guide.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='只检查启动依赖，不启动服务')
    mode.add_argument('--startup-smoke', action='store_true', help='启动并检查全部页面，然后关闭临时服务')
    mode.add_argument('--browser-smoke', action='store_true', help='用安装的 Playwright/Chromium 跑完核心页面，再关闭临时服务')
    args = parser.parse_args()
    try:
        node = check_requirements()
        if args.check:
            print('Python、Node、前端依赖、PostgreSQL 工具和合成视频已找到。')
            return 0
        def request_stop(_signum, _frame):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, request_stop)
        start_demo(node, args.startup_smoke, args.browser_smoke)
        return 0
    except KeyboardInterrupt:
        print('演示服务已退出。')
        return 0
    except (RuntimeError, OSError, httpx.HTTPError, subprocess.SubprocessError) as error:
        print(f'启动未完成：{error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
