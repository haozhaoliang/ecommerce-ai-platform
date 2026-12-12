"""复用已有Provider协议；测试模型只给出明确测试响应，不模拟业务智能。"""
import os

from .store import DomainError
from ..llm.base import LLMDecision, ToolCall

class TestProvider:
    def close(self): pass
    def chat(self,messages,tools):
        return LLMDecision(type='final',content='[离线测试模式] 工程链路可用，当前未调用真实模型。\n\n**现在可以验证的功能**\n\n- 商品面板：搜索、实时计价与虚拟清单\n- 工单面板：转人工登记与员工人工回复\n- 开发者工作台：`链路自检` 与执行轨迹树\n\n> 价格与库存均为合成示例数据；真实模型效果需接入授权Provider后评测。',usage={'total_tokens':0})


class InterviewExcerptProvider(TestProvider):
    """离线演示只摘录指定合成 SKU 的已发布正文，引用仍交由正式 Agent 校验。"""
    sku = 'OFFLINE-THERMOS-500ML'

    def chat(self, messages, tools):
        user = next((item['content'] for item in reversed(messages) if item['role'] == 'user'), '')
        if self.sku not in user.upper():
            return super().chat(messages, tools)
        lookup = next((item.get('result', {}) for item in reversed(messages)
                       if item['role'] == 'tool' and item.get('tool_call_id') == 'interview-search'), None)
        if lookup is None:
            return LLMDecision(type='tool_call', tool_calls=[
                ToolCall('interview-search', 'knowledge_search', {'query': user})
            ])
        evidence = lookup.get('evidence_id')
        if not evidence:
            return LLMDecision(type='final', content='[离线演示] 知识检索暂时失败，请查看执行过程。')
        hit = next((item for item in lookup.get('data', {}).get('items', [])
                    if self.sku in item.get('skus', []) and item.get('citation')), None)
        return LLMDecision(type='tool_call', tool_calls=[ToolCall('interview-finish', 'finish', {
            'answer': '[离线演示 · 知识摘录] ' + (
                hit['content'].strip() if hit else '没有找到该 SKU 的已发布知识，请先在 04 复核并发布。'),
            'answer_kind': 'business',
            'evidence_ids': [evidence],
            'citations': [hit['citation']] if hit else [],
            'complete': bool(hit),
            'gaps': [] if hit else ['published_knowledge_missing'],
        })])


class BudgetedProvider:
    def __init__(self,settings,provider): self.settings,self.provider=settings,provider
    def close(self):
        # 委托内层兼容Provider释放HTTP连接池；测试假Provider无close时静默跳过。
        close=getattr(self.provider,'close',None)
        if close is not None: close()
    def chat(self,messages,tools):
        from .external_budget import reserve,current
        from .. import config
        reservation=reserve(self.settings,[messages,tools],config.LLM_MAX_OUTPUT_TOKENS)
        # 内层异常时不结算：请求可能已发送，保留保守预留防止低估外部消耗。
        result=self.provider.chat(messages,tools)
        usage=(result.usage or {}).get('total_tokens')
        budget_usage=current.get()
        if budget_usage is not None:
            budget_usage.settle(reservation,usage if isinstance(usage,int) and usage>0 else None)
        return result

def make_provider(settings):
    if settings.provider=='mock':
        if os.getenv('CS_INTERVIEW_OFFLINE') == '1' and not settings.allow_paid:
            return InterviewExcerptProvider()
        return TestProvider()
    if not settings.allow_paid: raise DomainError('paid_api_not_authorized',403)
    # 既有配置适配保持凭据分离；实例化不会发出API请求。
    if settings.provider=='ark':
        from ..llm.ark_provider import ArkLLMProvider
        return BudgetedProvider(settings,ArkLLMProvider())
    from ..llm.openai_compatible_provider import TokenPlanProvider,DashScopeStandardProvider,OpenAICompatibleProvider
    return BudgetedProvider(settings,{'token-plan':TokenPlanProvider,'dashscope_standard':DashScopeStandardProvider,'openai_compatible':OpenAICompatibleProvider}[settings.provider]())
