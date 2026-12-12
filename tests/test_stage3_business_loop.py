# -*- coding: utf-8 -*-
"""Stage 3 验收：02→05→04→01 首条真实业务数据闭环（真实HTTP+隔离PostgreSQL）。

链路：02既有LangGraph工作流（离线Mock Provider，不调用真实LLM/图片API）
→ svc-content02服务身份交付05素材中心（幂等收据）→ 素材人工审批
→ 提交04知识暂存（knowledge_documents）→ 人工审核+发布门禁
→ KnowledgeArticle(published+is_verified) → Stage2知识快照 → 01冻结Adapter检索。

前置：共享后端以 STAGE1_DB_NAME 隔离库启动（默认8004）；stage1-admin 已供给；
环境变量 STAGE1_ADMIN_PASSWORD、SERVICE_CONTENT02_PASSWORD（或 .runtime/runtime.env）。
运行：STAGE1_DB_NAME=ecommerce_ai_stage1 pytest tests/test_stage3_business_loop.py -q
01冻结Adapter契约测试需01自带venv（PyJWT/faiss），共享venv自动跳过。
"""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('STAGE1_API_BASE', 'http://127.0.0.1:8004')
ADMIN_USERNAME = os.environ.get('STAGE1_ADMIN_USERNAME', 'stage1-admin')
CREDENTIALS = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
ADMIN_PASSWORD = os.environ.get('STAGE1_ADMIN_PASSWORD', '') or CREDENTIALS.get('STAGE1_ADMIN_PASSWORD', '')
SVC_PASSWORD = os.environ.get('SERVICE_CONTENT02_PASSWORD', '') or CREDENTIALS.get('SERVICE_CONTENT02_PASSWORD', '')
SYN_PASSWORD = 'stage3-synthetic-Passw0rd!'
RUN = uuid.uuid4().hex[:8]

SYNTHETIC_USERS = {
    's3-operator': (['operator'], ['02', '04', '05']),
    's3-reviewer': (['reviewer'], ['04', '05', '06']),
    's3-cs': (['customer_service'], ['01']),
    's3-guest': ([], []),
}

pytestmark = pytest.mark.skipif(not ADMIN_PASSWORD or not SVC_PASSWORD,
                                reason='需要隔离验收环境 STAGE1_ADMIN_PASSWORD / SERVICE_CONTENT02_PASSWORD')


def login(username, password):
    response = httpx.post(f'{BASE}/api/auth/login', json={'username': username, 'password': password},
                          timeout=15, trust_env=False)
    assert response.status_code == 200, response.text
    return response.json()['access_token']


def client_for(token):
    return httpx.Client(base_url=BASE, headers={'Authorization': f'Bearer {token}'},
                        timeout=30, trust_env=False)


def db_connection():
    psycopg2 = pytest.importorskip('psycopg2', reason='数据库断言需共享venv的psycopg2')
    return psycopg2.connect(host=CREDENTIALS['ECOMMERCE_DB_HOST'], port=int(CREDENTIALS['ECOMMERCE_DB_PORT']),
                            user=CREDENTIALS['ECOMMERCE_DB_USER'], password=CREDENTIALS['ECOMMERCE_DB_PASSWORD'],
                            dbname=os.environ.get('STAGE1_DB_NAME') or CREDENTIALS['ECOMMERCE_DB_NAME'])


def scalar(connection, query, params=()):
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()[0]


@pytest.fixture(scope='module')
def env():
    """供给合成用户与商品；运行02真实工作流离线交付，产生待审素材。"""
    admin = client_for(login(ADMIN_USERNAME, ADMIN_PASSWORD))
    users = {}
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        httpx.post(f'{BASE}/api/auth/register', json={'username': username, 'password': SYN_PASSWORD},
                   timeout=15, trust_env=False)
        users[username] = client_for(login(username, SYN_PASSWORD))
    rows = admin.get('/api/rbac/users').json()
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        user_id = next(row['id'] for row in rows if row['username'] == username)
        if roles:
            assert admin.post(f'/api/rbac/users/{user_id}/roles', json={'roles': roles}).status_code == 200
        if systems:
            assert admin.post(f'/api/rbac/users/{user_id}/systems', json={'systems': systems}).status_code == 200
    svc = client_for(login('svc-content02', SVC_PASSWORD))
    operator, reviewer = users['s3-operator'], users['s3-reviewer']
    product = operator.post('/api/catalog/products', json={
        'product_code': f's3-prod-{RUN}', 'name': f'合成商品使用指南商品{RUN}', 'brand': 'synthetic',
        'category': '合成演示 synthetic', 'description': f'stage3闭环合成商品{RUN}，仅用于本地验收'}).json()
    sku = operator.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S3-LOOP-{RUN}', 'name': f'合成商品标准装{RUN}',
        'attributes': {'purpose': 'stage3-loop'}}).json()

    # 02既有离线验收脚本：真实LangGraph工作流 + 离线Provider替身 + 真实HTTP交付。
    delivery_env = dict(os.environ, ASSET_CENTER_BASE_URL=BASE,
                        IMAGE_API_KEY='offline-fixture-not-a-secret',
                        ASSET_CENTER_USERNAME='svc-content02', ASSET_CENTER_PASSWORD=SVC_PASSWORD)
    process = subprocess.run([str(ROOT / '02-content-agent/.venv/bin/python'),
                              str(ROOT / '02-content-agent/scripts/offline_delivery_check.py'),
                              product['id'], sku['id']],
                             env=delivery_env, capture_output=True, text=True, timeout=120)
    assert process.returncode == 0, process.stderr[-1500:]
    delivery = json.loads(process.stdout.splitlines()[-1])
    yield {'admin': admin, 'users': users, 'svc': svc, 'product': product, 'sku': sku,
           'delivery': delivery}
    for client in [admin, svc, *users.values()]:
        client.close()


def test_02_delivery_receipt_and_assets(env):
    """02交付成功：收据+2素材落库，SKU关联正确，来源可追溯，初始待审。"""
    delivery_id = env['delivery']['delivery_id']
    reviewer = env['users']['s3-reviewer']
    entries = reviewer.get('/api/asset-governance/generated').json()
    entry = next(item for item in entries if item['delivery']['id'] == delivery_id)
    assert entry['sku_code'] == env['sku']['sku_code']
    assert entry['product_code'] == env['product']['product_code']
    assert entry['delivery']['sku_id'] == env['sku']['id']
    assert entry['delivery']['product_id'] == env['product']['id']
    assets = entry['assets']
    assert len(assets) == 2
    assert {a['asset_type'] for a in assets} == {'text', 'image'}
    for asset in assets:
        assert asset['source'] == f'delivery:{delivery_id}'
        assert asset['review_status'] == 'pending' and asset['publish_status'] == 'draft'
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT COUNT(*) FROM media_assets WHERE source=%s', (f'delivery:{delivery_id}',)) == 2
        assert scalar(connection, 'SELECT sku_id FROM generated_deliveries WHERE id=%s', (delivery_id,)) == env['sku']['id']
    finally:
        connection.close()


def test_delivery_idempotent_and_conflict(env):
    """重复交付幂等：同任务/SKU/版本返回同收据；同版本改内容409；SKU错配422。"""
    delivery = env['delivery']
    payload = {'task_id': delivery['task_id'], 'product_id': env['product']['id'],
               'sku_id': env['sku']['id'], 'version': 1, 'title': '合成商品使用指南',
               'content': '这是合成商品的原创运营文案，仅用于本地交付验收，不包含实时价格及库存。',
               'image_urls': ['http://127.0.0.1:8002/static/synthetic-fixtures/product.svg']}
    replay = env['svc'].post('/api/asset-governance/generated', json=payload)
    assert replay.status_code == 200 and replay.json()['id'] == delivery['delivery_id']
    conflict = env['svc'].post('/api/asset-governance/generated', json={**payload, 'content': payload['content'] + '篡改'})
    assert conflict.status_code == 409
    mismatch = env['svc'].post('/api/asset-governance/generated',
                               json={**payload, 'task_id': delivery['task_id'] + '-x', 'product_id': str(uuid.uuid4())})
    assert mismatch.status_code == 422
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT COUNT(*) FROM media_assets WHERE source=%s',
                      (f"delivery:{delivery['delivery_id']}",)) == 2  # 幂等无新增素材
    finally:
        connection.close()


def test_submit_gate_and_idempotent(env):
    """未审素材禁止提交04；全部批准后提交成功；重复提交返回同一资料不重复。"""
    delivery_id = env['delivery']['delivery_id']
    reviewer = env['users']['s3-reviewer']
    endpoint = f'/api/asset-governance/generated/{delivery_id}/submit-knowledge'
    assert reviewer.post(endpoint).status_code == 409  # 素材尚未批准
    entries = reviewer.get('/api/asset-governance/generated').json()
    assets = next(item for item in entries if item['delivery']['id'] == delivery_id)['assets']
    for asset in assets:
        assert reviewer.post(f"/api/asset-governance/assets/{asset['id']}/review",
                             json={'decision': 'approved'}).status_code == 200
    submitted = reviewer.post(endpoint)
    assert submitted.status_code == 200, submitted.text
    document_id = submitted.json()['document_id']
    assert submitted.json()['created'] is True
    again = reviewer.post(endpoint)
    assert again.status_code == 200 and again.json()['created'] is False
    assert again.json()['document_id'] == document_id
    env['document_id'] = document_id
    connection = db_connection()
    try:
        assert scalar(connection, 'SELECT COUNT(*) FROM knowledge_documents WHERE id=%s', (document_id,)) == 1
        assert scalar(connection, "SELECT source_ref FROM knowledge_documents WHERE id=%s", (document_id,)) == \
            f"delivery:{delivery_id}:task:{env['delivery']['task_id']}:v1"
    finally:
        connection.close()


def test_documents_list_permissions(env):
    """04列表接口：未认证401、guest/服务身份403、导入者与复核者200且过滤正确。"""
    with httpx.Client(base_url=BASE, timeout=15, trust_env=False) as anonymous:
        assert anonymous.get('/api/commerce-flow/documents').status_code == 401
    assert env['users']['s3-guest'].get('/api/commerce-flow/documents').status_code == 403
    assert env['svc'].get('/api/commerce-flow/documents').status_code == 403
    for username in ('s3-operator', 's3-reviewer'):
        response = env['users'][username].get('/api/commerce-flow/documents', params={'status': 'pending'})
        assert response.status_code == 200, response.text
        doc = next(d for d in response.json()['documents'] if d['id'] == env['document_id'])
        assert doc['sku_code'] == env['sku']['sku_code']
        assert doc['product_code'] == env['product']['product_code']
        assert doc['source_type'] == 'content-agent'
        assert doc['reviewed_by'] is None  # 尚未审核
    assert env['users']['s3-reviewer'].get('/api/commerce-flow/documents',
                                           params={'status': 'bogus'}).status_code == 422


def test_review_publish_and_traceability(env):
    """人工审核留痕→发布门禁→文章published+verified→来源/SKU可追溯→无重复。"""
    document_id = env['document_id']
    reviewer = env['users']['s3-reviewer']
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish').status_code == 409  # pending禁发布
    reviewed = reviewer.post(f'/api/commerce-flow/documents/{document_id}/review',
                             json={'decision': 'approved', 'reviewer': 's3-reviewer'})
    assert reviewed.status_code == 200
    listed = reviewer.get('/api/commerce-flow/documents', params={'status': 'approved'}).json()
    doc = next(d for d in listed['documents'] if d['id'] == document_id)
    assert doc['reviewed_by'] == 's3-reviewer' and doc['reviewed_at']
    published = reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish')
    assert published.status_code == 200, published.text
    knowledge_id = published.json()['knowledge_id']
    env['knowledge_id'] = knowledge_id
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish').status_code == 409  # 重复发布拒绝
    connection = db_connection()
    try:
        row = connection.cursor()
        row.execute('SELECT status, is_verified, source_ref, sku_id, product_id FROM knowledge_articles WHERE id=%s',
                    (knowledge_id,))
        status, verified, source_ref, sku_id, product_id = row.fetchone()
        assert status == 'published' and verified is True
        assert source_ref == f"delivery:{env['delivery']['delivery_id']}:task:{env['delivery']['task_id']}:v1"
        assert sku_id == env['sku']['id'] and product_id == env['product']['id']
        assert scalar(connection, 'SELECT COUNT(*) FROM knowledge_articles WHERE source_ref=%s', (source_ref,)) == 1
        assert scalar(connection, 'SELECT published_knowledge_id FROM knowledge_documents WHERE id=%s',
                      (document_id,)) == knowledge_id
    finally:
        connection.close()


def test_snapshot_contains_only_trusted(env):
    """快照只含已发布已验证知识；待审核/拒绝排除；契约与确定性保持Stage2语义。"""
    cs = env['users']['s3-cs']
    operator, reviewer = env['users']['s3-operator'], env['users']['s3-reviewer']
    # 追加待审核与拒绝资料（真实导入接口，非Mock）。
    def import_doc(title, content):
        response = operator.post('/api/commerce-flow/documents', json={
            'product_code': env['product']['product_code'], 'sku_code': env['sku']['sku_code'],
            'title': title, 'content': content, 'source_type': 'synthetic',
            'source_ref': f'synthetic://stage3-{RUN}'})
        assert response.status_code == 200, response.text
        return response.json()['id']
    pending_id = import_doc(f's3待审核{RUN}', f'stage3待审核内容{RUN}：不得进入可信知识快照。')
    rejected_id = import_doc(f's3拒绝{RUN}', f'stage3拒绝内容{RUN}：审核不通过，禁止发布。')
    assert reviewer.post(f'/api/commerce-flow/documents/{rejected_id}/review',
                         json={'decision': 'rejected', 'reviewer': 's3-reviewer'}).status_code == 200
    assert reviewer.post(f'/api/commerce-flow/documents/{rejected_id}/publish').status_code == 409
    data = cs.get('/api/commerce-flow/knowledge/snapshot').json()
    assert data['complete'] is True
    doc = next(d for d in data['documents'] if d['id'] == str(env['knowledge_id']))
    assert doc['status'] == 'published' and doc['verified'] is True
    assert doc['skus'] == [env['sku']['sku_code']]
    assert doc['source'] == f"delivery:{env['delivery']['delivery_id']}:task:{env['delivery']['task_id']}:v1"
    titles = [d['title'] for d in data['documents']]
    assert f's3待审核{RUN}' not in titles and f's3拒绝{RUN}' not in titles
    assert cs.get('/api/commerce-flow/knowledge/snapshot').json() == data  # 确定性
    env['pending_id'], env['rejected_id'] = pending_id, rejected_id


def test_service_identity_least_privilege(env):
    """svc-content02只能交付：审核/提交/发布/读取治理数据一律403。"""
    svc = env['svc']
    document_id = env['document_id']
    assert svc.post(f'/api/commerce-flow/documents/{document_id}/review',
                    json={'decision': 'approved', 'reviewer': 'svc'}).status_code == 403
    assert svc.post(f'/api/commerce-flow/documents/{document_id}/publish').status_code == 403
    assert svc.post(f'/api/asset-governance/generated/{document_id}/submit-knowledge').status_code in (403, 404)
    assert svc.get('/api/asset-governance/generated').status_code == 403
    entries = env['users']['s3-reviewer'].get('/api/asset-governance/generated').json()
    asset_id = next(item for item in entries if item['delivery']['id'] == env['delivery']['delivery_id'])['assets'][0]['id']
    assert svc.post(f'/api/asset-governance/assets/{asset_id}/review', json={'decision': 'approved'}).status_code == 403


def test_withdraw_removes_from_snapshot(env):
    """撤回立即取消可信标记：快照排除，文章withdrawn+unverified，无半发布状态。"""
    reviewer, cs = env['users']['s3-reviewer'], env['users']['s3-cs']
    document_id = env['document_id']
    old_knowledge_id = env['knowledge_id']
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/withdraw').status_code == 200
    data = cs.get('/api/commerce-flow/knowledge/snapshot').json()
    assert str(old_knowledge_id) not in [d['id'] for d in data['documents']]
    # 重新审核→重新发布：同一资料复用，不产生重复文章。
    # HTTP流程先行完成，数据库断言置后：01 venv缺psycopg2时仅跳过DB核验，不中断业务状态。
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/review',
                         json={'decision': 'approved', 'reviewer': 's3-reviewer'}).status_code == 200
    republished = reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish')
    assert republished.status_code == 200, republished.text
    env['knowledge_id'] = republished.json()['knowledge_id']
    data = cs.get('/api/commerce-flow/knowledge/snapshot').json()
    assert str(env['knowledge_id']) in [d['id'] for d in data['documents']]
    connection = db_connection()
    try:
        row = connection.cursor()
        row.execute('SELECT status, is_verified FROM knowledge_articles WHERE id=%s', (old_knowledge_id,))
        status, verified = row.fetchone()
        assert status == 'withdrawn' and verified is False
        assert scalar(connection, 'SELECT COUNT(*) FROM knowledge_articles WHERE source_ref=%s',
                      (f"delivery:{env['delivery']['delivery_id']}:task:{env['delivery']['task_id']}:v1",)) == 2
        # 撤回旧文章保持withdrawn，新文章published：快照只含新id。
        assert scalar(connection, "SELECT COUNT(*) FROM knowledge_articles WHERE source_ref=%s AND status='published'",
                      (f"delivery:{env['delivery']['delivery_id']}:task:{env['delivery']['task_id']}:v1",)) == 1
    finally:
        connection.close()


def test_list_readonly_no_writes(env):
    """新增列表接口只读：批量读取前后业务表与审计表行数一致。"""
    connection = db_connection()
    tables = ('knowledge_documents', 'media_assets', 'generated_deliveries', 'knowledge_articles', 'rbac_audit_logs')

    def counts():
        return {table: scalar(connection, f'SELECT COUNT(*) FROM {table}') for table in tables}

    try:
        before = counts()
        reviewer = env['users']['s3-reviewer']
        for status in ('all', 'pending', 'approved', 'rejected', 'published', 'withdrawn'):
            params = {} if status == 'all' else {'status': status}
            assert reviewer.get('/api/commerce-flow/documents', params=params).status_code == 200
        reviewer.get('/api/asset-governance/generated')
        env['users']['s3-guest'].get('/api/commerce-flow/documents')  # 403路径
        assert counts() == before
    finally:
        connection.close()


def test_01_frozen_adapter_retrieves_new_knowledge(env, tmp_path):
    """01冻结Adapter真实HTTP获取快照并检索到闭环新知识，引用含来源追溯。

    需01自带venv（PyJWT/faiss）；共享venv自动跳过。不修改01任何文件。
    """
    pytest.importorskip('jwt', reason='01契约测试需01自带venv的PyJWT')
    pytest.importorskip('faiss', reason='01契约测试需01自带venv的faiss')
    sys.path.insert(0, str(ROOT / '01-ai-customer-service/customer-service'))
    try:
        from app.enterprise.commerce import IntegratedCommerce
        from app.enterprise.rag import RAG, HashEmbedding
    finally:
        sys.path.pop(0)
    token = login('s3-cs', SYN_PASSWORD)
    settings = SimpleNamespace(business_url=BASE, live_ttl=60, timeout=10)
    commerce = IntegratedCommerce(settings, token)
    data = commerce.request('/api/commerce-flow/knowledge/snapshot')
    assert data['complete'] is True
    assert str(env['knowledge_id']) in [d['id'] for d in data['documents']]
    rag = RAG(tmp_path / 'index', HashEmbedding())
    manifest = rag.build(data['documents'])
    assert manifest['count'] > 0
    found = rag.search('合成商品 运营文案', 'employee')
    hit = next(item for item in found['items'] if item['document_id'] == str(env['knowledge_id']))
    assert hit['citation'].startswith(f"{env['knowledge_id']}@")
    doc = next(d for d in data['documents'] if d['id'] == str(env['knowledge_id']))
    assert doc['source'].startswith('delivery:')  # 引用可追溯到02交付收据
