"""MCP SDK连接适配器：真实发现、Schema校验、受控本地服务和有界调用。"""
import asyncio,json,os,secrets,sys
from datetime import datetime,timezone,timedelta
import jwt
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client
from jsonschema import validate
from .store import DomainError
from ..budget import remaining_timeout


def token_for(settings,principal):
    principal.require('catalog.read'); path=settings.runtime/'mcp.key'
    try:
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as f: f.write(secrets.token_hex(32))
    except FileExistsError: pass
    return jwt.encode({'sub':principal.id,'aud':'cs-mcp','iss':'cs-workspace','permissions':['catalog.read'],'exp':datetime.now(timezone.utc)+timedelta(minutes=2)},path.read_text(),algorithm='HS256')

async def exchange(session,operation,tool,arguments):
    await session.initialize(); found=await session.list_tools()
    schemas=[{'name':t.name,'description':t.description,'parameters':t.inputSchema} for t in found.tools]
    if operation=='discover': return {'tools':schemas,'source':'mcp_sdk_discovery'}
    spec=next((t for t in found.tools if t.name==tool),None)
    if spec is None: raise DomainError('mcp_tool_not_found',422)
    validate(arguments,spec.inputSchema)
    result=await session.call_tool(tool,arguments=arguments)
    if result.isError: raise DomainError('mcp_tool_error',502)
    data=result.structuredContent
    if data is None: data=json.loads(''.join(getattr(c,'text','') for c in result.content))
    return {'tool':tool,'data':data,'source':'mcp_sdk_call'}

async def call(settings,principal,operation='call',transport='stdio',tool='compare_purchase_options',arguments=None):
    token=token_for(settings,principal)
    if transport=='stdio':
        # 不把LLM、LangSmith或共享Token传给MCP子进程。
        env={k:os.environ[k] for k in ['PATH','SYSTEMROOT','TMPDIR'] if k in os.environ}
        env.update(CS_RUNTIME_DIR=str(settings.runtime),CS_MCP_CAPABILITY=token,CS_MODE='standalone',LLM_PROVIDER='mock')
        params=StdioServerParameters(command=sys.executable,args=['-m','app.enterprise.mcp_server'],env=env,cwd=str(__import__('pathlib').Path(__file__).resolve().parents[2]))
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session: return await exchange(session,operation,tool,arguments or {})
    if transport!='http': raise DomainError('invalid_mcp_transport',422)
    # 地址由部署配置指定，模型和浏览器不能提交任意URL/命令。
    url='http://127.0.0.1:'+os.getenv('CS_MCP_PORT','8791')+'/mcp'
    async with streamablehttp_client(url,headers={'Authorization':'Bearer '+token},timeout=8,sse_read_timeout=8) as (read,write,_):
        async with ClientSession(read,write) as session: return await exchange(session,operation,tool,arguments or {})

def call_sync(settings,principal,**kwargs):
    async def bounded():
        return await asyncio.wait_for(call(settings,principal,**kwargs),timeout=remaining_timeout(15))
    try: return asyncio.run(bounded())
    except DomainError: raise
    except Exception: raise DomainError('mcp_connection_or_call_failed',502) from None
