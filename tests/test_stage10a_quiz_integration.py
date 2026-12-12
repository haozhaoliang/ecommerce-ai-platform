# -*- coding: utf-8 -*-
"""Stage 10A 验收：06 考核从 04 已审核发布知识出题 + 人工复核门禁（进程内真实HTTP+隔离PostgreSQL）。

链路：04 commerce-flow 真实导入→人工审核→发布（published+is_verified，本地哈希Embedding，0付费）
→ 06 /api/quiz/generate 只读该可信知识（product_knowledge 分类必须关联真实共享商品）
→ 显式离线模板出题（QUIZ_OFFLINE_MODE=true，逐题 source_knowledge_id 可追溯，明确标记非LLM）
→ 新试卷 pending_review，quiz.manage 人工批准前禁止作答（409）
→ sales 作答提交 → reviewer 人工评测留痕（考核记录真实落库）。

治理断言：待审核/拒绝/撤回知识不出现在出题依据；重复批准409；历史NULL试卷兼容放行；
关闭离线开关且无Provider配置时响亮失败（500），绝不静默降级Mock；出题对知识/商品表零写入。

前置：STAGE1_DB_NAME 指定隔离库（缺失则整文件跳过，绝不触碰真实库）；
.runtime/runtime.env 提供 ECOMMERCE_DB_* 连接信息（不输出凭据）。
运行：STAGE1_DB_NAME=ecommerce_ai_stage1 \
      shared/ai-sale-suite/backend/.venv/bin/python -m pytest tests/test_stage10a_quiz_integration.py -q
"""
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[1]
DB_NAME = os.environ.get('STAGE1_DB_NAME', '')
if not DB_NAME:
    pytest.skip('需要隔离库 STAGE1_DB_NAME，禁止触碰真实业务库', allow_module_level=True)

CREDENTIALS = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
os.environ['DATABASE_URL'] = 'postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}'.format(
    user=quote(CREDENTIALS['ECOMMERCE_DB_USER']), password=quote(CREDENTIALS['ECOMMERCE_DB_PASSWORD']),
    host=CREDENTIALS['ECOMMERCE_DB_HOST'], port=CREDENTIALS['ECOMMERCE_DB_PORT'], name=DB_NAME)
# 显式离线出题 + 本地Embedding：0次真实模型调用；DEBUG保持验收口径。
os.environ.update(DEBUG='true', COMMERCE_EMBEDDING_PROVIDER='local', QUIZ_OFFLINE_MODE='true')
sys.path.insert(0, str(ROOT / 'shared/ai-sale-suite/backend'))

from sqlalchemy import text  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.models.database import Base, get_engine, get_session_local  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.chat import KnowledgeArticle, Quiz  # noqa: E402
from app.models.rbac import AuditLog  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.rbac import seed_rbac  # noqa: E402
from app.services import quiz as quiz_service  # noqa: E402
import app.main  # noqa: F401,E402  确保全部ORM模型注册

client = TestClient(app.main.app)
RUN = uuid.uuid4().hex[:8]
SYN_PASSWORD = 'stage10-synthetic-Passw0rd!'

SYNTHETIC_USERS = {
    's10-manager': (['data_admin'], ['04', '05', '06']),   # quiz.manage + knowledge.review + commerce.import
    's10-sales': (['sales'], ['06']),                       # quiz.take，无 quiz.manage
    's10-reviewer': (['reviewer'], ['04', '06']),           # assessment.review，无 quiz.manage
    's10-guest': ([], []),
}


def auth(token):
    return {'Authorization': f'Bearer {token}'}


def login(username, password):
    response = client.post('/api/auth/login', json={'username': username, 'password': password})
    assert response.status_code == 200, response.text
    return response.json()['access_token']


def db_session():
    return get_session_local()()


@pytest.fixture(scope='module')
def env():
    """供给合成用户/商品/可信知识：全部走真实API与真实04审核发布链，不直插知识。"""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for migration in ('0004_quiz_salesperson.sql', '0005_generated_deliveries.sql',
                          '0006_stage1_identity.sql', '0007_stage9_candidate_backflow.sql',
                          '0008_stage10_quiz_source_review.sql'):
            connection.execute(text((ROOT / 'infrastructure/postgres/migrations' / migration).read_text()))
    db = db_session()
    seed_rbac(db)
    admin = db.query(User).filter_by(username='s10a-admin').first()
    if admin is None:
        admin = User(username='s10a-admin', nickname='s10a-admin',
                     hashed_password=hash_password('s10a-' + uuid.uuid4().hex), role='admin', is_active=True)
        db.add(admin)
        db.commit()
    db.close()
    # 管理员密码为随机值，直接用JWT签发合成token（与phase4验收同口径，不触碰真实账号）。
    from app.services.auth import create_access_token
    admin_token = create_access_token(data={'sub': 's10a-admin'})

    tokens = {}
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        client.post('/api/auth/register', json={'username': username, 'password': SYN_PASSWORD})
        tokens[username] = login(username, SYN_PASSWORD)
    rows = client.get('/api/rbac/users', headers=auth(admin_token)).json()
    for username, (roles, systems) in SYNTHETIC_USERS.items():
        user_id = next(row['id'] for row in rows if row['username'] == username)
        if roles:
            assert client.post(f'/api/rbac/users/{user_id}/roles', json={'roles': roles},
                               headers=auth(admin_token)).status_code == 200
        if systems:
            assert client.post(f'/api/rbac/users/{user_id}/systems', json={'systems': systems},
                               headers=auth(admin_token)).status_code == 200

    products, skus = {}, {}
    for label in ('p1', 'p2', 'p3'):
        product = client.post('/api/catalog/products', headers=auth(admin_token), json={
            'product_code': f's10-{label}-{RUN}', 'name': f'阶段十合成商品{label}-{RUN}', 'brand': 'synthetic',
            'category': '合成演示 synthetic', 'description': f'stage10a出题闭环合成商品{label}，仅用于本地验收'}).json()
        sku = client.post('/api/catalog/skus', headers=auth(admin_token), json={
            'product_id': product['id'], 'sku_code': f'S10-{label.upper()}-{RUN}', 'name': f'合成规格{label}',
            'attributes': {'purpose': 'stage10a-quiz'}}).json()
        products[label], skus[label] = product, sku

    manager = auth(tokens['s10-manager'])

    def import_doc(label, title, content, ref_suffix):
        response = client.post('/api/commerce-flow/documents', headers=manager, json={
            'product_code': products[label]['product_code'], 'sku_code': skus[label]['sku_code'],
            'title': title, 'content': content, 'source_type': 'synthetic',
            'source_ref': f'synthetic://stage10a-{RUN}-{ref_suffix}'})
        assert response.status_code == 200, response.text
        return response.json()['id']

    def approve_publish(document_id):
        assert client.post(f'/api/commerce-flow/documents/{document_id}/review', headers=manager,
                           json={'decision': 'approved', 'reviewer': 's10-manager'}).status_code == 200
        published = client.post(f'/api/commerce-flow/documents/{document_id}/publish', headers=manager)
        assert published.status_code == 200, published.text
        return published.json()['knowledge_id']

    # P1：两条可信知识（出题依据）+ 一条待审核 + 一条拒绝（必须被排除）。
    doc_a = import_doc('p1', f's10知识A{RUN}', f'合成商品{RUN}保修一年，凭订单号申请售后，不含人为损坏。', 'a')
    doc_b = import_doc('p1', f's10知识B{RUN}', f'合成商品{RUN}支持七天无理由退货，包装完整即可发起。', 'b')
    knowledge_a, knowledge_b = approve_publish(doc_a), approve_publish(doc_b)
    pending_doc = import_doc('p1', f's10待审核{RUN}', f'待审核内容{RUN}：不得作为出题依据。', 'pending')
    rejected_doc = import_doc('p1', f's10拒绝{RUN}', f'拒绝内容{RUN}：审核不通过，禁止出题引用。', 'rejected')
    assert client.post(f'/api/commerce-flow/documents/{rejected_doc}/review', headers=manager,
                       json={'decision': 'rejected', 'reviewer': 's10-manager'}).status_code == 200
    # P2：一条可信知识，用于商品隔离断言。P3：无知识，用于无依据422断言。
    doc_c = import_doc('p2', f's10知识C{RUN}', f'合成商品{RUN}二号规格续航八小时，充电两小时。', 'c')
    knowledge_c = approve_publish(doc_c)

    yield {'admin': admin_token, 'tokens': tokens, 'products': products, 'skus': skus,
           'knowledge': {'a': knowledge_a, 'b': knowledge_b, 'c': knowledge_c},
           'docs': {'a': doc_a, 'b': doc_b, 'c': doc_c, 'pending': pending_doc, 'rejected': rejected_doc}}


def generate(token, product_code, count=4, category='product_knowledge', expected=200):
    payload = {'category': category, 'count': count}
    if product_code is not None:
        payload['product_code'] = product_code
    response = client.post('/api/quiz/generate', headers=auth(token), json=payload)
    assert response.status_code == expected, response.text
    return response.json()


def test_generate_permission_matrix(env):
    """未认证401；sales/reviewer/guest无quiz.manage一律403（generate与review同口径）。"""
    assert client.post('/api/quiz/generate', json={'category': 'sales', 'count': 1}).status_code == 401
    assert client.post('/api/quiz/1/review', json={'decision': 'approved'}).status_code == 401
    for username in ('s10-sales', 's10-reviewer', 's10-guest'):
        token = env['tokens'][username]
        assert client.post('/api/quiz/generate', headers=auth(token),
                           json={'category': 'sales', 'count': 1}).status_code == 403
        assert client.post('/api/quiz/1/review', headers=auth(token),
                           json={'decision': 'approved'}).status_code == 403


def test_offline_generation_from_reviewed_knowledge(env):
    """离线出题只依据published+verified知识；逐题可追溯；新卷默认待人工复核。"""
    manager = env['tokens']['s10-manager']
    paper = generate(manager, env['products']['p1']['product_code'])
    env['quiz_id'] = paper['id']
    assert paper['review_status'] == 'pending_review'
    assert paper['generation_mode'] == 'offline-template'
    assert paper['product_code'] == env['products']['p1']['product_code']
    trusted = {env['knowledge']['a'], env['knowledge']['b']}
    assert paper['question_count'] == 4
    for question in paper['questions']:
        assert question['generator'] == 'offline-template'
        assert question['source_knowledge_id'] in trusted
    detail = client.get(f"/api/quiz/{paper['id']}", headers=auth(manager)).json()
    refs = detail['source_refs']
    assert {ref['knowledge_id'] for ref in refs} == trusted
    assert all(ref['source_ref'] == f"synthetic://stage10a-{RUN}-{suffix}"
               for ref, suffix in zip(sorted(refs, key=lambda r: r['knowledge_id']), ('a', 'b')))
    assert all(ref['product_id'] == env['products']['p1']['id'] for ref in refs)
    assert all(ref['scene_category'] == 'product_knowledge' for ref in refs)
    # 待审核/拒绝内容绝不进入题目或来源清单。
    blob = str(paper['questions']) + str(refs)
    assert f's10待审核{RUN}' not in blob and f's10拒绝{RUN}' not in blob
    # 参考答案来自审核后的清洗内容（真实04发布链产物）。
    db = db_session()
    try:
        for question in paper['questions']:
            article = db.get(KnowledgeArticle, question['source_knowledge_id'])
            assert article.status == 'published' and article.is_verified is True
            assert question['reference_answer'] == (article.recommended_response or article.scene)
            assert article.scene in question['question']
    finally:
        db.close()


def test_review_lifecycle_and_attempt(env):
    """批准前409；拒绝→重审批准留痕；sales作答提交；reviewer人工评测落库；审计完整。"""
    manager, sales, reviewer = (env['tokens'][name] for name in ('s10-manager', 's10-sales', 's10-reviewer'))
    quiz_id = env['quiz_id']
    assert client.post(f'/api/quiz/{quiz_id}/start', headers=auth(sales),
                       json={'salesperson': '合成销售员-10A'}).status_code == 409
    # 无 quiz.manage 者不能复核试卷。
    for token in (sales, reviewer):
        assert client.post(f'/api/quiz/{quiz_id}/review', headers=auth(token),
                           json={'decision': 'approved'}).status_code == 403
    rejected = client.post(f'/api/quiz/{quiz_id}/review', headers=auth(manager),
                           json={'decision': 'rejected', 'comment': '合成拒绝意见'})
    assert rejected.status_code == 200 and rejected.json()['review_status'] == 'rejected'
    assert client.post(f'/api/quiz/{quiz_id}/start', headers=auth(sales),
                       json={'salesperson': '合成销售员-10A'}).status_code == 409
    approved = client.post(f'/api/quiz/{quiz_id}/review', headers=auth(manager),
                           json={'decision': 'approved', 'comment': '合成批准，依据已审核知识'})
    assert approved.status_code == 200
    body = approved.json()
    assert body['review_status'] == 'approved' and body['reviewed_by'] == 's10-manager' and body['reviewed_at']
    # 批准后 sales 正常作答→提交→reviewer 人工评测（不调用AI评分，0付费）。
    attempt = client.post(f'/api/quiz/{quiz_id}/start', headers=auth(sales),
                          json={'salesperson': '合成销售员-10A'}).json()['attempt_id']
    questions = client.get(f'/api/quiz/{quiz_id}', headers=auth(sales)).json()['questions']
    answers = [{'question_id': q['id'], 'answer': f'依据已审核知识作答{q["id"]}：按审核资料回复客户。'} for q in questions]
    assert client.post(f'/api/quiz/attempt/{attempt}/submit', headers=auth(sales),
                       json={'answers': answers}).status_code == 200
    reviewed = client.put(f'/api/quiz/attempt/{attempt}/human-review', headers=auth(reviewer),
                          json={'human_score': 85, 'human_feedback': '合成人工复核意见'})
    assert reviewed.status_code == 200 and reviewed.json()['status'] == 'human_reviewed'
    record = client.get(f'/api/quiz/attempt/{attempt}', headers=auth(reviewer)).json()
    assert record['human_score'] == 85 and record['status'] == 'human_reviewed'
    env['attempt_id'] = attempt
    # 审计留痕：generate + 两次review（拒绝/批准）均记录操作者与决定。
    db = db_session()
    try:
        reviews = db.query(AuditLog).filter(AuditLog.action == 'quiz.review',
                                            AuditLog.target_id == str(quiz_id)).all()
        assert len(reviews) == 2
        assert {row.detail.split('|')[0] for row in reviews} == {'rejected', 'approved'}
        gen = db.query(AuditLog).filter(AuditLog.action == 'quiz.generate',
                                        AuditLog.target_id == str(quiz_id)).one()
        assert gen.detail == f"product_knowledge|{env['products']['p1']['product_code']}|offline-template"
    finally:
        db.close()


def test_list_filters(env):
    """列表支持商品编码与复核状态过滤；sales凭quiz.take可见列表。"""
    manager, sales = env['tokens']['s10-manager'], env['tokens']['s10-sales']
    code = env['products']['p1']['product_code']
    approved = client.get('/api/quiz/list', headers=auth(manager),
                          params={'product_code': code, 'review_status': 'approved'}).json()
    assert any(item['id'] == env['quiz_id'] for item in approved['items'])
    pending = client.get('/api/quiz/list', headers=auth(manager),
                         params={'product_code': code, 'review_status': 'pending_review'}).json()
    assert all(item['id'] != env['quiz_id'] for item in pending['items'])
    assert client.get('/api/quiz/list', headers=auth(sales),
                      params={'product_code': code}).status_code == 200
    assert client.get('/api/quiz/list', headers=auth(manager),
                      params={'review_status': 'bogus'}).status_code == 422


def test_invalid_requests_no_quiz_created(env):
    """缺product_code 422；未知商品404；无已审核知识422；失败均不建卷。"""
    manager = env['tokens']['s10-manager']
    db = db_session()
    try:
        before = db.query(Quiz).count()
    finally:
        db.close()
    generate(manager, None, expected=422)
    generate(manager, f's10-missing-{RUN}', expected=404)
    generate(manager, env['products']['p3']['product_code'], expected=422)
    db = db_session()
    try:
        assert db.query(Quiz).count() == before
    finally:
        db.close()


def test_product_isolation(env):
    """P2试卷只引用P2知识，不混入P1内容。"""
    paper = generate(env['tokens']['s10-manager'], env['products']['p2']['product_code'], count=2)
    assert {q['source_knowledge_id'] for q in paper['questions']} == {env['knowledge']['c']}
    detail = client.get(f"/api/quiz/{paper['id']}", headers=auth(env['tokens']['s10-manager'])).json()
    assert {ref['knowledge_id'] for ref in detail['source_refs']} == {env['knowledge']['c']}


def test_withdrawn_knowledge_excluded(env):
    """撤回后的知识不再作为出题依据；既有试卷来源快照保持不变（只读追溯）。"""
    manager = env['tokens']['s10-manager']
    response = client.post('/api/commerce-flow/documents', headers=auth(manager), json={
        'product_code': env['products']['p1']['product_code'], 'sku_code': env['skus']['p1']['sku_code'],
        'title': f's10撤回{RUN}', 'content': f'撤回内容{RUN}：发布后撤回，不得再出题。',
        'source_type': 'synthetic', 'source_ref': f'synthetic://stage10a-{RUN}-withdraw'})
    document_id = response.json()['id']
    assert client.post(f'/api/commerce-flow/documents/{document_id}/review', headers=auth(manager),
                       json={'decision': 'approved', 'reviewer': 's10-manager'}).status_code == 200
    withdrawn_knowledge = client.post(f'/api/commerce-flow/documents/{document_id}/publish',
                                      headers=auth(manager)).json()['knowledge_id']
    assert client.post(f'/api/commerce-flow/documents/{document_id}/withdraw',
                       headers=auth(manager)).status_code == 200
    paper = generate(manager, env['products']['p1']['product_code'], count=2)
    assert withdrawn_knowledge not in {q['source_knowledge_id'] for q in paper['questions']}
    detail = client.get(f"/api/quiz/{paper['id']}", headers=auth(manager)).json()
    assert withdrawn_knowledge not in {ref['knowledge_id'] for ref in detail['source_refs']}
    old = client.get(f"/api/quiz/{env['quiz_id']}", headers=auth(manager)).json()
    assert {ref['knowledge_id'] for ref in old['source_refs']} == {env['knowledge']['a'], env['knowledge']['b']}


def test_legacy_null_quiz_still_startable(env):
    """历史试卷review_status=NULL兼容放行，Stage1归属测试口径不被破坏。"""
    db = db_session()
    try:
        legacy = Quiz(title=f's10历史卷{RUN}', category='sales', question_count=1, status='generated',
                      questions_json=[{'id': 1, 'question': '历史合成题目', 'reference_answer': '历史合成答案',
                                       'category': 'sales', 'difficulty': 'easy'}])
        db.add(legacy)
        db.commit()
        legacy_id = legacy.id
        assert legacy.review_status is None
    finally:
        db.close()
    response = client.post(f'/api/quiz/{legacy_id}/start', headers=auth(env['tokens']['s10-sales']),
                           json={'salesperson': '合成销售员-历史'})
    assert response.status_code == 200, response.text
    env['legacy_quiz_id'] = legacy_id


def test_no_silent_mock_fallback(env, monkeypatch):
    """关闭离线开关且无Provider配置→500响亮失败，不静默降级、不建卷。"""
    monkeypatch.setattr(quiz_service.settings, 'quiz_offline_mode', False)
    for field in ('assessment_llm_api_key', 'assessment_llm_base_url', 'deepseek_api_key', 'openai_api_key'):
        monkeypatch.setattr(quiz_service.settings, field, '')
    db = db_session()
    try:
        before = db.query(Quiz).count()
    finally:
        db.close()
    response = client.post('/api/quiz/generate', headers=auth(env['tokens']['s10-manager']),
                           json={'category': 'product_knowledge', 'count': 2,
                                 'product_code': env['products']['p1']['product_code']})
    assert response.status_code == 500
    assert 'LLM' in response.json()['detail']
    db = db_session()
    try:
        assert db.query(Quiz).count() == before
    finally:
        db.close()


def test_generation_is_readonly(env):
    """出题对知识/商品表零写入：仅新增试卷本身。"""
    db = db_session()
    try:
        knowledge_before = db.query(KnowledgeArticle).count()
        quiz_before = db.query(Quiz).count()
    finally:
        db.close()
    generate(env['tokens']['s10-manager'], env['products']['p1']['product_code'], count=3)
    db = db_session()
    try:
        assert db.query(KnowledgeArticle).count() == knowledge_before
        assert db.query(Quiz).count() == quiz_before + 1
    finally:
        db.close()


def test_review_edge_cases(env):
    """404/409/422边界：不存在试卷、重复批准、历史NULL卷、非法决定。"""
    manager = env['tokens']['s10-manager']
    assert client.post('/api/quiz/99999999/review', headers=auth(manager),
                       json={'decision': 'approved'}).status_code == 404
    assert client.post(f"/api/quiz/{env['quiz_id']}/review", headers=auth(manager),
                       json={'decision': 'approved'}).status_code == 409
    assert client.post(f"/api/quiz/{env['legacy_quiz_id']}/review", headers=auth(manager),
                       json={'decision': 'approved'}).status_code == 409
    assert client.post(f"/api/quiz/{env['quiz_id']}/review", headers=auth(manager),
                       json={'decision': 'maybe'}).status_code == 422
