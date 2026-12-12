"""第三轮稳定性回归：多操作数减法折叠、错误纠正引导、任务级deadline校验。"""
import pytest
from app.enterprise.commerce import calculate
from app.enterprise.store import DomainError
from app.enterprise.prompts import ERROR_GUIDANCE
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal, PERMISSIONS


def test_subtract_left_fold_and_operation_limits():
    # 多操作数减法左结合折叠：300-89-89-89=33，避免模型无效拆分重试。
    assert calculate('subtract', ['300', '89', '89', '89'])['result'] == '33'
    assert calculate('subtract', ['10', '2.5'])['result'] == '7.5'
    assert calculate('add', ['5'])['result'] == '5'
    assert calculate('multiply', ['7'])['result'] == '7'
    for op, values in [('subtract', ['5']), ('divide', ['89', '10', '2']),
                       ('ratio', ['1', '2', '3']), ('ceil_divide', ['9', '2', '1'])]:
        with pytest.raises(DomainError) as e:
            calculate(op, values)
        assert e.value.code == 'invalid_operation'
    with pytest.raises(DomainError) as e:
        calculate('subtract', [])
    assert e.value.code == 'invalid_operands'


def test_error_guidance_covers_operation_mismatch():
    # 错误引导必须给出可执行纠正（divide派生单价），而非仅报错码。
    assert 'invalid_operation' in ERROR_GUIDANCE
    assert 'divide' in ERROR_GUIDANCE['invalid_operation']
    assert 'invalid_operands' in ERROR_GUIDANCE


def test_new_task_deadline_validation(tmp_path):
    app = Application(Settings(runtime=tmp_path, demo=True))
    try:
        p = Principal('dev', 'developer', frozenset(PERMISSIONS['developer']), 't')
        sid = app.store.create('session', p.id, {'title': 's'})['id']
        for bad in (0, 301, -5):
            with pytest.raises(DomainError) as e:
                app.new_task(p, sid, 'hi', deadline_seconds=bad)
            assert e.value.code == 'invalid_deadline'
        task = app.new_task(p, sid, 'hi', deadline_seconds=120)
        assert task['data']['deadline_seconds'] == 120
    finally:
        app.close()
