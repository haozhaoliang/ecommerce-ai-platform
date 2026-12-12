"""训练数据隔离与门户状态分类的离线契约测试。"""
import importlib.util
from pathlib import Path
from urllib.error import URLError
import errno

ROOT = Path(__file__).resolve().parents[1]


def module(path):
    spec = importlib.util.spec_from_file_location('test_target', ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_review_redaction_dedup_split(tmp_path):
    prepare = module('08-model-finetuning/prepare_sft.py')
    rows = []
    for number in range(40):
        rows.append({'id': number, 'status': 'approved', 'labeled_by': 'synthetic-reviewer',
                     'labeled_at': '2026-12-04', 'session_id': f'synthetic-{number // 2}',
                     'conversation_json': [{'role': 'user', 'content': f'问题{number} 联系13800138000'},
                                           {'role': 'assistant', 'content': f'回复{number}'}]})
    rows.append(dict(rows[0], id=41))
    rows.append(dict(rows[1], id=42, status='pending'))
    manifest = prepare.build(rows, tmp_path / 'dataset')
    assert sum(manifest['counts'].values()) == 40
    assert len(manifest['rejected']) == 2
    groups = {}
    for source in manifest['sources']:
        group = source['source_group_sha256']
        assert groups.setdefault(group, source['split']) == source['split']
    assert all('13800138000' not in path.read_text() for path in (tmp_path / 'dataset').glob('*.jsonl'))


def test_portal_refused_is_stopped(monkeypatch):
    portal = module('portal/server.py')
    class Refused:
        def open(self, *args, **kwargs):
            raise URLError(ConnectionRefusedError(errno.ECONNREFUSED, 'offline'))
    monkeypatch.setattr(portal, 'build_opener', lambda *args: Refused())
    assert portal.probe('http://127.0.0.1:9999') == 'stopped'


def test_portal_not_green_for_backend_only(monkeypatch):
    portal = module('portal/server.py')
    monkeypatch.setattr(portal, 'probe', lambda url, expect_json=False: 'available' if expect_json else 'stopped')
    assert portal.check((5, 8004, '/health'))['status'] == 'stopped'


def test_evaluation_reports_actual_samples():
    evaluator = module('08-model-finetuning/evaluate_predictions.py')
    result = evaluator.evaluate([{'reference': '保修一年', 'prediction': '保修一年'},
                                 {'reference': '零库存', 'prediction': '有货'}])
    assert result['samples'] == 2 and result['exact_match'] == 0.5
