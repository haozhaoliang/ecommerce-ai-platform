"""第五阶段闭环验收：复用现有发布资料，仅做检索、工具事实和回流验证。"""
import json, os, sys
from pathlib import Path
import httpx
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared/ai-sale-suite/backend'))
credentials = dict(line.split('=', 1) for line in (ROOT / '.runtime/runtime.env').read_text().splitlines() if '=' in line)
from urllib.parse import quote
os.environ['DATABASE_URL'] = 'postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}'.format(
    user=quote(credentials['ECOMMERCE_DB_USER']), password=quote(credentials['ECOMMERCE_DB_PASSWORD']),
    host=credentials['ECOMMERCE_DB_HOST'], port=credentials['ECOMMERCE_DB_PORT'],
    name=os.environ.get('STAGE1_DB_NAME') or credentials['ECOMMERCE_DB_NAME'])
os.environ['COMMERCE_EMBEDDING_PROVIDER'] = 'local'
from app.models.database import get_engine, get_session_local
from app.models.commerce_flow import GeneratedDelivery, KnowledgeDocument, ConversationEvent
from app.models.catalog import SKU

def main():
    info = json.loads((ROOT / '.runtime/phase4-close-integration.json').read_text())
    with get_session_local()() as db:
        delivery = db.get(GeneratedDelivery, info['delivery_id'])
        document = db.get(KnowledgeDocument, info['document_id'])
        assert delivery and document and document.published_knowledge_id
        sku = db.get(SKU, delivery.sku_id)
        assert sku and sku.product_id == delivery.product_id
        sku_code = sku.sku_code
    base = os.getenv('PHASE5_API_BASE', 'http://127.0.0.1:8014')
    with httpx.Client(base_url=base, timeout=10, trust_env=False) as client:
        # Stage 1：闭环验收接口已要求登录；使用验收管理员，凭据来自本机环境。
        admin_username = os.environ.get('STAGE1_ADMIN_USERNAME', 'stage1-admin')
        admin_password = os.environ.get('STAGE1_ADMIN_PASSWORD') or credentials.get('STAGE1_ADMIN_PASSWORD')
        if not admin_password:
            raise RuntimeError('缺少 STAGE1_ADMIN_PASSWORD')
        login = client.post('/api/auth/login', json={'username': admin_username, 'password': admin_password})
        assert login.status_code == 200, login.text
        client.headers.update({'Authorization': 'Bearer ' + login.json()['access_token']})
        published = client.get('/api/commerce-flow/knowledge/search', params={'query': '合成商品使用指南', 'sku_code': sku_code})
        assert published.status_code == 200 and published.json()['count'] >= 1, published.text
        item = published.json()['items'][0]
        assert item['source_ref'].startswith(f'delivery:{delivery.id}') and item['version'] == document.version
        # 真实业务API证据：不从营销知识读取价格/库存。
        price = client.get(f'/api/catalog/skus/{sku_code}/effective-price')
        inventory = client.get(f'/api/catalog/skus/{sku_code}/availability')
        assert price.status_code == 200 and inventory.status_code == 200
        assert price.json()['sku_code'] == sku_code and inventory.json()['sku_code'] == sku_code
        event = client.post('/api/commerce-flow/conversations', json={
            'session_id': 'phase5-' + delivery.task_id,
            'user_message': '合成商品如何使用？价格和库存请以实时工具为准',
            'assistant_reply': item['content'],
            'tool_calls': [{'tool': 'knowledge_search', 'sku': sku_code}],
            'knowledge_citations': [item], 'handoff': False, 'unresolved': False,
        })
        assert event.status_code == 200 and event.json()['review_status'] == 'pending'
        pending = client.get('/api/commerce-flow/conversations/pending')
        assert any(row['id'] == event.json()['id'] for row in pending.json()['items'])
        withdrawn = client.post(f'/api/commerce-flow/documents/{document.id}/withdraw')
        assert withdrawn.status_code == 200
        after = client.get('/api/commerce-flow/knowledge/search', params={'query': '合成商品使用指南', 'sku_code': sku_code})
        assert after.status_code == 200 and after.json()['count'] == 0, after.text
    result = {'delivery_id': delivery.id, 'task_id': delivery.task_id, 'product_id': delivery.product_id,
              'sku_id': delivery.sku_id, 'sku_code': sku_code, 'version': document.version,
              'knowledge_id': document.published_knowledge_id, 'checks': [
                  'Product/SKU/task/version一致', '已发布知识检索', '实时价格库存接口',
                  '客服对话待审回流', '撤回后检索为空'], 'real_model_requests': 0,
              'model_mode': 'offline/local-hash'}
    (ROOT / '.runtime/phase5-closure.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))

if __name__ == '__main__': main()
