"""兼容Provider配置：仅保留显式计费通道，不在此文件创建Agent或读取业务数据库。"""
import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR=Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR/'.env',override=False)
LLM_PROVIDER=os.getenv('LLM_PROVIDER','mock')
TOKEN_PLAN_BASE_URL='https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1'
DASHSCOPE_STANDARD_BASE_URL='https://dashscope.aliyuncs.com/compatible-mode/v1'
DASHSCOPE_API_KEY=os.getenv('DASHSCOPE_API_KEY','')
DASHSCOPE_STANDARD_API_KEY=os.getenv('DASHSCOPE_STANDARD_API_KEY','')
DASHSCOPE_WORKSPACE_ID=os.getenv('DASHSCOPE_WORKSPACE_ID','')
LLM_API_KEY=os.getenv('LLM_API_KEY','')
LLM_BASE_URL=os.getenv('LLM_BASE_URL','')
LLM_MODEL=os.getenv('LLM_MODEL','qwen3.8-flash')
# 真实长上下文调用（多工具结果）20s不足导致model_api_failed；默认60s，仍受任务Deadline与预算约束。
LLM_TIMEOUT_SECONDS=float(os.getenv('LLM_TIMEOUT_SECONDS','60'))

def _trust_env_flag(raw):
    """项目级HTTP网络策略：''=按Provider默认（Token Plan直连，其余信任环境代理），'0'=忽略环境代理，'1'=信任环境代理。"""
    if raw not in ('', '0', '1'):
        raise ValueError('CS_LLM_HTTP_TRUST_ENV无效，仅允许空、0或1')
    return raw
LLM_HTTP_TRUST_ENV=_trust_env_flag(os.getenv('CS_LLM_HTTP_TRUST_ENV',''))
LOOP_TIMEOUT_SECONDS=LLM_TIMEOUT_SECONDS
LLM_MAX_OUTPUT_TOKENS=int(os.getenv('LLM_MAX_OUTPUT_TOKENS','2048'))
if not 0<LLM_TIMEOUT_SECONDS<=60 or not 1<=LLM_MAX_OUTPUT_TOKENS<=8192:
    raise ValueError('LLM超时/输出Token预算超出允许范围')
ARK_API_KEY=os.getenv('ARK_API_KEY','')
ARK_BASE_URL=os.getenv('ARK_BASE_URL','https://ark.cn-beijing.volces.com/api/v3')
ARK_CHAT_MODEL=os.getenv('ARK_CHAT_MODEL','')
