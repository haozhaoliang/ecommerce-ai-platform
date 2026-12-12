# -*- coding: utf-8 -*-
"""Stage 9 验收：01会话候选 → 平台桥接 → 04待审/发布/撤回 → 01检索（真实HTTP+隔离PostgreSQL）。

链路：01 Integrated（8000，LLM_PROVIDER=mock、test-hash Embedding，0付费调用）
员工会话/工单/候选（POST /api/candidates，pending+trusted=False）
→ scripts/backflow_01_candidates.py 以员工身份拉取并交付共享暂存区
（POST /api/commerce-flow/documents，Idempotency-Key=cs01-candidate:{id}）
→ 04人工审核+发布门禁 → KnowledgeArticle(published+is_verified)
→ Stage2知识快照 → 01 /api/developer/rag 检索命中并可追溯 candidate 来源；
撤回后下一次检索立即不可见（01每次检索拉取权威快照，无TTL等待）。

01冻结源码零改动：不修改01任何文件；01候选状态保持pending（冻结契约），
01自带 /submit 仍返回503契约未就绪（本测试验证该冻结行为未被改变）。

前置：共享后端以 STAGE1_DB_NAME 隔离库启动（默认8004）；stage1-admin 已供给；
环境变量 STAGE1_ADMIN_PASSWORD（或 .runtime/runtime.env）；8000端口空闲。
运行：STAGE1_DB_NAME=ecommerce_ai_stage1 \
      shared/ai-sale-suite/backend/.venv/bin/python -m pytest tests/test_stage9_backflow.py -q
"""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('STAGE1_API_BASE', 'http://127.0.0.1:8004')
CS_BASE = os.environ.get('STAGE9_CS_BASE', 'http://127.0.0.1:8000')
ADMIN_USERNAME = os.environ.get('STAGE1_ADMIN_USERNAME', 'stage1-admin')
CREDENTIALS = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
ADMIN_PASSWORD = os.environ.get('STAGE1_ADMIN_PASSWORD', '') or CREDENTIALS.get('STAGE1_ADMIN_PASSWORD', '')
SYN_PASSWORD = 'stage9-synthetic-Passw0rd!'
RUN = uuid.uuid4().hex[:8]
MARKER = f'阶段九回流合成知识{RUN}'

SYNTHETIC_USERS = {
    's9-staff': (['customer_service', 'operator'], ['01', '02', '04', '05']),
    's9-reviewer': (['data_admin'], ['01', '04', '05', '06']),
    's9-engineer': (['ai_engineer'], ['01', '07']),
    's9-guest': ([], []),
}

pytestmark = pytest.mark.skipif(not ADMIN_PASSWORD, reason='需要隔离验收环境 STAGE1_ADMIN_PASSWORD')


def login(username, password, base=BASE):
    response = httpx.post(f'{base}/api/auth/login', json={'username': username, 'password': password},
                          timeout=15, trust_env=False)
    assert response.status_code == 200, response.text
    return response.json()['access_token']


def client_for(token, base=BASE):
    return httpx.Client(base_url=base, headers={'Authorization': f'Bearer {token}'},
                        timeout=60, trust_env=False)


def db_connection():
    psycopg2 = pytest.importorskip('psycopg2', reason='数据库断言需共享venv的psycopg2')
    return psycopg2.connect(host=CREDENTIALS['ECOMMERCE_DB_HOST'], port=int(CREDENTIALS['ECOMMERCE_DB_PORT']),
                            user=CREDENTIALS['ECOMMERCE_DB_USER'], password=CREDENTIALS['ECOMMERCE_DB_PASSWORD'],
                            dbname=os.environ.get('STAGE1_DB_NAME') or CREDENTIALS['ECOMMERCE_DB_NAME'])


def scalar(connection, query, params=()):
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()[0]


def run_bridge(candidate_id=None, username='s9-staff', password=SYN_PASSWORD):
    env = dict(os.environ, BACKFLOW_SHARED_BASE=BASE, BACKFLOW_CS_BASE=CS_BASE,
               BACKFLOW_USERNAME=username, BACKFLOW_PASSWORD=password)
    if candidate_id:
        env['BACKFLOW_CANDIDATE_ID'] = candidate_id
    process = subprocess.run([str(ROOT / 'shared/ai-sale-suite/backend/.venv/bin/python'),
                              str(ROOT / 'scripts/backflow_01_candidates.py')],
                             env=env, capture_output=True, text=True, timeout=120)
    return process


def cs_rag_query(token, query):
    response = httpx.post(f'{CS_BASE}/api/developer/rag', json={'query': query},
                          headers={'Authorization': f'Bearer {token}'}, timeout=60, trust_env=False)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope='module')
def env(tmp_path_factory):
    """供给合成用户与商品；启动隔离运行目录的01 Integrated（mock provider，0付费）。"""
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
    staff = users['s9-staff']
    product = staff.post('/api/catalog/products', json={
        'product_code': f's9-prod-{RUN}', 'name': f'阶段九回流合成商品{RUN}', 'brand': 'synthetic',
        'category': '合成演示 synthetic', 'description': f'stage9回流闭环合成商品{RUN}，仅用于本地验收'}).json()
    sku = staff.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S9-BF-{RUN}', 'name': f'合成商品标准装{RUN}',
        'attributes': {'purpose': 'stage9-backflow'}}).json()

    # 8000 必须空闲：不终止任何既有进程，冲突时响亮失败。
    try:
        httpx.get(f'{CS_BASE}/', timeout=2, trust_env=False)
        pytest.fail('8000端口已被占用：请先核实并停止既有01实例，本测试不终止外部进程')
    except httpx.HTTPError:
        pass
    runtime_dir = tmp_path_factory.mktemp('stage9-cs-runtime')
    cs_env = dict(os.environ, CS_MODE='integrated', LLM_PROVIDER='mock',
                  CS_EMBEDDING_PROVIDER='test-hash', BUSINESS_API_BASE_URL=BASE,
                  CS_RUNTIME_DIR=str(runtime_dir), CS_DEMO_IDENTITIES='0',
                  CS_ALLOW_PAID_API='0', CS_ALLOW_LANGSMITH_UPLOAD='0')
    cs_process = subprocess.Popen([str(ROOT / '01-ai-customer-service/customer-service/.venv/bin/python'),
                                   str(ROOT / '01-ai-customer-service/customer-service/run.py')],
                                  cwd=str(ROOT / '01-ai-customer-service/customer-service'),
                                  env=cs_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 45
    while time.time() < deadline:
        try:
            ready = httpx.get(f'{CS_BASE}/api/candidates', timeout=2, trust_env=False)
            if ready.status_code == 401:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    else:
        cs_process.terminate()
        pytest.fail('01 Integrated 未能在45秒内启动')
    yield {'admin': admin, 'users': users, 'product': product, 'sku': sku,
           'cs_process': cs_process, 'runtime_dir': runtime_dir}
    cs_process.terminate()
    try:
        cs_process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        cs_process.kill()
    for client in [admin, *users.values()]:
        client.close()


def create_candidate(env, content, product_code=None, with_ticket=True):
    """员工在01中：会话→（mock对话）→工单→候选，全部走01真实HTTP接口。"""
    staff = env['users']['s9-staff']
    token = login('s9-staff', SYN_PASSWORD, base=CS_BASE)
    headers = {'Authorization': f'Bearer {token}'}
    session = httpx.post(f'{CS_BASE}/api/sessions', json={'title': f'stage9会话{RUN}'},
                         headers=headers, timeout=30, trust_env=False)
    assert session.status_code == 200, session.text
    sid = session.json()['id']
    task = httpx.post(f'{CS_BASE}/api/tasks', json={'session': sid, 'message': '请记录客户确认的冲泡水温建议。',
                                                   'mode': 'hybrid_auto'},
                      headers=headers, timeout=30, trust_env=False)
    assert task.status_code == 200, task.text
    tid = task.json()['id']
    deadline = time.time() + 60
    while time.time() < deadline:
        detail = httpx.get(f'{CS_BASE}/api/sessions/{sid}', headers=headers, timeout=30, trust_env=False).json()
        row = next(t for t in detail['tasks'] if t['id'] == tid)
        if row['data'].get('status') in {'completed', 'failed'}:
            break
        time.sleep(0.5)
    assert row['data'].get('status') == 'completed', row['data']
    ticket_id = None
    if with_ticket:
        ticket = httpx.post(f'{CS_BASE}/api/tickets', json={'summary': f'stage9客户确认记录{RUN}（会话{sid}）'},
                            headers=headers, timeout=30, trust_env=False)
        assert ticket.status_code == 200, ticket.text
        ticket_id = ticket.json()['id']
    body = {'title': f'{MARKER}标题', 'content': content,
            'product_code': product_code or env['product']['product_code']}
    if ticket_id:
        body['source_ticket'] = ticket_id
    candidate = httpx.post(f'{CS_BASE}/api/candidates', json=body, headers=headers, timeout=30, trust_env=False)
    assert candidate.status_code == 200, candidate.text
    row = candidate.json()
    assert row['data']['status'] == 'pending' and row['data']['trusted'] is False
    return {'id': row['id'], 'session_id': sid, 'ticket_id': ticket_id, 'token': token}


def test_documents_auth_and_idempotency(env):
    payload = {'product_code': env['product']['product_code'], 'title': f's9直接导入{RUN}',
               'content': f'{MARKER}直接导入幂等验证内容。', 'source_type': 'synthetic'}
    assert httpx.post(f'{BASE}/api/commerce-flow/documents', json=payload, timeout=15, trust_env=False).status_code == 401
    assert env['users']['s9-guest'].post('/api/commerce-flow/documents', json=payload).status_code == 403
    key = f's9-direct-{RUN}'
    first = env['users']['s9-staff'].post('/api/commerce-flow/documents', json=payload,
                                          headers={'Idempotency-Key': key})
    assert first.status_code == 200 and first.json()['created'] is True
    second = env['users']['s9-staff'].post('/api/commerce-flow/documents', json=payload,
                                           headers={'Idempotency-Key': key})
    assert second.status_code == 200 and second.json()['created'] is False
    assert second.json()['id'] == first.json()['id']
    connection = db_connection()
    assert scalar(connection, 'SELECT count(*) FROM knowledge_documents WHERE dedup_key=%s', (key,)) == 1
    connection.close()


def test_01_session_candidate_and_bridge(env):
    content = f'{MARKER}：蜜桃冷泡建议水温八十度，冷藏四小时风味更佳。'
    candidate = create_candidate(env, content)
    env['candidate'] = candidate
    env['content'] = content
    before = httpx.get(f'{CS_BASE}/api/candidates', headers={'Authorization': f"Bearer {candidate['token']}"},
                       timeout=30, trust_env=False).json()
    process = run_bridge()
    assert process.returncode == 0, process.stderr[-800:]
    summary = json.loads(process.stdout.splitlines()[-1])
    assert summary['created'] == 1 and summary['errors'] == 0, summary
    result = next(r for r in summary['results'] if r['candidate_id'] == candidate['id'])
    env['document_id'] = result['document_id']
    assert result['status'] == 'pending'
    listing = env['users']['s9-reviewer'].get('/api/commerce-flow/documents', params={'status': 'pending'}).json()
    document = next(d for d in listing['documents'] if d['id'] == result['document_id'])
    assert document['source_type'] == '01-candidate'
    assert f"candidate:{candidate['id']}" in document['source_ref']
    assert f"ticket:{candidate['ticket_id']}" in document['source_ref']
    assert document['product_code'] == env['product']['product_code']
    # 01侧零写入：候选列表逐字节一致，状态仍为pending。
    after = httpx.get(f'{CS_BASE}/api/candidates', headers={'Authorization': f"Bearer {candidate['token']}"},
                      timeout=30, trust_env=False).json()
    assert after == before
    # 冻结行为未变：01自带submit仍返回503契约未就绪。
    submit = httpx.post(f"{CS_BASE}/api/candidates/{candidate['id']}/submit",
                        headers={'Authorization': f"Bearer {candidate['token']}"}, timeout=30, trust_env=False)
    assert submit.status_code == 503 and 'shared_candidate_submission_contract_pending' in submit.text


def test_bridge_rerun_idempotent(env):
    connection = db_connection()
    count_before = scalar(connection, 'SELECT count(*) FROM knowledge_documents')
    process = run_bridge()
    assert process.returncode == 0, process.stderr[-800:]
    summary = json.loads(process.stdout.splitlines()[-1])
    assert summary['created'] == 0 and summary['duplicates'] >= 1 and summary['errors'] == 0
    assert scalar(connection, 'SELECT count(*) FROM knowledge_documents') == count_before
    connection.close()


def test_pending_invisible_to_01(env):
    engineer_token = login('s9-engineer', SYN_PASSWORD, base=CS_BASE)
    env['engineer_token'] = engineer_token
    snapshot = env['users']['s9-engineer'].get('/api/commerce-flow/knowledge/snapshot').json()
    assert snapshot['complete'] is True
    assert all(MARKER not in d['content'] for d in snapshot['documents'])
    result = cs_rag_query(engineer_token, '蜜桃冷泡 水温 八十度')
    assert all(MARKER not in item['content'] for item in result['items'])


def test_review_publish_and_01_retrieval(env):
    reviewer = env['users']['s9-reviewer']
    document_id = env['document_id']
    approved = reviewer.post(f'/api/commerce-flow/documents/{document_id}/review',
                             json={'decision': 'approved', 'reviewer': 's9-reviewer'})
    assert approved.status_code == 200, approved.text
    published = reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish')
    assert published.status_code == 200, published.text
    knowledge_id = published.json()['knowledge_id']
    env['knowledge_id'] = knowledge_id
    snapshot = env['users']['s9-engineer'].get('/api/commerce-flow/knowledge/snapshot').json()
    document = next(d for d in snapshot['documents'] if d['id'] == str(knowledge_id))
    assert document['source'].startswith(f"candidate:{env['candidate']['id']}")
    assert document['verified'] is True and document['status'] == 'published'
    result = cs_rag_query(env['engineer_token'], '蜜桃冷泡 水温 八十度')
    hit = next(item for item in result['items'] if item['document_id'] == str(knowledge_id))
    assert hit['citation'].startswith(f'{knowledge_id}@')
    assert MARKER in hit['content'] and '八十度' in hit['content']


def test_withdraw_immediate_and_re_review(env):
    reviewer = env['users']['s9-reviewer']
    document_id = env['document_id']
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/withdraw').status_code == 200
    # 01每次检索拉取权威快照：撤回后无需等待任何TTL，下一次检索立即不可见。
    result = cs_rag_query(env['engineer_token'], '蜜桃冷泡 水温 八十度')
    assert all(item['document_id'] != str(env['knowledge_id']) for item in result['items'])
    snapshot = env['users']['s9-engineer'].get('/api/commerce-flow/knowledge/snapshot').json()
    assert all(d['id'] != str(env['knowledge_id']) for d in snapshot['documents'])
    # 重新审核通过后可再次发布（恢复演示状态），新知识id可追溯同一候选。
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/review',
                         json={'decision': 'approved', 'reviewer': 's9-reviewer'}).status_code == 200
    republished = reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish')
    assert republished.status_code == 200, republished.text
    env['knowledge_id'] = republished.json()['knowledge_id']
    result = cs_rag_query(env['engineer_token'], '蜜桃冷泡 水温 八十度')
    assert any(item['document_id'] == str(env['knowledge_id']) for item in result['items'])


def test_rejected_candidate_never_visible(env):
    content = f'{MARKER}拒绝路径：未经证实的冲泡说法，仅供拒绝测试。'
    candidate = create_candidate(env, content, with_ticket=False)
    process = run_bridge(candidate_id=candidate['id'])
    assert process.returncode == 0, process.stderr[-800:]
    summary = json.loads(process.stdout.splitlines()[-1])
    result = next(r for r in summary['results'] if r['candidate_id'] == candidate['id'])
    document_id = result['document_id']
    reviewer = env['users']['s9-reviewer']
    assert reviewer.post(f'/api/commerce-flow/documents/{document_id}/review',
                         json={'decision': 'rejected', 'reviewer': 's9-reviewer'}).status_code == 200
    forbidden = reviewer.post(f'/api/commerce-flow/documents/{document_id}/publish')
    assert forbidden.status_code in {400, 409}
    snapshot = env['users']['s9-engineer'].get('/api/commerce-flow/knowledge/snapshot').json()
    assert all('拒绝路径' not in d['content'] for d in snapshot['documents'])
    result = cs_rag_query(env['engineer_token'], '未经证实 冲泡说法')
    assert all('拒绝路径' not in item['content'] for item in result['items'])


def test_invalid_product_no_partial(env):
    candidate = create_candidate(env, f'{MARKER}无效商品候选，不应产生任何暂存记录。',
                                 product_code=f's9-nonexistent-{RUN}', with_ticket=False)
    connection = db_connection()
    count_before = scalar(connection, 'SELECT count(*) FROM knowledge_documents')
    process = run_bridge(candidate_id=candidate['id'])
    assert process.returncode == 1
    summary = json.loads(process.stdout.splitlines()[-1])
    assert summary['errors'] == 1 and summary['created'] == 0
    assert summary['results'][0]['error'] == 404
    assert scalar(connection, 'SELECT count(*) FROM knowledge_documents') == count_before
    connection.close()


def test_role_boundaries(env):
    # data_admin 有01系统授权但无角色映射：01冻结契约返回403 shared_role_missing。
    response = httpx.get(f'{CS_BASE}/api/candidates',
                         headers={'Authorization': f"Bearer {login('s9-reviewer', SYN_PASSWORD)}"},
                         timeout=30, trust_env=False)
    assert response.status_code == 403 and 'shared_role_missing' in response.text
    # developer 无 knowledge.candidate：创建候选必须403。
    engineer_token = login('s9-engineer', SYN_PASSWORD, base=CS_BASE)
    response = httpx.post(f'{CS_BASE}/api/candidates',
                          json={'title': 'x', 'content': 'y' * 20, 'product_code': env['product']['product_code']},
                          headers={'Authorization': f'Bearer {engineer_token}'}, timeout=30, trust_env=False)
    assert response.status_code == 403
    # 员工无 knowledge.review：审核必须403。
    assert env['users']['s9-staff'].post(f"/api/commerce-flow/documents/{env['document_id']}/review",
                                         json={'decision': 'approved', 'reviewer': 's9-staff'}).status_code == 403
    # 无01系统授权的用户登录01：冻结契约fail-closed返回503 shared_identity_contract_missing，
    # 不放宽为可用身份，也不修改01源码。
    response = httpx.post(f'{CS_BASE}/api/auth/login', json={'username': 's9-guest', 'password': SYN_PASSWORD},
                          timeout=30, trust_env=False)
    assert response.status_code == 503 and 'shared_identity_contract_missing' in response.text


def test_bridge_no_extra_writes(env):
    connection = db_connection()
    tables = ('products', 'skus', 'media_assets', 'generated_deliveries', 'conversation_events', 'knowledge_articles')
    before = {t: scalar(connection, f'SELECT count(*) FROM {t}') for t in tables}
    # 按有效候选过滤：先前测试故意留下的无效商品候选应持续报错，不属于本断言范围。
    process = run_bridge(candidate_id=env['candidate']['id'])
    assert process.returncode == 0, process.stderr[-800:]
    summary = json.loads(process.stdout.splitlines()[-1])
    assert summary['created'] == 0 and summary['duplicates'] == 1 and summary['errors'] == 0
    after = {t: scalar(connection, f'SELECT count(*) FROM {t}') for t in tables}
    assert before == after
    connection.close()
