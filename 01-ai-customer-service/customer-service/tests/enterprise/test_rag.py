"""检索必须在返回前执行状态、版本及ACL检查。"""
import pytest
from app.enterprise.rag import RAG,HashEmbedding
from app.enterprise.store import DomainError
DOCS=[{'id':'coffee','version':1,'title':'冲泡','content':'挂耳咖啡使用热水冲泡。建议使用90度热水。','status':'published','verified':True,'audience':'public','source':'synthetic://guide'},{'id':'staff','version':1,'title':'内部流程','content':'内部客服先检查工单归属。','status':'published','verified':True,'audience':'employee','source':'synthetic://staff'},{'id':'draft','version':1,'title':'草稿','content':'未审核不能检索。','status':'pending','verified':False,'audience':'public','source':'synthetic://draft'}]
def test_acl_withdraw_and_restart(tmp_path):
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DOCS)
    result=rag.search('咖啡如何冲泡','customer')
    assert result['items'] and all(x['document_id']=='coffee' for x in result['items'])
    assert result['trace']['dense'] and result['trace']['sparse'] and result['trace']['fusion']=='rrf'
    assert RAG(tmp_path,HashEmbedding()).search('咖啡','customer')['items']
    rag.build([{**d,'status':'withdrawn'} if d['id']=='coffee' else d for d in DOCS])
    assert rag.search('咖啡','customer')['items']==[]
    assert rag.search('内部工单','employee')['items']
def test_snapshot_tamper_fails_closed(tmp_path):
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DOCS)
    current=(tmp_path/'CURRENT').read_text(); (tmp_path/current/'chunks.json').write_text('[]')
    with pytest.raises(DomainError): rag.search('咖啡','customer')
def test_enhancements(tmp_path):
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DOCS); calls=[]
    def enhance(mode,query): calls.append(mode); return ['挂耳咖啡冲泡']
    for mode in ['rewrite','multi_query','hyde']:
        r=rag.search('怎么喝','customer',enhancement=mode,enhance=enhance)
        assert r['items'] and r['trace']['enhancement']==mode
    assert calls==['rewrite','multi_query','hyde']

def test_employee_role_without_internal_permission_cannot_read_internal(tmp_path):
    from app.enterprise.application import Application
    from app.enterprise.settings import Settings
    from app.enterprise.security import Principal,PERMISSIONS
    app=Application(Settings(runtime=tmp_path))
    principal=Principal('restricted','employee',frozenset(PERMISSIONS['customer']))
    hits=app.knowledge(principal,'内部工单处理规范')['items']
    assert all(h['audience']=='public' for h in hits)
