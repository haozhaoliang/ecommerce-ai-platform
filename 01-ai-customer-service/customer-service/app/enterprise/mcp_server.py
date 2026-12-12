"""FastMCP购买方案比较服务；stdio和HTTP均校验短期签名能力凭据。

该服务计算调用方提供的金额，不宣称输入金额来自真实商品库，不产生交易。
"""
import os,sys
from contextvars import ContextVar
import jwt
from mcp.server.fastmcp import FastMCP
from .settings import Settings
from .commerce import number
from .store import DomainError

capability=ContextVar('mcp_capability',default='')
server=FastMCP('customer-service-business',host='127.0.0.1',port=int(os.getenv('CS_MCP_PORT','8791')),json_response=True,stateless_http=True)

def authorize():
    settings=Settings()
    token=capability.get() if os.getenv('CS_MCP_TRANSPORT')=='http' else os.getenv('CS_MCP_CAPABILITY','')
    try:
        claims=jwt.decode(token,(settings.runtime/'mcp.key').read_text(),algorithms=['HS256'],audience='cs-mcp',issuer='cs-workspace',options={'require':['exp','sub','aud','iss']})
        if 'catalog.read' not in claims.get('permissions',[]): raise ValueError()
    except Exception: raise ValueError('mcp_permission_denied') from None

@server.tool()
def compare_purchase_options(options:list[dict],budget:str)->dict:
    """比较不同虚拟购买方案的金额与预算，返回最便宜的可负担方案；不创建订单。"""
    authorize()
    if not 1<=len(options)<=20 or number(budget)<0: raise ValueError('invalid_options')
    rows=[]
    for option in options:
        if set(option)!={'name','amount'} or not isinstance(option['name'],str) or len(option['name'])>100: raise ValueError('invalid_option')
        amount=number(option['amount'])
        if amount<0: raise ValueError('invalid_amount')
        rows.append({'name':option['name'],'amount':str(amount),'affordable':amount<=number(budget)})
    rows.sort(key=lambda r:number(r['amount']))
    return {'options':rows,'recommended':next((r['name'] for r in rows if r['affordable']),None),'source':'mcp_decimal_on_supplied_inputs','transaction':False}

class AuthorizedHTTP:
    """HTTP传输在SDK路由前认证；凭据通过ContextVar绑定工具调用。"""
    def __init__(self,app): self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.app(scope,receive,send)
        headers=dict(scope['headers']); value=headers.get(b'authorization',b'').decode()
        token=capability.set(value[7:] if value.startswith('Bearer ') else '')
        try:
            try: authorize()
            except ValueError:
                await send({'type':'http.response.start','status':401,'headers':[(b'content-type',b'application/json')]})
                await send({'type':'http.response.body','body':b'{"error":"unauthorized"}'}); return
            await self.app(scope,receive,send)
        finally: capability.reset(token)

if __name__=='__main__':
    if '--http' in sys.argv:
        os.environ['CS_MCP_TRANSPORT']='http'
        import uvicorn
        uvicorn.run(AuthorizedHTTP(server.streamable_http_app()),host='127.0.0.1',port=int(os.getenv('CS_MCP_PORT','8791')),log_level='warning')
    else:
        os.environ['CS_MCP_TRANSPORT']='stdio'; server.run(transport='stdio')
