"""显式商品范围应在改写和排序之前生效。"""
import pytest

from app.enterprise.rag import HashEmbedding, RAG


def test_explicit_scope_survives_rewrite_and_fails_closed(tmp_path):
    rag=RAG(tmp_path,HashEmbedding())
    shared={'version':1,'status':'published','verified':True,'audience':'public','source':'synthetic://test'}
    rag.build([
        dict(shared,id='a',title='合成甲',content='保温杯容量500毫升。',skus=['TEST-A']),
        dict(shared,id='b',title='合成乙',content='保温杯容量700毫升。',skus=['TEST-B']),
    ])
    def rewrite(mode,query):
        return ['TEST-B 保温杯容量700毫升']
    assert not rag.search('保温杯容量','customer',sku_code='TEST-NOT-FOUND',
                          enhancement='rewrite',enhance=lambda *_: pytest.fail('空范围禁止调用改写'))['items']
    response=rag.search('保温杯容量','customer',sku_code='test-a',enhancement='rewrite',enhance=rewrite)
    assert [row['document_id'] for row in response['items']]==['a']
    assert response['trace']['sku_scoped']
    assert not rag.search('TEST-B 保温杯容量','customer',sku_code='TEST-A')['items']
