"""从人工审核表只读构建SFT；按来源会话分组，防止同会话泄漏到不同划分。"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path


def redact(content):
    """确定性脱敏；规则并非匿名化保证，公开前仍需人工抽查。"""
    content = re.sub(r'(?<!\d)1[3-9]\d{9}(?!\d)', '[手机号]', content)
    content = re.sub(r'(?<!\d)\d{15,19}[xX]?(?!\d)', '[证件或卡号]', content)
    content = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[邮箱]', content)
    content = re.sub(r'(?i)(?:sk-|api[_-]?key\s*[:=]\s*)[A-Za-z0-9_-]{8,}', '[凭据]', content)
    return content.strip()


def build(rows, output):
    """只有明确人工审核且结构化角色有效的记录进入数据集，拒绝记录不导出正文。"""
    output.mkdir(parents=True, exist_ok=False)
    splits = {'train': [], 'validation': [], 'test': []}
    seen = set()
    rejected = []
    sources = []
    for row in sorted(rows, key=lambda item: item['id']):
        if row['status'] != 'approved' or not row.get('labeled_by') or not row.get('labeled_at'):
            rejected.append({'id': row['id'], 'reason': 'not_human_approved'})
            continue
        # 修改文本若未同步结构化对话，不能悄悄导出旧答案。
        if row.get('modified_text'):
            rejected.append({'id': row['id'], 'reason': 'modified_text_requires_structured_review'})
            continue
        messages = row.get('conversation_json')
        if isinstance(messages, str):
            messages = json.loads(messages)
        if (not isinstance(messages, list) or len(messages) < 2
                or any(not isinstance(item, dict) or item.get('role') not in ('user', 'assistant')
                       or not isinstance(item.get('content'), str) for item in messages)):
            rejected.append({'id': row['id'], 'reason': 'invalid_messages'})
            continue
        messages = [{'role': item['role'], 'content': redact(item['content'])} for item in messages]
        if (any(not item['content'] for item in messages) or messages[0]['role'] != 'user'
                or messages[-1]['role'] != 'assistant'
                or any(left['role'] == right['role'] for left, right in zip(messages, messages[1:]))):
            rejected.append({'id': row['id'], 'reason': 'invalid_turn_order'})
            continue
        digest = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if digest in seen:
            rejected.append({'id': row['id'], 'reason': 'duplicate'})
            continue
        seen.add(digest)
        group = hashlib.sha256(str(row.get('session_id') or f"record:{row['id']}").encode()).hexdigest()
        bucket = int(group[:8], 16) % 100
        split = 'train' if bucket < 80 else 'validation' if bucket < 90 else 'test'
        splits[split].append({'messages': messages})
        sources.append({'id': row['id'], 'source_message_ids': row.get('source_message_ids'),
                        'reviewed_at': str(row['labeled_at']), 'updated_at': str(row.get('updated_at')),
                        'content_sha256': digest, 'source_group_sha256': group, 'split': split})
    hashes = {}
    for split, samples in splits.items():
        payload = ''.join(json.dumps(sample, ensure_ascii=False) + '\n' for sample in samples)
        (output / f'{split}.jsonl').write_text(payload)
        hashes[split] = hashlib.sha256(payload.encode()).hexdigest()
    version = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    manifest = {'version': version, 'format': 'messages-jsonl', 'split_policy': 'session-sha256-80/10/10-v1',
                'counts': {name: len(items) for name, items in splits.items()}, 'hashes': hashes,
                'sources': sources, 'rejected': rejected, 'trained': False}
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--session-prefix', required=True, help='显式限定来源；合成验收使用phase4-')
    args = parser.parse_args()
    from sqlalchemy import create_engine, text
    engine = create_engine(os.environ['DATABASE_URL'])
    with engine.connect() as connection:
        rows = connection.execute(text('''SELECT id, status, labeled_by, labeled_at, updated_at,
            session_id, source_message_ids, conversation_json, modified_text FROM labeled_conversations
            WHERE status='approved' AND starts_with(session_id, :prefix)'''), {'prefix': args.session_prefix}).mappings().all()
    manifest = build(rows, args.output)
    print(json.dumps({'version': manifest['version'], 'counts': manifest['counts'],
                      'rejected': len(manifest['rejected']), 'trained': False}))


if __name__ == '__main__':
    main()
