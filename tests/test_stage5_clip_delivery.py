# -*- coding: utf-8 -*-
"""Stage 5 验收：03直播切片 → 05素材中心真实文件交付（真实HTTP+隔离PostgreSQL）。

链路：合成MP4字节 → svc-liveclip03服务身份 POST /api/asset-governance/clips
→ 本地对象存储写真实文件 + materials/media_assets/generated_deliveries 单事务
→ 05治理面板人工批准/发布门禁 → 视频资产≠可信文本知识（Mock不入库）。

前置：共享后端以隔离库启动（默认8004，STAGE1_DB_NAME=ecommerce_ai_stage1）；
svc-liveclip03 已供给；凭据来自 .runtime/runtime.env（不入库不打印）。
运行：STAGE1_DB_NAME=ecommerce_ai_stage1 shared/ai-sale-suite/backend/.venv/bin/python \
      -m pytest tests/test_stage5_clip_delivery.py -q
03代理测试需03后端（8003）已启动，未启动自动跳过；失败注入用进程内mini app+临时存储目录。
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import uuid
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('STAGE1_API_BASE', 'http://127.0.0.1:8004')
BASE03 = os.environ.get('STAGE5_03_BASE', 'http://127.0.0.1:8003')
DB_NAME = os.environ.get('STAGE1_DB_NAME') or 'ecommerce_ai_stage1'  # 默认隔离库，绝不触碰真实业务库
RUNTIME_ENV = ROOT / '.runtime/runtime.env'
CREDENTIALS = dict(line.split('=', 1) for line in RUNTIME_ENV.read_text().splitlines()
                   if '=' in line and not line.strip().startswith('#')) if RUNTIME_ENV.is_file() else {}
CREDENTIALS.update({name: os.environ[name] for name in (
    'ECOMMERCE_DB_HOST', 'ECOMMERCE_DB_PORT', 'ECOMMERCE_DB_USER', 'ECOMMERCE_DB_PASSWORD',
) if name in os.environ})
ADMIN_PASSWORD = os.environ.get('STAGE1_ADMIN_PASSWORD', '') or CREDENTIALS.get('STAGE1_ADMIN_PASSWORD', '')
SVC02_PASSWORD = os.environ.get('SERVICE_CONTENT02_PASSWORD', '') or CREDENTIALS.get('SERVICE_CONTENT02_PASSWORD', '')
SVC03_PASSWORD = os.environ.get('SERVICE_LIVECLIP03_PASSWORD', '') or CREDENTIALS.get('SERVICE_LIVECLIP03_PASSWORD', '')
SYN_PASSWORD = 'stage5-synthetic-Passw0rd!'
RUN = uuid.uuid4().hex[:8]
TASK_ID = f's5-task-{RUN}'
MAX_CLIP_BYTES = 100 * 1024 * 1024

pytestmark = pytest.mark.skipif(not ADMIN_PASSWORD or not SVC03_PASSWORD,
                                reason='需要隔离验收环境 STAGE1_ADMIN_PASSWORD / SERVICE_LIVECLIP03_PASSWORD')


def make_mp4(payload: bytes = b'stage5-synthetic-video-payload') -> bytes:
    """构造带真实 ftyp/mdat box 结构的最小合成MP4容器（魔数校验可通过）。"""
    ftyp = struct.pack('>I', 24) + b'ftypisom' + struct.pack('>I', 0) + b'isomiso2'
    mdat = struct.pack('>I', 8 + len(payload)) + b'mdat' + payload
    return ftyp + mdat


def login(username, password):
    response = httpx.post(f'{BASE}/api/auth/login', json={'username': username, 'password': password},
                          timeout=15, trust_env=False)
    assert response.status_code == 200, response.text
    return response.json()['access_token']


def client_for(token):
    return httpx.Client(base_url=BASE, headers={'Authorization': f'Bearer {token}'},
                        timeout=60, trust_env=False)


def db_connection():
    psycopg2 = pytest.importorskip('psycopg2', reason='数据库断言需共享venv的psycopg2')
    return psycopg2.connect(host=CREDENTIALS['ECOMMERCE_DB_HOST'], port=int(CREDENTIALS['ECOMMERCE_DB_PORT']),
                            user=CREDENTIALS['ECOMMERCE_DB_USER'], password=CREDENTIALS['ECOMMERCE_DB_PASSWORD'],
                            dbname=DB_NAME)


def scalar(connection, query, params=()):
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()[0]


def deliver(client, task_id, clip_index, sku_code, content, filename='00_合成切片.mp4',
            mime='video/mp4', **extra):
    data = {'task_id': task_id, 'clip_index': str(clip_index), 'sku_code': sku_code,
            'title': '合成切片', 'start_time': '0', 'end_time': '30',
            'source_video': 's5-source.mp4', 'analysis_mode': 'real'}
    data.update({key: str(value) for key, value in extra.items()})
    return client.post('/api/asset-governance/clips', data=data,
                       files={'file': (filename, content, mime)})


@pytest.fixture(scope='module')
def env():
    """供给合成用户/商品/SKU与服务身份客户端；全部数据带 s5- 前缀便于追溯。"""
    admin = client_for(login('stage1-admin', ADMIN_PASSWORD))
    users = {}
    for username, roles, systems in [('s5-reviewer', ['reviewer'], ['04', '05', '06']),
                                     ('s5-cs', ['customer_service'], ['01']),
                                     ('s5-guest', [], [])]:
        httpx.post(f'{BASE}/api/auth/register', json={'username': username, 'password': SYN_PASSWORD},
                   timeout=15, trust_env=False)
        users[username] = client_for(login(username, SYN_PASSWORD))
    rows = admin.get('/api/rbac/users').json()
    for username, roles, systems in [('s5-reviewer', ['reviewer'], ['04', '05', '06']),
                                     ('s5-cs', ['customer_service'], ['01']),
                                     ('s5-guest', [], [])]:
        user_id = next(row['id'] for row in rows if row['username'] == username)
        if roles:
            assert admin.post(f'/api/rbac/users/{user_id}/roles', json={'roles': roles}).status_code == 200
        if systems:
            assert admin.post(f'/api/rbac/users/{user_id}/systems', json={'systems': systems}).status_code == 200
    svc03 = client_for(login('svc-liveclip03', SVC03_PASSWORD))
    svc02 = client_for(login('svc-content02', SVC02_PASSWORD)) if SVC02_PASSWORD else None
    product = admin.post('/api/catalog/products', json={
        'product_code': f's5-prod-{RUN}', 'name': f'合成商品Stage5切片{RUN}', 'brand': 'synthetic',
        'category': '合成演示 synthetic', 'description': f'stage5切片交付合成商品{RUN}，仅用于本地验收'}).json()
    sku = admin.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S5-CLIP-{RUN}', 'name': f'合成商品标准装{RUN}',
        'attributes': {'purpose': 'stage5-clip'}}).json()
    proxy_sku = admin.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S5-PROXY-{RUN}', 'name': f'合成商品代理装{RUN}',
        'attributes': {'purpose': 'stage5-proxy'}}).json()
    yield {'admin': admin, 'users': users, 'svc03': svc03, 'svc02': svc02,
           'product': product, 'sku': sku, 'proxy_sku': proxy_sku}
    for client in [admin, svc03, svc02, *users.values()]:
        if client:
            client.close()


def test_01_unauthenticated_401(env):
    """未登录交付一律401（正常404/405不被篡改）。"""
    anonymous = httpx.Client(base_url=BASE, timeout=15, trust_env=False)
    response = deliver(anonymous, TASK_ID, 0, env['sku']['sku_code'], make_mp4())
    assert response.status_code == 401
    anonymous.close()


def test_02_forbidden_403(env):
    """guest无权限403；svc-content02（02文本交付身份）不得冒用03切片上传。"""
    response = deliver(env['users']['s5-guest'], TASK_ID, 0, env['sku']['sku_code'], make_mp4())
    assert response.status_code == 403
    if env['svc02']:
        response = deliver(env['svc02'], TASK_ID, 0, env['sku']['sku_code'], make_mp4())
        assert response.status_code == 403


def test_03_delivery_success_and_real_file(env):
    """合法交付成功：真实文件落存储、SKU关联正确、初始pending/draft、可下载且字节一致。"""
    content = make_mp4(b'stage5-main-clip-' + RUN.encode())
    response = deliver(env['svc03'], TASK_ID, 0, env['sku']['sku_code'], content)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['created'] is True
    assert body['sku_code'] == env['sku']['sku_code']
    assert body['product_name'] == env['product']['name']
    assert body['product_code'] == env['product']['product_code']
    assert body['review_status'] == 'pending' and body['publish_status'] == 'draft'
    assert body['file_sha256'] == hashlib.sha256(content).hexdigest()
    assert body['material_id'] is not None and body['asset_id']
    env['delivery'] = body
    env['content'] = content

    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT count(*) FROM generated_deliveries WHERE task_id=%s', (TASK_ID,)) == 1
        assert scalar(connection, 'SELECT file_size FROM materials WHERE id=%s', (body['material_id'],)) == len(content)
        assert scalar(connection, 'SELECT review_status FROM media_assets WHERE id=%s', (body['asset_id'],)) == 'pending'
        assert scalar(connection, 'SELECT asset_type FROM media_assets WHERE id=%s', (body['asset_id'],)) == 'video'
        oss_key = scalar(connection, 'SELECT oss_key FROM materials WHERE id=%s', (body['material_id'],))
        assert oss_key and '..' not in oss_key
    finally:
        connection.close()

    # 05审核员通过签名URL下载真实文件，字节必须与上传完全一致。
    reviewer = env['users']['s5-reviewer']
    preview = reviewer.get(f"/api/materials/{body['material_id']}/preview")
    assert preview.status_code == 200, preview.text
    url = preview.json()['url']
    downloaded = reviewer.get(url)
    assert downloaded.status_code == 200
    assert downloaded.content == content


def test_04_idempotent_replay(env):
    """同任务/同切片/同SKU重复交付：返回原收据，不产生重复素材。"""
    body = env['delivery']
    response = deliver(env['svc03'], TASK_ID, 0, env['sku']['sku_code'], env['content'])
    assert response.status_code == 200
    replay = response.json()
    assert replay['created'] is False and replay['delivery_id'] == body['delivery_id']
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT count(*) FROM generated_deliveries WHERE task_id=%s', (TASK_ID,)) == 1
        assert scalar(connection, "SELECT count(*) FROM materials WHERE uploaded_by='svc-liveclip03' AND description LIKE %s",
                      (f'%{TASK_ID}%',)) == 1
    finally:
        connection.close()


def test_05_conflict_same_key_different_file(env):
    """同幂等键但文件内容不同：409冲突，不落任何新数据。"""
    response = deliver(env['svc03'], TASK_ID, 0, env['sku']['sku_code'], make_mp4(b'different-content'))
    assert response.status_code == 409
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT count(*) FROM generated_deliveries WHERE task_id=%s', (TASK_ID,)) == 1
    finally:
        connection.close()


def test_06_invalid_sku_404(env):
    """SKU不存在拒绝交付，不允许任意字符串伪造商品关系。"""
    response = deliver(env['svc03'], TASK_ID, 5, 'S5-NO-SUCH-SKU', make_mp4())
    assert response.status_code == 404


def test_07_bad_files_422(env):
    """空文件/非MP4容器/错误MIME一律422，且不落库。"""
    sku_code = env['sku']['sku_code']
    assert deliver(env['svc03'], TASK_ID, 6, sku_code, b'').status_code == 422
    assert deliver(env['svc03'], TASK_ID, 6, sku_code, b'this is not a video container').status_code == 422
    assert deliver(env['svc03'], TASK_ID, 6, sku_code, make_mp4(), mime='text/plain').status_code == 422
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT count(*) FROM generated_deliveries WHERE task_id=%s', (TASK_ID,)) == 1
    finally:
        connection.close()


def test_08_oversize_413(env):
    """超过100MB上限返回413。"""
    head = make_mp4(b'')
    oversize = head + b'\0' * (MAX_CLIP_BYTES + 1 - len(head))
    response = deliver(env['svc03'], TASK_ID, 7, env['sku']['sku_code'], oversize)
    assert response.status_code == 413


def test_09_service_least_privilege(env):
    """svc-liveclip03最小权限：只能上传/登记/读目录与治理，不得审核/发布/管理/文本交付。"""
    svc03 = env['svc03']
    body = env['delivery']
    me = svc03.get('/api/auth/me').json()
    assert me['roles'] == ['service_liveclip03']
    assert set(me['permissions']) == {'materials.write', 'materials.read', 'asset.register', 'asset.read', 'catalog.read'}
    assert me['systems'] == [] and me['customer_service_role'] is None
    assert svc03.post('/api/asset-governance/generated', json={
        'task_id': 'x', 'product_id': 'x' * 36, 'sku_id': 'x' * 36, 'version': 1,
        'title': 'x', 'content': 'x' * 20}).status_code == 403
    assert svc03.post(f"/api/asset-governance/assets/{body['asset_id']}/review",
                      json={'decision': 'approved'}).status_code == 403
    assert svc03.post(f"/api/asset-governance/assets/{body['asset_id']}/publish").status_code == 403
    assert svc03.post(f"/api/asset-governance/generated/{body['delivery_id']}/submit-knowledge").status_code == 403
    assert svc03.get('/api/rbac/users').status_code == 403
    assert svc03.post('/api/catalog/products', json={}).status_code == 403
    # 合法只读能力保持可用
    assert svc03.get('/api/catalog/products/search', params={'query': RUN}).status_code == 200
    assert svc03.get('/api/asset-governance/generated').status_code == 200


def test_10_offline_mock_marker_and_no_knowledge(env):
    """离线Mock交付显式标记；视频交付不创建知识文档，Mock内容不进知识快照。"""
    response = deliver(env['svc03'], TASK_ID, 1, env['sku']['sku_code'],
                       make_mp4(b'mock-clip'), analysis_mode='offline_mock')
    assert response.status_code == 200, response.text
    body = response.json()
    connection = db_connection()
    try:
        tags = scalar(connection, 'SELECT tags FROM media_assets WHERE id=%s', (body['asset_id'],))
        description = scalar(connection, 'SELECT description FROM media_assets WHERE id=%s', (body['asset_id'],))
        document_id = scalar(connection, 'SELECT document_id FROM generated_deliveries WHERE id=%s', (body['delivery_id'],))
    finally:
        connection.close()
    assert 'offline-mock' in tags and '离线Mock' in description
    assert document_id is None
    # 快照读取权属 knowledge.public（01客服身份），与 Stage 2 契约一致。
    snapshot = env['users']['s5-cs'].get('/api/commerce-flow/knowledge/snapshot')
    assert snapshot.status_code == 200
    assert TASK_ID not in json.dumps(snapshot.json(), ensure_ascii=False)


def test_11_review_gate_kept(env):
    """人工审核门禁不变：pending不可发布；批准后方可发布；服务身份全程无权介入。"""
    reviewer = env['users']['s5-reviewer']
    asset_id = env['delivery']['asset_id']
    assert reviewer.post(f'/api/asset-governance/assets/{asset_id}/publish').status_code in (400, 409, 422)
    assert reviewer.post(f'/api/asset-governance/assets/{asset_id}/review',
                         json={'decision': 'approved'}).status_code == 200
    assert reviewer.post(f'/api/asset-governance/assets/{asset_id}/publish').status_code == 200
    # 发布的是视频素材本身，不产生知识文档
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT document_id FROM generated_deliveries WHERE id=%s',
                      (env['delivery']['delivery_id'],)) is None
    finally:
        connection.close()


FAILURE_INJECTION_SCRIPT = r'''
# -*- coding: utf-8 -*-
"""失败注入：存储写入失败/审计落库失败时不得留下半成品素材或孤儿文件。"""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.environ['BACKEND_DIR'])
import psycopg2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.routers import auth, asset_governance

local_root = tempfile.mkdtemp(prefix='stage5-failure-')
os.environ['MATERIAL_STORAGE_PROVIDER'] = 'local'
os.environ['MATERIAL_LOCAL_ROOT'] = local_root
app = FastAPI()
app.include_router(auth.router)
app.include_router(asset_governance.router)
client = TestClient(app, raise_server_exceptions=False)
token = client.post('/api/auth/login', json={'username': 'svc-liveclip03',
                                             'password': os.environ['SVC03_PASSWORD']}).json()['access_token']
headers = {'Authorization': f'Bearer {token}'}
import struct
def mp4():
    ftyp = struct.pack('>I', 24) + b'ftypisom' + struct.pack('>I', 0) + b'isomiso2'
    payload = b'failure-injection'
    return ftyp + struct.pack('>I', 8 + len(payload)) + b'mdat' + payload

def post(task_id):
    return client.post('/api/asset-governance/clips',
                       data={'task_id': task_id, 'clip_index': '0', 'sku_code': os.environ['SKU_CODE'],
                             'analysis_mode': 'real'},
                       files={'file': ('clip.mp4', mp4(), 'video/mp4')}, headers=headers)

def counts(task_id):
    conn = psycopg2.connect(os.environ['TEST_DATABASE_URL'])
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT count(*) FROM generated_deliveries WHERE task_id=%s', (task_id,))
            deliveries = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM materials WHERE uploaded_by='svc-liveclip03' AND description LIKE %s",
                        ('%' + task_id + '%',))
            materials = cur.fetchone()[0]
        return deliveries, materials
    finally:
        conn.close()

results = {}
# 场景A：对象存储写入失败 → 500，且无任何素材/收据记录。
task_a = os.environ['RUN_PREFIX'] + '-fail-a'
original_upload = asset_governance.upload_object
def broken_upload(*args, **kwargs):
    raise RuntimeError('synthetic storage failure')
asset_governance.upload_object = broken_upload
resp = post(task_a)
asset_governance.upload_object = original_upload
assert resp.status_code == 500, resp.text
assert counts(task_a) == (0, 0), counts(task_a)
results['storage_failure_no_records'] = 'ok'

# 场景B：文件已写入但数据库事务失败 → 500 + 回滚 + 删除已写文件，无孤儿对象。
task_b = os.environ['RUN_PREFIX'] + '-fail-b'
original_audit = asset_governance.record_audit
def broken_audit(*args, **kwargs):
    raise RuntimeError('synthetic db failure')
asset_governance.record_audit = broken_audit
resp = post(task_b)
asset_governance.record_audit = original_audit
assert resp.status_code == 500, resp.text
assert counts(task_b) == (0, 0), counts(task_b)
leftover = list(Path(local_root).rglob('*.mp4'))
assert not leftover, leftover
results['db_failure_cleanup_no_orphan'] = 'ok'
print(json.dumps(results))
'''


def test_12_failure_injection(env):
    """进程内mini app注入存储/数据库失败：500、无半成品记录、无孤儿文件。"""
    backend_dir = str(ROOT / 'shared/ai-sale-suite/backend')
    test_db_url = 'postgresql://{user}:{password}@{host}:{port}/{name}'.format(
        user=CREDENTIALS['ECOMMERCE_DB_USER'], password=CREDENTIALS['ECOMMERCE_DB_PASSWORD'],
        host=CREDENTIALS['ECOMMERCE_DB_HOST'], port=CREDENTIALS['ECOMMERCE_DB_PORT'], name=DB_NAME)
    script_env = dict(os.environ, BACKEND_DIR=backend_dir, TEST_DATABASE_URL=test_db_url,
                      DATABASE_URL='postgresql+psycopg2://' + test_db_url.split('://', 1)[1],
                      AI_SALE_JWT_SECRET_KEY=CREDENTIALS['AI_SALE_JWT_SECRET_KEY'],
                      SVC03_PASSWORD=SVC03_PASSWORD, SKU_CODE=env['sku']['sku_code'],
                      RUN_PREFIX=f's5-{RUN}')
    process = subprocess.run([sys.executable, '-c', FAILURE_INJECTION_SCRIPT],
                             env=script_env, capture_output=True, text=True, timeout=120)
    assert process.returncode == 0, process.stderr[-2000:]
    results = json.loads(process.stdout.strip().splitlines()[-1])
    assert results == {'storage_failure_no_records': 'ok', 'db_failure_cleanup_no_orphan': 'ok'}


def _base03_available():
    try:
        return httpx.get(f'{BASE03}/api/health', timeout=3, trust_env=False).status_code == 200
    except httpx.HTTPError:
        return False


def test_13_03_backend_proxy(env):
    """03后端代理：权威元数据来自03任务库；SKU搜索/交付/幂等/404/422全链路。"""
    if not _base03_available():
        pytest.skip('03后端（8003）未启动，跳过代理集成测试')
    proxy = httpx.Client(base_url=BASE03, timeout=120, trust_env=False)
    tasks = proxy.get('/api/tasks').json()
    done = [task for task in tasks if task['status'] == 'done']
    if not done:
        proxy.close()
        pytest.skip('03库中没有已完成任务可供代理交付测试')
    task_id = done[0]['id']
    detail = proxy.get(f'/api/tasks/{task_id}').json()
    clips = detail.get('clips') or []
    if not clips:
        proxy.close()
        pytest.skip('已完成任务没有切片记录')
    clip_index = clips[0]['clip_index']

    # SKU搜索代理返回共享平台真实目录
    search = proxy.get('/api/delivery/skus', params={'query': RUN})
    assert search.status_code == 200, search.text
    assert any(item['sku'] == env['proxy_sku']['sku_code'] for item in search.json()['items'])
    assert proxy.get('/api/delivery/skus', params={'query': ''}).json()['items'] == []

    # 真实交付（元数据由03后端从任务库取权威值）
    content = make_mp4(b'proxy-clip-' + RUN.encode())
    response = proxy.post('/api/delivery/clips',
                          data={'task_id': task_id, 'clip_index': str(clip_index),
                                'sku_code': env['proxy_sku']['sku_code']},
                          files={'file': ('proxy.mp4', content, 'video/mp4')})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['created'] is True and body['task_id'] == task_id
    assert body['sku_code'] == env['proxy_sku']['sku_code']
    assert body['file_sha256'] == hashlib.sha256(content).hexdigest()
    # 幂等重放
    replay = proxy.post('/api/delivery/clips',
                        data={'task_id': task_id, 'clip_index': str(clip_index),
                              'sku_code': env['proxy_sku']['sku_code']},
                        files={'file': ('proxy.mp4', content, 'video/mp4')})
    assert replay.status_code == 200 and replay.json()['created'] is False
    # 异常边界
    assert proxy.post('/api/delivery/clips',
                      data={'task_id': 'not-a-uuid', 'clip_index': '0', 'sku_code': 'x'},
                      files={'file': ('x.mp4', content, 'video/mp4')}).status_code == 422
    assert proxy.post('/api/delivery/clips',
                      data={'task_id': str(uuid.uuid4()), 'clip_index': '0', 'sku_code': 'x'},
                      files={'file': ('x.mp4', content, 'video/mp4')}).status_code == 404
    assert proxy.post('/api/delivery/clips',
                      data={'task_id': task_id, 'clip_index': '999', 'sku_code': env['proxy_sku']['sku_code']},
                      files={'file': ('x.mp4', content, 'video/mp4')}).status_code == 404
    assert proxy.post('/api/delivery/clips',
                      data={'task_id': task_id, 'clip_index': str(clip_index), 'sku_code': 'S5-NO-SUCH'},
                      files={'file': ('x.mp4', content, 'video/mp4')}).status_code == 404
    if os.environ.get('INTERVIEW_ISOLATED') == '1':
        assert DB_NAME.startswith('ecommerce_ai_interview_')
        verify_clip_knowledge(env, body, content)
    proxy.close()


def verify_clip_knowledge(env, receipt, content):
    """05 文件可读，04 先阻断纯元数据，再发布经人工填写的合成知识。"""
    reader = env['users']['s5-cs']
    reviewer = env['users']['s5-reviewer']
    preview = reviewer.get(f"/api/materials/{receipt['material_id']}/preview")
    assert preview.status_code == 200
    download = reviewer.get(preview.json()['url'])
    assert download.status_code == 200 and download.content == content
    review_asset = f"/api/asset-governance/assets/{receipt['asset_id']}/review"
    assert reviewer.post(review_asset, json={'decision': 'approved'}).status_code == 200
    draft = reviewer.post(f"/api/asset-governance/generated/{receipt['delivery_id']}/submit-knowledge")
    assert draft.status_code == 200
    document = f"/api/commerce-flow/documents/{draft.json()['document_id']}"
    snapshot = '/api/commerce-flow/knowledge/snapshot'
    assert reviewer.post(document + '/publish').status_code == 409
    approval = {'decision': 'approved', 'reviewer': 's5-reviewer'}
    assert reviewer.post(document + '/review', json=approval).status_code == 422
    wording = '合成验收视频的外观展示覆盖零秒到三十秒，视频用于核对商品外观。'
    assert reviewer.post(document + '/review', json={**approval, 'cleaned_content': wording}).status_code == 200
    published = reviewer.post(document + '/publish')
    assert published.status_code == 200, published.text
    article = str(published.json()['knowledge_id'])
    response = reader.get(snapshot)
    assert response.status_code == 200 and response.json()['complete'] is True
    item, = [doc for doc in response.json()['documents'] if doc['id'] == article]
    assert item['content'] == wording and item['skus'] == [receipt['sku_code']]
    assert item['source'].startswith(f"delivery:{receipt['delivery_id']}:")

    code = """
import os
from pathlib import Path
from app.enterprise.application import Application
from app.enterprise.settings import Settings
app = Application(Settings(mode='integrated', runtime=Path(os.environ['INTERVIEW_CS_RUNTIME']),
    business_url=os.environ['STAGE1_API_BASE'], provider='mock', demo=False,
    allow_paid=False, allow_upload=False, embedding_provider='test-hash'))
principal = app.security.authenticate(os.environ['INTERVIEW_CS_TOKEN'])
result = app.knowledge(principal, '合成商品外观展示覆盖多久', document_id=os.environ['INTERVIEW_ARTICLE_ID'])
assert result['items'] and all(item['document_id'] == os.environ['INTERVIEW_ARTICLE_ID'] for item in result['items'])
assert any('三十秒' in item['content'] for item in result['items'])
"""
    cs_project = ROOT / '01-ai-customer-service/customer-service'
    proc = subprocess.run([str(cs_project / '.venv/bin/python'), '-B', '-c', code], cwd=cs_project,
                          env=dict(os.environ, INTERVIEW_ARTICLE_ID=article,
                                   INTERVIEW_CS_TOKEN=reader.headers['Authorization'].removeprefix('Bearer ')),
                          capture_output=True, timeout=45)
    assert proc.returncode == 0, '01 Integrated 本地检索验证失败'
    real_cases = os.environ.get('INTERVIEW_REAL_CHAT', '').split(',')
    for case in filter(None, real_cases):
        project = {'customer': cs_project, 'assessment': ROOT / 'shared/ai-sale-suite/backend',
                   'content': ROOT / '02-content-agent'}[case]
        real = subprocess.run(
            [str(project / '.venv/bin/python'), '-B',
             str(ROOT / 'scripts/interview_real_acceptance.py'), 'chat', '--case', case, '--authorized'],
            cwd=project, capture_output=True, text=True, timeout=80,
            env=dict(os.environ, INTERVIEW_ARTICLE_ID=article, INTERVIEW_CLIP_SKU=receipt['sku_code'],
                     INTERVIEW_PRODUCT_CODE=env['product']['product_code'], INTERVIEW_PRODUCT_ID=env['product']['id'],
                     INTERVIEW_SKU_ID=env['proxy_sku']['id'],
                     INTERVIEW_ADMIN_TOKEN=env['admin'].headers['Authorization'].removeprefix('Bearer '),
                     INTERVIEW_CS_TOKEN=reader.headers['Authorization'].removeprefix('Bearer ')),
        )
        summary = real.stdout.splitlines()
        (Path(os.environ['INTERVIEW_CS_RUNTIME']).parent / f'real-{case}-result.json').write_text(
            summary[-1] + '\n' if summary else '{}' )
    assert reviewer.post(document + '/withdraw').status_code == 200
    after = reader.get(snapshot).json()
    assert not any(doc['id'] == article for doc in after['documents'])
