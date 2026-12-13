"""在独立 PostgreSQL/SQLite 中验证面试主链路，保留当天运行证据。

仅使用回环地址与随机名称的新库，从既有 ORM 初始化。启动 03 和共享后端，
运行真实 HTTP 与本地对象存储链路；ASR、LLM 和向量模型全部显式关闭或替换
为离线实现。只停止自己启动的子进程，工作库和报告供复查。
"""
import argparse
import contextlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / 'shared/ai-sale-suite/backend'
CLIP = ROOT / '03-live-clipping-agent/backend'
OPENER = build_opener(ProxyHandler({}))
CLIP_START = """
import asyncio
import os
import sys
from pathlib import Path
sys.path.insert(0, os.environ['INTERVIEW_SCRIPTS'])
from local_clip_app import ensure_sqlite_driver, prepare_database
ensure_sqlite_driver()
asyncio.run(prepare_database())
from app.db import async_session, engine
from app.models.database import Task, Clip

async def seed():
    async with async_session() as session:
        source = os.environ.get('INTERVIEW_CLIP_FIXTURE', 'synthetic.mp4')
        task = Task(status='done', progress=100, video_filename=Path(source).name,
                    source_path=source, video_duration=30)
        task.clips.append(Clip(clip_index=1, title='合成商品外观展示', summary='离线验收夹具',
                               clip_type='product', start_time=0, end_time=30, duration=30,
                               virality_score=80, suggested_caption='合成验收'))
        session.add(task)
        await session.commit()
    await engine.dispose()

asyncio.run(seed())
import uvicorn
uvicorn.run('app.main:app', host='127.0.0.1',port=int(os.environ['INTERVIEW_CLIP_PORT']))
"""


def local_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_ready(process, port, path):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with OPENER.open(f'http://127.0.0.1:{port}{path}', timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.25)
    raise RuntimeError(f'独立服务 {port} 启动失败，见运行日志。')


@contextlib.contextmanager
def running_process(argv, directory, env, log, port, path):
    with log.open('w') as output:
        process = subprocess.Popen(argv, cwd=directory, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            wait_ready(process, port, path)
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def service(directory, args, env, log, port, path, *, cwd=None):
    return running_process([str(directory / '.venv/bin/python'), '-B', *args],
                           cwd or directory, env, log, port, path)


def postgres_bin():
    """定位已有 PostgreSQL 工具，启动时再初始化测试实例。"""
    bundled = ROOT / '.runtime/postgres/bin'
    configured = os.environ.get('INTERVIEW_PG_BIN')
    if configured:
        bin_dir = Path(configured).resolve()
    elif (bundled / 'initdb').is_file():
        bin_dir = bundled
    elif binary := shutil.which('pg_config'):
        bin_dir = Path(subprocess.check_output([binary, '--bindir'], text=True).strip())
    else:
        raise RuntimeError('缺少 PostgreSQL 安装；可用 INTERVIEW_PG_BIN 指定 bin 目录。')
    if not all(os.access(bin_dir / name, os.X_OK) for name in ('initdb', 'pg_ctl')):
        raise RuntimeError('指定的 PostgreSQL bin 目录缺少可执行的 initdb 或 pg_ctl。')
    return bin_dir


@contextlib.contextmanager
def isolated_postgres(run):
    """在空目录初始化专用实例，原运行数据库和账号无需参与验收。"""
    import psycopg2

    bin_dir = postgres_bin()
    user, password = 'interview_local', secrets.token_urlsafe(28)
    datadir = run.resolve() / 'postgres'
    password_file = run / 'bootstrap-password'
    password_file.touch(mode=0o600)
    try:
        password_file.write_text(password + '\n')
        with (run / 'initdb.log').open('w') as output:
            subprocess.run([str(bin_dir / 'initdb'), '-D', str(datadir), '-U', user, '--no-locale',
                            '--encoding=UTF8', '--auth=scram-sha-256', f'--pwfile={password_file}'],
                           stdout=output, stderr=subprocess.STDOUT, check=True, timeout=45)
    finally:
        password_file.unlink(missing_ok=True)
    port = local_port()
    control = [str(bin_dir / 'pg_ctl'), '-D', str(datadir)]
    options = shlex.join(['-h', '127.0.0.1', '-p', str(port), '-c', 'unix_socket_directories='])
    try:
        subprocess.run([*control, '-l', str(run / 'postgres.log'), '-o', options, '-w', '-t', '15', 'start'],
                       check=True, capture_output=True, timeout=20)
        with contextlib.closing(psycopg2.connect(host='127.0.0.1', port=port, dbname='postgres', user=user,
                                                 password=password, connect_timeout=4)) as probe:
            with probe.cursor() as cursor:
                cursor.execute('show data_directory')
                if Path(cursor.fetchone()[0]).resolve() != datadir:
                    raise RuntimeError('验收 PostgreSQL 实例与指定数据目录不符。')
        yield '127.0.0.1', port, user, password
    finally:
        if (datadir / 'postmaster.pid').exists():
            subprocess.run([*control, '-m', 'fast', '-w', '-t', '15', 'stop'],
                           check=True, capture_output=True, timeout=20)


def main():
    """严格隔离端口、身份、对象目录与数据库名称；报告记录实际完成的测试数量。"""
    import psycopg2
    from psycopg2 import sql

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorized-real-chat', action='store_true',
                        help='额外验证 01 真实问答；仅在已获本轮预算授权时使用')
    parser.add_argument('--real-case', action='append', choices=('customer', 'assessment', 'content'),
                        help='选择真实 Chat 用例，可重复传入；默认只验证客服')
    args = parser.parse_args()
    if args.real_case and not args.authorized_real_chat:
        parser.error('--real-case 必须显式加 --authorized-real-chat')
    real_cases = list(dict.fromkeys(args.real_case or ['customer'])) if args.authorized_real_chat else []
    if args.authorized_real_chat and not os.environ.get('DASHSCOPE_API_KEY'):
        raise RuntimeError('缺少 Token Plan 凭据，无法开始真实问答。')
    run_id = secrets.token_hex(6)
    db_name = f'ecommerce_ai_interview_{run_id}'
    run = ROOT / '.runtime/interview' / run_id
    run.mkdir(mode=0o700, parents=True)
    report = {'run_id': run_id, 'database': db_name, 'offline_model_requests': 0,
              'scope': '离线、独立数据库、03 交付 API 至 01 知识检索，无浏览器交互',
              'passed': False, 'tests': {}, 'real_chat_cases': real_cases}
    with contextlib.ExitStack() as stack:
        stack.callback(save_report, run, report)
        host, pg_port, user, password = stack.enter_context(isolated_postgres(run))
        db = psycopg2.connect(host=host, port=pg_port, user=user, password=password, dbname='postgres',
                              connect_timeout=4)
        with contextlib.closing(db):
            db.autocommit = True
            with db.cursor() as cursor:
                cursor.execute(sql.SQL('create database {}').format(sql.Identifier(db_name)))

        shared_port, clip_port = local_port(), local_port()
        while clip_port == shared_port:
            clip_port = local_port()
        shared_url = f'http://127.0.0.1:{shared_port}'
        env = {name: value for name, value in os.environ.items()
               if name in {'PATH', 'HOME', 'LANG', 'LC_ALL', 'TZ', 'TMPDIR', 'SSL_CERT_FILE'}}
        env.update(
            ECOMMERCE_DB_USER=user, ECOMMERCE_DB_PASSWORD=password, ECOMMERCE_DB_HOST=host,
            ECOMMERCE_DB_PORT=str(pg_port), ECOMMERCE_DB_NAME=db_name, STAGE1_DB_NAME=db_name,
            STAGE1_API_BASE=shared_url, STAGE5_03_BASE=f'http://127.0.0.1:{clip_port}',
            DATABASE_URL=f'postgresql+psycopg2://{quote(user, safe="")}:{quote(password, safe="")}@{host}:{pg_port}/{db_name}',
            AI_SALE_JWT_SECRET_KEY=secrets.token_urlsafe(40), STAGE1_ADMIN_PASSWORD=secrets.token_urlsafe(24),
            SERVICE_CONTENT02_PASSWORD=secrets.token_urlsafe(24), SERVICE_LIVECLIP03_PASSWORD=secrets.token_urlsafe(24),
            SERVICE_MCP07_PASSWORD=secrets.token_urlsafe(24),
            COMMERCE_EMBEDDING_PROVIDER='local', MATERIAL_STORAGE_PROVIDER='local',
            MATERIAL_LOCAL_ROOT=str(run / 'materials'), QUIZ_OFFLINE_MODE='true',
            AI_SALE_DEBUG='false', INTERVIEW_ISOLATED='1', INTERVIEW_CS_RUNTIME=str(run / '01'),
        )
        if args.authorized_real_chat:
            env.update(INTERVIEW_REAL_CHAT=','.join(real_cases), DASHSCOPE_API_KEY=os.environ['DASHSCOPE_API_KEY'],
                       LLM_MODEL=os.environ.get('ECOMMERCE_CHAT_MODEL') or 'qwen3.8-flash',
                       LLM_MAX_OUTPUT_TOKENS='2048')
        clip_env = dict(env, DATABASE_URL=f'sqlite+aiosqlite:///{run / "clip.sqlite"}',
                        STORAGE_DIR=str(run / '03'), TEMP_DIR=str(run / 'temp'), OFFLINE_MOCK='true',
                        ASSET_CENTER_BASE_URL=shared_url, ASSET_CENTER_USERNAME='svc-liveclip03',
                        ASSET_CENTER_PASSWORD=env['SERVICE_LIVECLIP03_PASSWORD'],
                        INTERVIEW_SCRIPTS=str(ROOT / 'scripts'), INTERVIEW_CLIP_PORT=str(clip_port))
        py = str(SHARED / '.venv/bin/python')
        with service(SHARED, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(shared_port)],
                     env, run / 'shared.log', shared_port, '/health'):
            subprocess.run([py, '-B', str(ROOT / 'scripts/provision_service_identity.py')],
                           env=env, check=True, timeout=40)
            with service(CLIP, ['-c', CLIP_START], clip_env, run / '03.log', clip_port, '/api/health'):
                for name, args in (
                    ('main_chain', ['tests/test_stage5_clip_delivery.py', '-k', '03_backend_proxy']),
                    ('review_boundary', ['tests/test_quiz_preview_permissions.py']),
                ):
                    completed = subprocess.run([py, '-B', '-m', 'pytest', '-q', '-rA', *args],
                                               cwd=ROOT, env=env, text=True, capture_output=True, timeout=240)
                    (run / f'{name}.log').write_text(completed.stdout + completed.stderr)
                    passed = completed.returncode == 0 and ' passed' in completed.stdout and ' skipped' not in completed.stdout
                    report['tests'][name] = {'passed': passed, 'exit_code': completed.returncode}
                    print(f'{name}: {"PASS" if passed else "FAIL"}', flush=True)
        report['passed'] = all(row['passed'] for row in report['tests'].values()) and len(report['tests']) == 2
    return 0 if report['passed'] else 1


def save_report(run, report):
    report['finished_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    (run / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(run / 'report.json', flush=True)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'验收未完成（{type(error).__name__}），见已保存的运行日志。', file=sys.stderr)
        sys.exit(1)
