# -*- coding: utf-8 -*-
"""Stage 2 验收：01客服 Integrated 依赖的两个共享只读接口（真实HTTP+隔离PostgreSQL）。

前置条件（与 Stage 1 相同的隔离合成环境，不触碰真实业务数据）：
- 共享后端以 STAGE1_DB_NAME 指定的隔离库启动（默认端口8004）；
- scripts/provision_service_identity.py 已供给 stage1-admin；
- 环境变量 STAGE1_ADMIN_PASSWORD 提供验收管理员密码（不入库）。

运行：STAGE1_ADMIN_PASSWORD=... pytest tests/test_stage2_shared_readonly.py -q
说明：HTTP/权限/无写入断言用共享venv（含psycopg2）；01冻结Adapter契约测试
需01自带venv（含PyJWT/faiss），共享venv下自动跳过，不安装无关依赖。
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
SYN_PASSWORD = 'stage2-synthetic-Passw0rd!'
RUN = uuid.uuid4().hex[:8]

# 本阶段专用合成用户：customer_service/customer 双权限齐备；operator 有
# catalog.read 无 knowledge.public；reviewer 两者皆无；guest 无角色。
SYNTHETIC_USERS = {
    's2-cs': (['customer_service'], ['01']),
    's2-customer': (['customer'], ['01']),
    's2-operator': (['operator'], ['02', '04', '05']),
    's2-reviewer': (['reviewer'], ['04', '05', '06']),
    's2-guest': ([], []),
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
    """供给合成用户、真实业务库商品与四类审核状态知识；数据均带 s2- 前缀。"""
    admin = client_for(login(ADMIN_USERNAME, ADMIN_PASSWORD))
    users = {}
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        httpx.post(f'{BASE}/api/auth/register', json={'username': username, 'password': SYN_PASSWORD},
                   timeout=15, trust_env=False)  # 已存在时忽略，随后统一重置角色
        users[username] = client_for(login(username, SYN_PASSWORD))
    rows = admin.get('/api/rbac/users').json()
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        user_id = next(row['id'] for row in rows if row['username'] == username)
        if roles:
            assert admin.post(f'/api/rbac/users/{user_id}/roles', json={'roles': roles}).status_code == 200
        if systems:
            assert admin.post(f'/api/rbac/users/{user_id}/systems', json={'systems': systems}).status_code == 200
    operator, reviewer = users['s2-operator'], users['s2-reviewer']
    product = operator.post('/api/catalog/products', json={
        'product_code': f's2-prod-{RUN}', 'name': f'晨光浅烘焙挂耳咖啡{RUN}', 'brand': 'synthetic',
        'category': '咖啡 coffee', 'description': f'浅烘焙 light roast，花果香，挂耳 drip coffee（stage2合成{RUN}）'}).json()
    sku = operator.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S2-COFFEE-{RUN}', 'name': f'浅烘焙挂耳咖啡10包装{RUN}',
        'attributes': {'roast': 'light', 'packs_per_box': '10'}}).json()
    sku2 = operator.post('/api/catalog/skus', json={
        'product_id': product['id'], 'sku_code': f'S2-COFFEE-B-{RUN}', 'name': f'浅烘焙挂耳咖啡20包装{RUN}',
        'attributes': {'roast': 'light', 'packs_per_box': '20'}}).json()
    assert operator.put(f"/api/catalog/skus/{sku['id']}/price",
                        json={'amount': '89.00', 'currency': 'CNY'}).status_code == 200
    assert operator.put(f"/api/catalog/skus/{sku['id']}/inventory", json={'on_hand': 120}).status_code == 200

    def import_doc(title, content, sku_code=None):
        response = operator.post('/api/commerce-flow/documents', json={
            'product_code': product['product_code'], 'sku_code': sku_code,
            'title': title, 'content': content, 'source_type': 'synthetic',
            'source_ref': f'synthetic://stage2-{RUN}'})
        assert response.status_code == 200, response.text
        return response.json()['id']

    # A：审核通过并发布（应出现在快照）；B：待审核；C：审核拒绝；D：发布后撤回。
    doc_a = import_doc(f'挂耳咖啡冲泡指南{RUN}',
                       f'合成知识{RUN}：挂耳咖啡撕开包装挂在杯沿，用90至94摄氏度热水分段注水。浅烘焙呈现花果香。',
                       sku['sku_code'])
    doc_b = import_doc(f'待审核资料{RUN}', f'合成待审核内容{RUN}：不应进入可信知识快照，等待人工审核。')
    doc_c = import_doc(f'拒绝资料{RUN}', f'合成拒绝内容{RUN}：审核不通过，不得发布为可信知识。')
    doc_d = import_doc(f'撤回资料{RUN}', f'合成撤回内容{RUN}：先发布后撤回，快照必须立即排除。')
    assert reviewer.post(f'/api/commerce-flow/documents/{doc_a}/review',
                         json={'decision': 'approved', 'reviewer': 's2-reviewer'}).status_code == 200
    published = reviewer.post(f'/api/commerce-flow/documents/{doc_a}/publish')
    assert published.status_code == 200, published.text
    knowledge_id = published.json()['knowledge_id']
    assert reviewer.post(f'/api/commerce-flow/documents/{doc_c}/review',
                         json={'decision': 'rejected', 'reviewer': 's2-reviewer'}).status_code == 200
    assert reviewer.post(f'/api/commerce-flow/documents/{doc_d}/review',
                         json={'decision': 'approved', 'reviewer': 's2-reviewer'}).status_code == 200
    assert reviewer.post(f'/api/commerce-flow/documents/{doc_d}/publish').status_code == 200
    withdrawn = reviewer.post(f'/api/commerce-flow/documents/{doc_d}/withdraw')
    assert withdrawn.status_code == 200
    yield {'admin': admin, 'users': users, 'product': product, 'sku': sku, 'sku2': sku2,
           'knowledge_id': knowledge_id, 'doc_b': doc_b, 'doc_c': doc_c}
    for client in [admin, *users.values()]:
        client.close()


def test_unauthenticated_401(env):
    """两个只读接口未登录一律401（带合法参数，排除422干扰）。"""
    with httpx.Client(base_url=BASE, timeout=15, trust_env=False) as anonymous:
        assert anonymous.get('/api/catalog/products/search', params={'query': '咖啡'}).status_code == 401
        assert anonymous.get('/api/commerce-flow/knowledge/snapshot').status_code == 401


def test_forbidden_403(env):
    """已登录但无对应权限一律403；operator 可搜索但不可读知识快照。"""
    users = env['users']
    for username in ('s2-reviewer', 's2-guest'):
        assert users[username].get('/api/catalog/products/search', params={'query': '咖啡'}).status_code == 403
        assert users[username].get('/api/commerce-flow/knowledge/snapshot').status_code == 403
    assert users['s2-operator'].get('/api/commerce-flow/knowledge/snapshot').status_code == 403
    assert users['s2-operator'].get('/api/catalog/products/search', params={'query': '咖啡'}).status_code == 200


def test_search_real_db_contract(env):
    """搜索结果来自真实共享库：字段形状与01冻结Adapter契约逐字段对齐，不含价格库存。"""
    cs = env['users']['s2-cs']
    response = cs.get('/api/catalog/products/search', params={'query': f'浅烘焙咖啡{RUN}', 'limit': 10})
    assert response.status_code == 200, response.text
    data = response.json()
    assert isinstance(data['items'], list) and data['count'] == len(data['items'])
    hit = next(item for item in data['items'] if item['sku'] == env['sku']['sku_code'])
    assert set(hit) == {'product_id', 'sku', 'name', 'category', 'description', 'attributes'}
    assert hit['product_id'] == env['product']['id']  # 真实库UUID，非硬编码Mock
    assert hit['category'] == '咖啡 coffee'
    assert hit['attributes']['packs_per_box'] == '10'
    assert 'amount' not in hit and 'available' not in hit
    # 属性词与英文词均可召回（工具契约：按名称、类别、属性或需求发现商品）。
    assert any(i['sku'] == env['sku']['sku_code']
               for i in cs.get('/api/catalog/products/search', params={'query': 'light roast'}).json()['items'])
    # limit 生效且排序确定性：同一查询两次结果完全一致。
    first = cs.get('/api/catalog/products/search', params={'query': f'浅烘焙{RUN}', 'limit': 1}).json()
    second = cs.get('/api/catalog/products/search', params={'query': f'浅烘焙{RUN}', 'limit': 1}).json()
    assert first == second and len(first['items']) == 1


def test_search_empty_and_param_errors(env):
    """空结果返回 items=[]；参数错误422，不产生副作用。"""
    cs = env['users']['s2-cs']
    # 注意：01分词把单个汉字也作为词元，中文"无意义"查询可能合法命中；
    # 空结果断言使用纯ASCII生造词，确保与任何真实商品文本无交集。
    empty = cs.get('/api/catalog/products/search', params={'query': 'zzzqqqxxx'})
    assert empty.status_code == 200 and empty.json()['items'] == []
    assert cs.get('/api/catalog/products/search').status_code == 422  # 缺query
    assert cs.get('/api/catalog/products/search', params={'query': ''}).status_code == 422
    assert cs.get('/api/catalog/products/search', params={'query': '咖' * 1001}).status_code == 422
    assert cs.get('/api/catalog/products/search', params={'query': '咖啡', 'limit': 0}).status_code == 422
    assert cs.get('/api/catalog/products/search', params={'query': '咖啡', 'limit': 51}).status_code == 422


def test_snapshot_review_filter(env):
    """快照只含人工审核通过且未撤回的知识；文档schema与01 rag.build契约对齐。"""
    cs = env['users']['s2-cs']
    response = cs.get('/api/commerce-flow/knowledge/snapshot')
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['complete'] is True and isinstance(data['documents'], list)
    ids = [doc['id'] for doc in data['documents']]
    assert str(env['knowledge_id']) in ids  # 已发布
    assert len(ids) == len(set(ids))  # id唯一
    doc = next(d for d in data['documents'] if d['id'] == str(env['knowledge_id']))
    assert doc['status'] == 'published' and doc['verified'] is True
    assert doc['audience'] == 'public' and isinstance(doc['version'], int)
    assert doc['title'] and doc['content'].strip() and len(doc['content']) <= 20000
    assert doc['source']  # truthy
    assert doc['product_id'] == env['product']['id']
    assert doc['skus'] == [env['sku']['sku_code']]
    # 待审核/拒绝资料从未发布，撤回资料必须排除：快照中不得出现其标题。
    titles = [d['title'] for d in data['documents']]
    assert f'待审核资料{RUN}' not in titles and f'拒绝资料{RUN}' not in titles and f'撤回资料{RUN}' not in titles
    # 确定性输出：连续两次快照字节级一致（01端encode比对不触发无意义重建）。
    again = cs.get('/api/commerce-flow/knowledge/snapshot')
    assert again.json() == data


def test_readonly_no_db_writes(env):
    """两个接口均不产生数据库写入：业务表与审计表行数在批量读取前后完全一致。"""
    psycopg2 = pytest.importorskip('psycopg2', reason='无写入断言需共享venv的psycopg2')
    credentials = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
    db_name = os.environ.get('STAGE1_DB_NAME') or credentials['ECOMMERCE_DB_NAME']
    connection = psycopg2.connect(host=credentials['ECOMMERCE_DB_HOST'], port=int(credentials['ECOMMERCE_DB_PORT']),
                                  user=credentials['ECOMMERCE_DB_USER'], password=credentials['ECOMMERCE_DB_PASSWORD'],
                                  dbname=db_name)
    tables = ('products', 'skus', 'prices', 'inventory', 'knowledge_articles', 'knowledge_documents', 'rbac_audit_logs')

    def counts():
        with connection.cursor() as cursor:
            return {table: (cursor.execute(f'SELECT COUNT(*) FROM {table}'), cursor.fetchone()[0])[1] for table in tables}

    before = counts()
    cs = env['users']['s2-cs']
    for query in ('咖啡', f'浅烘焙{RUN}', 'light roast', f'不存在词{RUN}zzzqqq', '咖' * 1000):
        cs.get('/api/catalog/products/search', params={'query': query, 'limit': 5})
    cs.get('/api/catalog/products/search', params={'query': ''})  # 422路径
    cs.get('/api/catalog/products/search', params={'query': '咖啡', 'limit': 0})  # 422路径
    for _ in range(3):
        cs.get('/api/commerce-flow/knowledge/snapshot')
    env['users']['s2-guest'].get('/api/commerce-flow/knowledge/snapshot')  # 403路径
    after = counts()
    connection.close()
    assert before == after, (before, after)


def test_01_frozen_adapter_contract(env, tmp_path):
    """只读import 01冻结 IntegratedCommerce/RAG：真实HTTP调用+索引构建全链路兼容。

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
    token = login('s2-cs', SYN_PASSWORD)
    settings = SimpleNamespace(business_url=BASE, live_ttl=60, timeout=10)
    commerce = IntegratedCommerce(settings, token)
    result = commerce.search(f'浅烘焙咖啡{RUN}')
    assert result['synthetic'] is False and result['source'] == '04-api'
    assert any(item['sku'] == env['sku']['sku_code'] for item in result['items'])
    data = commerce.request('/api/commerce-flow/knowledge/snapshot')
    assert data['complete'] is True and isinstance(data['documents'], list)
    # 01冻结RAG必须能无修改地构建共享快照（schema/audience/source/verified全兼容）。
    rag = RAG(tmp_path / 'index', HashEmbedding())
    manifest = rag.build(data['documents'])
    assert manifest['count'] > 0
    found = rag.search('挂耳咖啡 冲泡', 'employee')
    assert any(item['document_id'] == str(env['knowledge_id']) for item in found['items'])
