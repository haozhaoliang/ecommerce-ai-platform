"""按请求传递剩余时间；同步网络调用共享预算，不以后台线程伪装取消。"""
from contextlib import contextmanager
from contextvars import ContextVar
import time

_deadline = ContextVar("agent_deadline", default=None)


@contextmanager
def request_budget(seconds):
    previous = _deadline.get()
    deadline = time.monotonic() + seconds
    token = _deadline.set(min(previous, deadline) if previous is not None else deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining_timeout(limit):
    deadline = _deadline.get()
    remaining = limit if deadline is None else min(limit, deadline - time.monotonic())
    if remaining <= 0:
        raise TimeoutError("请求时间预算已耗尽")
    return remaining
