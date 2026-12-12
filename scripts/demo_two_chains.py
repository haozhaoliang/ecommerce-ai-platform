#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 10B 一键演示：一条命令启动并验证两条已验收业务链（0 付费调用）。

业务职责：
- 链A（Stage 3）：02 离线工作流 → 05 素材交付 → 04 审核发布 → 01 知识快照检索。
- 链B（Stage 9）：01 会话候选 → 04 幂等导入审核 → 发布/撤回 → 01 检索可见性闭环。
- 门户 availability 真实刷新验证：共享后端启动/停止前后分别读取 /api/status，
  证明状态来自实时探测（核查结论：门户无 60 秒缓存；60 秒仅存在于 SSO 短码过期）。

调用链：本脚本 → 隔离 PostgreSQL（STAGE1_DB_NAME，默认 ecommerce_ai_stage1）
→ uvicorn 共享后端(8004) → provision_service_identity.py 幂等供给
→ pytest tests/test_stage3_business_loop.py（链A）
→ pytest tests/test_stage9_backflow.py（链B，fixture 自启 01 mock 于 8000）
→ 门户 /api/status 观测 → 仅停止本次启动的进程（按 Popen 进程组，绝不触碰外部服务）。

异常边界：
- 8004/8000 被占用时响亮失败，不终止任何既有进程；3000 被占用时复用现有门户只读观测。
- 缺少 .runtime/runtime.env 或必要凭据时立即失败（与 Stage 8B fail-closed 一致）。
- 隔离库不存在时仅 CREATE DATABASE 新建，绝不 DROP/重置任何数据库。
- 任一链失败：保留日志、完成清理、以非零码退出并如实汇报。

运行：shared/ai-sale-suite/backend/.venv/bin/python scripts/demo_two_chains.py
全程 Mock/离线 Provider（QUIZ_OFFLINE_MODE=true、local embedding、01 mock），0 次付费调用。
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / 'shared/ai-sale-suite/backend'
VENV_PY = SHARED / '.venv/bin/python'
RUNTIME_ENV = ROOT / '.runtime/runtime.env'
LOG_DIR = ROOT / '.runtime/logs'
DB_NAME = os.environ.get('STAGE1_DB_NAME', 'ecommerce_ai_stage1')
PORTAL = 'http://127.0.0.1:3000'
SHARED_BASE = 'http://127.0.0.1:8004'


def http_json(url, timeout=4):
    """本地只读探测：绕过系统代理，避免 CORS/代理误报。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as response:
        return json.loads(response.read())


def port_free(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(('127.0.0.1', port)) != 0


def load_credentials():
    if not RUNTIME_ENV.exists():
        raise SystemExit('缺少 .runtime/runtime.env：拒绝启动（fail-closed，不回落 SQLite）。')
    credentials = dict(line.split('=', 1) for line in RUNTIME_ENV.read_text().splitlines()
                       if '=' in line and not line.strip().startswith('#'))
    for key in ('ECOMMERCE_DB_HOST', 'ECOMMERCE_DB_PORT', 'ECOMMERCE_DB_USER',
                'ECOMMERCE_DB_PASSWORD', 'STAGE1_ADMIN_PASSWORD', 'SERVICE_CONTENT02_PASSWORD',
                'AI_SALE_JWT_SECRET_KEY'):
        if not credentials.get(key):
            raise SystemExit(f'runtime.env 缺少 {key}，无法运行隔离演示。')
    return credentials


def ensure_database(credentials):
    """隔离库存在性检查；缺失时仅新建，绝不触碰其他数据库。"""
    import psycopg2
    from psycopg2 import sql
    dsn = dict(host=credentials['ECOMMERCE_DB_HOST'], port=int(credentials['ECOMMERCE_DB_PORT']),
               user=credentials['ECOMMERCE_DB_USER'], password=credentials['ECOMMERCE_DB_PASSWORD'])
    try:
        connection = psycopg2.connect(dbname=DB_NAME, **dsn)
        connection.close()
        return 'exists'
    except psycopg2.OperationalError as exc:
        if 'does not exist' not in str(exc):
            raise
    connection = psycopg2.connect(dbname='postgres', **dsn)
    connection.autocommit = True
    with connection.cursor() as cursor:
        cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(DB_NAME)))
    connection.close()
    return 'created'


def apply_migrations(credentials):
    """幂等迁移（全部 IF NOT EXISTS 增量）；与 close_integration_check 同一元组。"""
    import psycopg2
    connection = psycopg2.connect(dbname=DB_NAME, host=credentials['ECOMMERCE_DB_HOST'],
                                  port=int(credentials['ECOMMERCE_DB_PORT']),
                                  user=credentials['ECOMMERCE_DB_USER'],
                                  password=credentials['ECOMMERCE_DB_PASSWORD'])
    try:
        for name in ('0005_generated_deliveries.sql', '0006_stage1_identity.sql',
                     '0007_stage9_candidate_backflow.sql', '0008_stage10_quiz_source_review.sql'):
            with connection.cursor() as cursor:
                cursor.execute((ROOT / 'infrastructure/postgres/migrations' / name).read_text())
            connection.commit()
    finally:
        connection.close()


def wait_health(url, deadline_seconds, process=None):
    deadline = time.time() + deadline_seconds
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            return False
        try:
            http_json(url, timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


def stop_owned(process, name):
    """只停止本脚本 Popen 的进程组（start_new_session 保证 pgid==pid），不触碰外部进程。"""
    if process is None or process.poll() is not None:
        return f'{name}: 已退出'
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
    return f'{name}: 已停止 pid={process.pid}'


def portal_backend_states():
    states = http_json(f'{PORTAL}/api/status')
    return {item['id']: item['backend'] for item in states}


def run_pytest(target, env, timeout=900):
    process = subprocess.run([str(VENV_PY), '-m', 'pytest', target, '-q'], cwd=str(ROOT),
                             env=env, capture_output=True, text=True, timeout=timeout)
    tail = '\n'.join((process.stdout or '').splitlines()[-6:])
    return process.returncode == 0, tail


def main():
    credentials = load_credentials()
    # 前置端口核查：8004/8000 必须空闲；绝不终止既有进程（含外部 Enterprise RAG 8501/8765）。
    for port, label in ((8004, '共享后端'), (8000, '01 客服')):
        if not port_free(port):
            raise SystemExit(f'端口 {port}（{label}）已被占用：请先核实并停止既有实例，本脚本不终止外部进程。')
    portal_owned = port_free(3000)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    db_state = ensure_database(credentials)
    database_url = 'postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}'.format(
        user=quote(credentials['ECOMMERCE_DB_USER']), password=quote(credentials['ECOMMERCE_DB_PASSWORD']),
        host=credentials['ECOMMERCE_DB_HOST'], port=credentials['ECOMMERCE_DB_PORT'], name=DB_NAME)

    shared_env = dict(os.environ)
    shared_env.pop('__PYVENV_LAUNCHER__', None)  # macOS venv 启动器坑（Stage 10A 经验）
    shared_env.pop('ASSESSMENT_LLM_PROVIDER', None)  # 演示不走真实评分 Provider
    shared_env.update(DATABASE_URL=database_url, STAGE1_DB_NAME=DB_NAME,
                      COMMERCE_EMBEDDING_PROVIDER='local', MATERIAL_STORAGE_PROVIDER='local',
                      MATERIAL_LOCAL_ROOT=str(ROOT / '.runtime/demo-materials'),
                      QUIZ_OFFLINE_MODE='true', AI_SALE_JWT_SECRET_KEY=credentials['AI_SALE_JWT_SECRET_KEY'])
    test_env = dict(os.environ, STAGE1_DB_NAME=DB_NAME)

    shared_process = portal_process = None
    observations = []
    chain_a = chain_b = False
    tail_a = tail_b = ''
    started = []
    try:
        shared_log = open(LOG_DIR / 'demo-shared.log', 'ab')
        shared_process = subprocess.Popen(
            [str(VENV_PY), '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8004'],
            cwd=str(SHARED), env=shared_env, stdout=shared_log, stderr=subprocess.STDOUT,
            start_new_session=True)
        started.append(f'shared pid={shared_process.pid}')
        if not wait_health(f'{SHARED_BASE}/health', 60, shared_process):
            raise RuntimeError(f'共享后端 60 秒内未就绪，日志见 {LOG_DIR}/demo-shared.log')
        apply_migrations(credentials)
        provision = subprocess.run([str(VENV_PY), str(ROOT / 'scripts/provision_service_identity.py')],
                                   env=test_env, capture_output=True, text=True, timeout=120)
        if provision.returncode:
            raise RuntimeError(f'身份供给失败：{provision.stderr[-500:]}')

        if portal_owned:
            portal_log = open(LOG_DIR / 'demo-portal.log', 'ab')
            portal_process = subprocess.Popen([sys.executable, str(ROOT / 'portal/server.py')],
                                              cwd=str(ROOT), stdout=portal_log, stderr=subprocess.STDOUT,
                                              start_new_session=True)
            started.append(f'portal pid={portal_process.pid}')
            if not wait_health(f'{PORTAL}/api/budget', 20, portal_process):
                raise RuntimeError('门户 20 秒内未就绪')
        else:
            print('门户 3000 已有实例：复用现有门户做只读观测，不停止它。')

        # 观测点1：共享后端已启动 → 04/05/06 后端探测应为 available（实时，无缓存）。
        states = portal_backend_states()
        observations.append({'point': 'shared-up', 'backends': states})
        if not all(states.get(pid) == 'available' for pid in ('04', '05', '06')):
            raise RuntimeError(f'门户未如实反映共享后端启动：{states}')

        chain_a, tail_a = run_pytest('tests/test_stage3_business_loop.py', test_env)
        print(f'[链A Stage3 02→05→04→01] {"PASS" if chain_a else "FAIL"}\n{tail_a}')

        # 链B fixture 自启 01（mock）；运行期间观测门户 01 后端真实转为 available。
        chain_b_process = subprocess.Popen([str(VENV_PY), '-m', 'pytest',
                                            'tests/test_stage9_backflow.py', '-q'], cwd=str(ROOT),
                                           env=test_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           text=True)
        saw_01_available = False
        deadline = time.time() + 180
        while time.time() < deadline and chain_b_process.poll() is None:
            try:
                if portal_backend_states().get('01') == 'available':
                    saw_01_available = True
                    observations.append({'point': 'chain-b-01-up', 'backends': portal_backend_states()})
                    break
            except Exception:
                pass
            time.sleep(2)
        stdout_b, _ = chain_b_process.communicate(timeout=900)
        tail_b = '\n'.join((stdout_b or '').splitlines()[-6:])
        chain_b = chain_b_process.returncode == 0
        print(f'[链B Stage9 01→04→01 回流] {"PASS" if chain_b else "FAIL"}\n{tail_b}')
        if not saw_01_available:
            observations.append({'point': 'chain-b-01-up', 'backends': '未在运行窗口内观测到（如实记录）'})

        # 观测点2：链B结束（fixture 已停 01）→ 01 后端应回到 stopped，04/05/06 仍 available。
        states = portal_backend_states()
        observations.append({'point': 'chains-done', 'backends': states})
    finally:
        cleanup = [stop_owned(shared_process, 'shared')]
        # 观测点3：共享后端停止后门户应实时回落（先观测再停本次启动的门户）。
        try:
            if portal_process is not None or not port_free(3000):
                time.sleep(1)
                observations.append({'point': 'shared-down', 'backends': portal_backend_states()})
        except Exception as exc:
            observations.append({'point': 'shared-down', 'error': str(exc)})
        cleanup.append(stop_owned(portal_process, 'portal'))
        for port in (8004, 8000):
            if not port_free(port):
                cleanup.append(f'警告：端口 {port} 仍被占用（非本脚本进程，未触碰）')
        print('\n'.join(cleanup))

    summary = {'isolated_db': DB_NAME, 'database': db_state,
               'chain_a_stage3': 'passed' if chain_a else 'failed',
               'chain_b_stage9': 'passed' if chain_b else 'failed',
               'portal_observations': observations, 'processes_started': started,
               'real_model_requests': 0, 'external_processes_touched': 0,
               'note': '全程 Mock/离线 Provider；门户 availability 为实时探测（无 60 秒缓存，60 秒仅为 SSO 短码过期）。'}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    (ROOT / '.runtime/demo-two-chains.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if chain_a and chain_b else 1


if __name__ == '__main__':
    sys.exit(main())
