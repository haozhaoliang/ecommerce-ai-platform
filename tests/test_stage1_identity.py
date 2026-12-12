# -*- coding: utf-8 -*-
"""Stage 1 统一身份与权限贯通验收：真实HTTP权限矩阵、归属、幂等与01冻结契约。

前置条件（隔离合成环境，不触碰真实业务数据）：
- 共享后端以 STAGE1_DB_NAME 指定的隔离库启动（默认端口8004）；
- scripts/provision_service_identity.py 已供给 stage1-admin 与 svc-content02；
- 环境变量 STAGE1_ADMIN_PASSWORD 提供验收管理员密码（不入库）。

运行：STAGE1_ADMIN_PASSWORD=... pytest tests/test_stage1_identity.py -q
说明：全部断言走真实HTTP；01契约测试只读import冻结源码，不修改01。
"""
import json
import os
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get('STAGE1_API_BASE', 'http://127.0.0.1:8004')
ADMIN_USERNAME = os.environ.get('STAGE1_ADMIN_USERNAME', 'stage1-admin')
ADMIN_PASSWORD = os.environ.get('STAGE1_ADMIN_PASSWORD', '')
SYN_PASSWORD = 'stage1-synthetic-Passw0rd!'
RUN = uuid.uuid4().hex[:8]

# 01冻结版权限词表（与 01 app/enterprise/security.py 完全一致，仅用于断言）
CS_VOCAB = {
    'customer': {'chat', 'catalog.read', 'knowledge.public', 'memory.own', 'list.own', 'ticket.own'},
    'employee': {'chat', 'catalog.read', 'knowledge.public', 'knowledge.internal', 'memory.own', 'list.own',
                 'ticket.own', 'ticket.manage', 'knowledge.candidate', 'playbook.manage', 'metrics.read'},
    'developer': {'chat', 'catalog.read', 'knowledge.public', 'memory.own', 'list.own', 'ticket.own', 'developer'},
}

SYNTHETIC_USERS = {
    's1-sales': (['sales'], ['06']),
    's1-sales-b': (['sales'], ['06']),
    's1-operator': (['operator'], ['02', '04', '05']),
    's1-reviewer': (['reviewer'], ['04', '05', '06']),
    's1-dataadmin': (['data_admin'], ['04', '05', '06']),
    's1-cs': (['customer_service'], ['01']),
    's1-customer': (['customer'], ['01']),
    's1-engineer': (['ai_engineer'], ['01', '07']),
    's1-guest': ([], []),
}

pytestmark = pytest.mark.skipif(not ADMIN_PASSWORD, reason='需要隔离验收环境 STAGE1_ADMIN_PASSWORD')


def login(username, password):
    response = httpx.post(f'{BASE}/api/auth/login', json={'username': username, 'password': password},
                          timeout=15, trust_env=False)
    assert response.status_code == 200, response.text
    return response.json()['access_token']


def client_for(token):
    return httpx.Client(base_url=BASE, headers={'Authorization': f'Bearer {token}'},
                        timeout=20, trust_env=False)


@pytest.fixture(scope='module')
def env():
    """供给合成用户与商品事实；全部数据带 s1-/stage1- 前缀，与真实业务隔离。"""
    admin = client_for(login(ADMIN_USERNAME, ADMIN_PASSWORD))
    users = {}
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        httpx.post(f'{BASE}/api/auth/register', json={'username': username, 'password': SYN_PASSWORD},
                   timeout=15, trust_env=False)  # 已存在时忽略，随后统一重置角色
        token = login(username, SYN_PASSWORD)
        users[username] = client_for(token)
    rows = admin.get('/api/rbac/users').json()
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        user_id = next(row['id'] for row in rows if row['username'] == username)
        # RBAC授予接口要求非空列表；注册用户默认无角色无系统，guest无需授予。
        if roles:
            assert admin.post(f'/api/rbac/users/{user_id}/roles', json={'roles': roles}).status_code == 200
        if systems:
            assert admin.post(f'/api/rbac/users/{user_id}/systems', json={'systems': systems}).status_code == 200
    svc = client_for(login('svc-content02', os.environ.get('SERVICE_CONTENT02_PASSWORD', '')))
    operator = users['s1-operator']
    product = operator.post('/api/catalog/products', json={
        'product_code': f's1-prod-{RUN}', 'name': 'Stage1合成商品', 'brand': 'synthetic',
        'category': 'stage1', 'description': '隔离验收合成商品，不含真实业务事实'}).json()
    sku = operator.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f's1-sku-{RUN}', 'name': '合成规格',
        'attributes': {'color': 'synthetic'}}).json()
    assert operator.put(f"/api/catalog/skus/{sku['id']}/price",
                        json={'amount': '99.00', 'currency': 'CNY'}).status_code == 200
    assert operator.put(f"/api/catalog/skus/{sku['id']}/inventory",
                        json={'on_hand': 10}).status_code == 200
    yield {'admin': admin, 'users': users, 'svc': svc, 'product': product, 'sku': sku}
    for client in [admin, svc, *users.values()]:
        client.close()


def test_me_server_computed_contract(env):
    """/me 的 roles/systems/permissions 全部由服务端计算，01映射正确。"""
    admin_me = env['admin'].get('/api/auth/me').json()
    assert 'super_admin' in admin_me['roles']
    assert 'catalog.write' in admin_me['permissions'] and 'rbac.manage' in admin_me['permissions']
    expectations = {'s1-cs': ('employee', CS_VOCAB['employee']),
                    's1-customer': ('customer', CS_VOCAB['customer']),
                    's1-engineer': ('developer', CS_VOCAB['developer'])}
    for username, (cs_role, vocab) in expectations.items():
        me = env['users'][username].get('/api/auth/me').json()
        assert me['customer_service_role'] == cs_role, (username, me)
        assert 'customer_service' in me['systems'] and '01' in me['systems']
        assert vocab <= set(me['permissions']), (username, me['permissions'])
    sales_me = env['users']['s1-sales'].get('/api/auth/me').json()
    assert sales_me['roles'] == ['sales'] and sales_me['customer_service_role'] is None
    assert 'quiz.take' in sales_me['permissions'] and 'catalog.write' not in sales_me['permissions']
    guest_me = env['users']['s1-guest'].get('/api/auth/me').json()
    assert guest_me['permissions'] == [] and guest_me['systems'] == []
    svc_me = env['svc'].get('/api/auth/me').json()
    assert set(svc_me['permissions']) == {'asset.deliver', 'asset.register'}
    assert svc_me['customer_service_role'] is None


def test_unauthenticated_401(env):
    """六个业务模块与04内部接口的未认证请求一律401。"""
    sku = env['sku']['id']
    cases = [
        ('GET', f'/api/catalog/skus/{sku}', None),
        ('GET', '/api/materials/list', None),
        ('GET', '/api/quiz/attempts/list', None),
        ('GET', '/api/asset-governance/generated', None),
        ('GET', '/api/commerce-flow/conversations/pending', None),
        ('POST', '/api/knowledge/ask', {'question': '合成问题'}),
        ('GET', '/api/chats/sessions', None),
        ('GET', '/api/labeling/list', None),
        ('GET', '/api/students/list', None),
        ('GET', '/api/materials/local/materials/course/missing.png', None),
    ]
    with httpx.Client(base_url=BASE, timeout=15, trust_env=False) as anonymous:
        for method, path, body in cases:
            response = anonymous.request(method, path, json=body)
            assert response.status_code == 401, (method, path, response.status_code)


def test_forbidden_403(env):
    """已登录但无对应权限一律403，不得越权。"""
    users = env['users']
    cases = [
        ('s1-sales', 'POST', '/api/catalog/products', {'product_code': f'x-{RUN}', 'name': '越权'}),
        ('s1-guest', 'GET', '/api/materials/list', None),
        ('s1-sales', 'GET', '/api/asset-governance/generated', None),
        ('s1-customer', 'POST', '/api/commerce-flow/documents', {}),
        ('s1-sales', 'POST', '/api/quiz/generate', {'category': 'x', 'count': 1}),
        ('s1-operator', 'GET', '/api/commerce-flow/conversations/pending', None),
        ('s1-sales', 'GET', '/api/chats/sessions', None),
    ]
    for username, method, path, body in cases:
        response = users[username].request(method, path, json=body)
        assert response.status_code == 403, (username, method, path, response.status_code)
    assert env['svc'].get('/api/rbac/users').status_code == 403
    assert env['svc'].get('/api/materials/list').status_code == 403


def test_authorized_success(env):
    """合法角色的正常业务操作成功。"""
    users = env['users']
    sku = env['sku']
    assert users['s1-sales'].get(f"/api/catalog/skus/{sku['id']}").status_code == 200
    assert users['s1-sales'].get(f"/api/catalog/skus/{sku['sku_code']}/effective-price").json()['amount'] == '99.00'
    upload = users['s1-operator'].post('/api/materials/upload/proxy',
                                       files={'file': ('stage1.txt', b'stage1 synthetic bytes', 'text/plain')},
                                       data={'title': f'stage1-{RUN}', 'category': 'course'})
    assert upload.status_code == 200, upload.text
    material = upload.json()
    assert material['uploaded_by'] == 's1-operator'  # 服务端归属，忽略客户端自报
    assert users['s1-operator'].get('/api/materials/list').status_code == 200
    assert users['s1-reviewer'].get('/api/asset-governance/assets',
                                    params={'sku_code': sku['sku_code']}).status_code == 200
    assert users['s1-dataadmin'].get('/api/commerce-flow/conversations/pending').status_code == 200
    env['material'] = material


def test_local_signed_url(env):
    """本地素材：签名URL可无Token访问；无签名/篡改/过期一律401。"""
    payload_bytes = b'stage1 signed url synthetic bytes'
    material = env['users']['s1-operator'].post(
        '/api/materials/upload/proxy', files={'file': ('s1-signed.txt', payload_bytes, 'text/plain')},
        data={'title': f'stage1-signed-{RUN}', 'category': 'course'}).json()
    preview = env['users']['s1-operator'].get(f"/api/materials/{material['id']}/preview").json()
    url = preview['url']
    assert 'expires=' in url and 'signature=' in url
    with httpx.Client(base_url=BASE, timeout=15, trust_env=False) as anonymous:
        assert anonymous.get(url).content == payload_bytes
        assert anonymous.get(url.split('?')[0]).status_code == 401
        assert anonymous.get(url.replace('signature=', 'signature=tampered')).status_code == 401
        base_query = url.split('?')[0]
        assert anonymous.get(base_query + '?expires=1&signature=deadbeef').status_code == 401


def test_quiz_ownership(env):
    """作答归属：他人403、复核者可见、列表按归属过滤（试卷直接写入隔离库，避免真实模型调用）。"""
    import psycopg2
    credentials = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
    db_name = os.environ.get('STAGE1_DB_NAME') or credentials['ECOMMERCE_DB_NAME']
    connection = psycopg2.connect(host=credentials['ECOMMERCE_DB_HOST'], port=int(credentials['ECOMMERCE_DB_PORT']),
                                  user=credentials['ECOMMERCE_DB_USER'], password=credentials['ECOMMERCE_DB_PASSWORD'],
                                  dbname=db_name)
    questions = [{'id': 1, 'question': '合成商品保修多久？', 'reference_answer': '保修一年', 'difficulty': 'easy'}]
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO quizzes (title, category, questions_json, question_count, status) "
                       "VALUES (%s, %s, %s::jsonb, 1, 'generated') RETURNING id",
                       (f'stage1-归属-{RUN}', f'stage1-{RUN}', json.dumps(questions, ensure_ascii=False)))
        quiz_id = cursor.fetchone()[0]
    connection.commit()
    connection.close()
    users = env['users']
    attempt = users['s1-sales'].post(f'/api/quiz/{quiz_id}/start', json={'salesperson': '合成销售员A'}).json()['attempt_id']
    assert users['s1-sales-b'].get(f'/api/quiz/attempt/{attempt}').status_code == 403
    assert users['s1-sales-b'].post(f'/api/quiz/attempt/{attempt}/submit',
                                    json={'answers': [{'question_id': 1, 'answer': '越权作答'}]}).status_code == 403
    assert users['s1-reviewer'].get(f'/api/quiz/attempt/{attempt}').status_code == 200
    mine = users['s1-sales'].get('/api/quiz/attempts/list').json()
    others = users['s1-sales-b'].get('/api/quiz/attempts/list').json()
    assert any(row['id'] == attempt for row in mine['items'])
    assert not any(row['id'] == attempt for row in others['items'])
    assert users['s1-sales'].post(f'/api/quiz/attempt/{attempt}/submit',
                                  json={'answers': [{'question_id': 1, 'answer': '保修一年'}]}).status_code == 200


def test_conversation_idempotency(env):
    """客服回流：Idempotency-Key 重复提交返回同一记录，不产生重复副作用。"""
    cs = env['users']['s1-cs']
    payload = {'session_id': f'stage1-{RUN}', 'user_message': '合成商品如何使用？',
               'assistant_reply': '合成回复：以审核资料为准', 'tool_calls': [],
               'knowledge_citations': [], 'handoff': False, 'unresolved': False}
    key = f'stage1-key-{RUN}'
    first = cs.post('/api/commerce-flow/conversations', json=payload, headers={'Idempotency-Key': key})
    assert first.status_code == 200 and first.json()['created'] is True
    second = cs.post('/api/commerce-flow/conversations', json=payload, headers={'Idempotency-Key': key})
    assert second.status_code == 200 and second.json()['created'] is False
    assert second.json()['id'] == first.json()['id']
    third = cs.post('/api/commerce-flow/conversations', json=payload)
    assert third.status_code == 200 and third.json()['id'] != first.json()['id']


def test_service_identity_delivery(env):
    """服务身份只能交付：收据幂等保留，且无用户业务权限。"""
    svc = env['svc']
    payload = {'task_id': f'stage1-task-{RUN}', 'product_id': env['product']['id'],
               'sku_id': env['sku']['id'], 'version': 1, 'title': 'Stage1合成运营文案',
               'content': '隔离验收合成内容，不包含真实价格库存。', 'image_urls': []}
    first = svc.post('/api/asset-governance/generated', json=payload)
    assert first.status_code == 200, first.text
    again = svc.post('/api/asset-governance/generated', json=payload)
    assert again.status_code == 200 and again.json()['id'] == first.json()['id']
    assert svc.get(f"/api/catalog/skus/{env['sku']['id']}").status_code == 403
    assert svc.post('/api/commerce-flow/conversations', json={}).status_code in (403, 422)


def test_normal_404_preserved(env):
    """正常404语义保留：不为鉴权把不存在资源改成401。"""
    assert env['admin'].get(f'/api/catalog/skus/missing-{RUN}').status_code == 404
    with httpx.Client(base_url=BASE, timeout=15, trust_env=False) as anonymous:
        assert anonymous.get('/api/no-such-route-stage1').status_code == 404


def test_01_frozen_contract(env, tmp_path):
    """只读import 01冻结Security：integrated登录/鉴权与共享/me契约完全兼容。

    需使用01自带venv运行（含PyJWT）；共享venv无jwt时自动跳过，不安装无关依赖。
    """
    pytest.importorskip('jwt', reason='01契约测试需01自带venv的PyJWT')
    sys.path.insert(0, str(ROOT / '01-ai-customer-service/customer-service'))
    try:
        from app.enterprise.security import Security, PERMISSIONS, DomainError
    finally:
        sys.path.pop(0)
    settings = SimpleNamespace(mode='integrated', demo=False, business_url=BASE, runtime=tmp_path)
    security = Security(settings, None)
    for username, expected_role in (('s1-cs', 'employee'), ('s1-customer', 'customer'), ('s1-engineer', 'developer')):
        token = security.login(username, SYN_PASSWORD)
        principal = security.authenticate(token)
        assert principal.role == expected_role
        assert principal.permissions == frozenset(PERMISSIONS[expected_role]) & frozenset(
            env['users'][username].get('/api/auth/me').json()['permissions'])
        assert principal.permissions == frozenset(PERMISSIONS[expected_role])
    with pytest.raises(DomainError):
        token = security.login('s1-guest', SYN_PASSWORD)
        security.authenticate(token)


def test_audit_trail(env):
    """关键写操作复用既有审计表留痕。"""
    audit = env['admin'].get('/api/rbac/audit').json()
    actions = {row['action'] for row in audit['items']} if isinstance(audit, dict) else {row['action'] for row in audit}
    assert 'materials.upload_proxy' in actions
    assert 'commerce.record_conversation' in actions
    assert 'catalog.set_price' in actions or 'catalog.create_product' in actions
