"""就绪检查及真实验收预算的确定性回归。"""
import json
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from platform_readiness import KNOWN_SKU, SCHEMA, inspect_database, service_checks
from interview_real_acceptance import Budget, CAPS, DESTINATIONS


class Cursor:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def execute(self, *args):
        self.calls.append(args)
        self.current = next(self.responses)

    def fetchone(self):
        return self.current

    def fetchall(self):
        return self.current


def test_readiness_blocks_missing_migration_and_role():
    fields = [(table, name) for table, names in SCHEMA.items() for name in names
              if (table, name) != ('quizzes', 'review_status')]
    cursor = Cursor(('ecommerce_ai', 100), fields, (False,))
    schema, role = inspect_database(cursor, 100)
    assert schema[2] == role[2] == 'blocked'
    assert 'quizzes.review_status' in schema[3]
    assert all(query[0].lower().lstrip().startswith('select') for query in cursor.calls)


def test_readiness_is_not_a_model_or_asset_write():
    calls = []

    def fetch(port, route, *, token=None, body=None):
        calls.append((port, route))
        if body:
            return {'access_token': 'test-token',
                    'user': {'username': body['username'],
                             'permissions': ['asset.deliver', 'asset.register', 'materials.read',
                                             'materials.write', 'catalog.read']}}
        if route.endswith('/status'):
            return {'configured': False}
        return {'items': [{'sku': KNOWN_SKU}]}

    checks = service_checks({'SERVICE_CONTENT02_PASSWORD': 'test-password-02',
                             'SERVICE_LIVECLIP03_PASSWORD': 'test-password-03'}, fetch)
    assert ('05', '素材存储', 'blocked', '共享后端报告存储未配置。') in checks
    assert any(row[:3] == ('03', '交付弹窗搜索', 'ready') for row in checks)
    assert 'test-token' not in repr(checks) and 'test-password' not in repr(checks)
    assert calls == [(8004, '/api/auth/login'), (8004, '/api/auth/login'),
                     (8004, '/api/materials/status'), (8003, f'/api/delivery/skus?query={KNOWN_SKU}')]


def test_real_budget_is_persistent_counts_before_send_and_blocks_other_channels(tmp_path):
    path = tmp_path / 'requests.jsonl'
    budget = Budget(path, 'asr')
    host, route = next(pair for pair, channel in DESTINATIONS.items() if channel == 'asr')
    request = SimpleNamespace(url=f'https://{host}{route}', method='POST')
    for _ in range(CAPS['asr']):
        budget.before_send(request)
    with pytest.raises(RuntimeError, match='预算'):
        Budget(path, 'asr').before_send(request)
    with pytest.raises(RuntimeError, match='白名单'):
        Budget(path, 'chat').before_send(request)
    with pytest.raises(RuntimeError, match='白名单'):
        budget.before_send(SimpleNamespace(url='https://example.com/not-allowed', method='POST'))
    assert [json.loads(line)['attempt'] for line in path.read_text().splitlines()] == [1, 2]
