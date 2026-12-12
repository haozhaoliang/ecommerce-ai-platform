"""Round5d回归：终态任务恢复请求明确拒绝（409），不再静默无操作误导用户。"""
import time
from fastapi.testclient import TestClient
from app.enterprise.api import create_app
from app.enterprise.application import Application
from app.enterprise.settings import Settings


def _client(tmp_path):
    app = Application(Settings(runtime=tmp_path, demo=True))
    return TestClient(create_app(app))


def _headers(c):
    r = c.post('/api/auth/login', json={'username': 'demo-customer', 'password': 'local-demo-only-2026'})
    assert r.status_code == 200
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


def test_recover_terminal_task_rejected_with_guidance(tmp_path):
    with _client(tmp_path) as c:
        h = _headers(c)
        sid = c.post('/api/sessions', json={}, headers=h).json()['id']
        # 客户身份使用默认hybrid_auto模式（reactive/deliberative仅开发者可用）
        tid = c.post('/api/tasks', json={'session': sid, 'message': '你好'}, headers=h).json()['id']
        status = None
        for _ in range(60):
            tasks = c.get('/api/tasks', headers=h).json()
            status = next(t['data']['status'] for t in tasks if t['id'] == tid)
            if status in {'completed', 'failed', 'cancelled'}:
                break
            time.sleep(0.1)
        assert status in {'completed', 'failed', 'cancelled'}
        r = c.post('/api/tasks/' + tid + '/recover', headers=h)
        assert r.status_code == 409
        assert r.json()['error'] == 'task_already_finished'
        # 终态任务仍允许重新生成（新任务留痕，不删除旧回答）
        r2 = c.post('/api/tasks/' + tid + '/regenerate', headers=h)
        assert r2.status_code == 200 and r2.json()['id'] != tid
