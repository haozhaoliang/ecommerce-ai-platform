# -*- coding: utf-8 -*-
"""Stage 11：门户只读汇聚 02 用量台账的契约测试（临时目录合成数据，零网络）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'portal'))

from server import collect_02_usage, collect_budget, _budget_02_entry


def write_ledger(root, entries):
    path = root / '.runtime' / 'llm-usage-02.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(json.dumps(e, ensure_ascii=False) for e in entries), encoding='utf-8')
    return path


def test_no_ledger_reported_truthfully(tmp_path):
    assert collect_02_usage(tmp_path) is None
    entry = _budget_02_entry(tmp_path)
    assert entry['kind'] == 'no-ledger' and entry['ledgers'] == []


def test_ledger_aggregated_by_mode(tmp_path):
    write_ledger(tmp_path, [
        {'mode': 'offline', 'total_tokens': 0, 'operation': 'plan_topics'},
        {'mode': 'offline', 'total_tokens': 0, 'operation': 'write_draft'},
        {'mode': 'real', 'total_tokens': 18, 'operation': 'plan_topics'},
        {'mode': 'unknown', 'total_tokens': 999},  # 非法 mode 不计入，不虚构
    ])
    (tmp_path / '.runtime' / 'llm-usage-02.jsonl').open('a').write('not-json\n')
    result = collect_02_usage(tmp_path)
    assert result['by_mode'] == {'offline': {'requests': 2, 'actual_tokens': 0},
                                 'real': {'requests': 1, 'actual_tokens': 18}}
    assert result['entries'] == 3
    entry = _budget_02_entry(tmp_path)
    assert entry['kind'] == 'file-ledger' and entry['mode'] == 'offline+real'


def test_collect_budget_shape(tmp_path):
    write_ledger(tmp_path, [{'mode': 'offline', 'total_tokens': 0}])
    budget = collect_budget(tmp_path)
    assert len(budget['projects']) == 8
    entry02 = next(p for p in budget['projects'] if p['id'] == '02')
    assert entry02['ledgers'][0]['by_mode']['offline']['requests'] == 1
    # 其余项目机制标注保持只读事实，不受 02 台账影响。
    assert next(p for p in budget['projects'] if p['id'] == '01')['kind'] == 'file-ledger'
