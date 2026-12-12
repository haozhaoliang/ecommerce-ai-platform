"""外部调用统一硬预算：LLM、Embedding、Reranker共享调用数与保守Token预留。

最终收尾轮新增：跨进程累计台账（CumulativeLedger）与真实Usage结算（settle）。
台账JSON原子落盘，硬上限只能收紧不能放宽；提供方Usage缺失时保留保守预留，
绝不释放"已发送但用量未知"的预算，防止跨进程/新报告重置累计额度。
"""
import json,os
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from .store import DomainError

@dataclass
class Usage:
    max_calls:int
    max_tokens:int
    calls:int=0
    reserved_tokens:int=0
    actual_tokens:int=0
    ledger:object=None
    def reserve(self,tokens):
        if self.calls+1>self.max_calls or self.reserved_tokens+tokens>self.max_tokens: raise DomainError('external_budget_exhausted',429)
        if self.ledger is not None: self.ledger.reserve(tokens)
        self.calls+=1; self.reserved_tokens+=tokens
        return tokens
    def settle(self,reservation,actual):
        """按提供方真实usage结算本次预留；actual缺失/非正整数时保留保守预留。"""
        if not isinstance(actual,int) or isinstance(actual,bool) or actual<=0 or not isinstance(reservation,int): return
        self.reserved_tokens=max(0,self.reserved_tokens+actual-reservation)
        self.actual_tokens+=actual
        if self.ledger is not None: self.ledger.settle(reservation,actual)

class CumulativeLedger:
    """跨进程累计预算台账：requests/reserved_tokens/actual_tokens持久累计。

    新进程以相同路径重建时读取既有计数与上限；上限取min(参数,已落盘值)，
    因此重复运行或放宽参数都不能突破首次设定的硬上限。写入用tmp+rename原子替换。
    """
    def __init__(self,path,max_requests=60,max_estimated_tokens=300000):
        self.path=Path(path); data={}
        if self.path.exists(): data=json.loads(self.path.read_text())
        self.max_requests=min(max_requests,data.get('max_requests',max_requests))
        self.max_estimated_tokens=min(max_estimated_tokens,data.get('max_estimated_tokens',max_estimated_tokens))
        self.requests=data.get('requests',0)
        self.reserved_tokens=data.get('reserved_tokens',0)
        self.actual_tokens=data.get('actual_tokens',0)
        self._save()
    def _save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_name(self.path.name+'.tmp')
        tmp.write_text(json.dumps(self.snapshot(),ensure_ascii=False,indent=2))
        os.replace(tmp,self.path)
    def snapshot(self):
        return {'max_requests':self.max_requests,'max_estimated_tokens':self.max_estimated_tokens,
                'requests':self.requests,'reserved_tokens':self.reserved_tokens,'actual_tokens':self.actual_tokens}
    def reserve(self,tokens):
        if self.requests+1>self.max_requests or self.reserved_tokens+tokens>self.max_estimated_tokens:
            raise DomainError('external_budget_exhausted',429)
        self.requests+=1; self.reserved_tokens+=tokens; self._save()
        return tokens
    def settle(self,reservation,actual):
        if not isinstance(actual,int) or isinstance(actual,bool) or actual<=0 or not isinstance(reservation,int): return
        self.reserved_tokens=max(0,self.reserved_tokens+actual-reservation)
        self.actual_tokens+=actual; self._save()

current=ContextVar('external_budget',default=None)
_ledger=None

def attach_ledger(ledger):
    """把累计台账挂到当前进程；返回旧值便于finally恢复。None表示卸载。"""
    global _ledger
    prev=_ledger; _ledger=ledger; return prev

@contextmanager
def budget(max_calls=24,max_tokens=64000):
    """嵌套应用服务复用同一预算，避免查询增强或分块建立旁路。"""
    existing=current.get()
    if existing is not None:
        yield existing; return
    value=Usage(max_calls,max_tokens,ledger=_ledger); token=current.set(value)
    try: yield value
    finally: current.reset(token)
def reserve(settings,content,output_tokens=0):
    if not settings.allow_paid: raise DomainError('paid_api_not_authorized',403)
    usage=current.get()
    if usage is None: raise DomainError('external_budget_context_required',403)
    # 对中文/JSON使用字节除2的保守估计；不是提供方精确账单。
    estimate=len(str(content).encode('utf-8'))//2+output_tokens+1
    return usage.reserve(estimate)
