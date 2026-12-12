#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 9：01候选知识 → 04待审核区的平台侧回流桥接（只读01，写入共享暂存区）。

业务职责：
- 01冻结版 `POST /api/candidates/{cid}/submit` 在 Integrated 模式下固定返回
  `shared_candidate_submission_contract_pending`(503)，且无任何配置开关；
  为保持01源码零改动，候选交付由本平台脚本以【员工用户身份】拉取完成。
- 仅回流员工在01中确认保存的候选（status=pending、trusted=False），
  不上传原始私人聊天；候选进入共享 knowledge_documents 后仍为 pending，
  必须经04人工审核+发布才进入01可信知识快照。

调用链：
  共享 /api/auth/login（员工凭据，环境变量注入）→ token
  → 01 GET /api/candidates（01 Integrated 经共享 /api/auth/me 校验同一 token）
  → 共享 POST /api/commerce-flow/documents（commerce.import 权限，
     Idempotency-Key=cs01-candidate:{候选id}，source_type=01-candidate，
     source_ref=candidate:{id}:owner:{owner}[:ticket:{ticket}]）。

状态变化与异常边界：
- 对01零写入：不调用01任何写接口，候选在01侧状态保持 pending（冻结契约）。
- 幂等：同键重复执行返回 created=False，不产生重复暂存资料；候选内容在01侧
  创建后不可变，同键必然同内容。
- product_code 在共享目录不存在时该候选记为 error 并跳过，不创建任何记录，
  不留半成品；其余候选继续处理。
- 凭据缺失/登录失败/01不可达：响亮失败（非零退出），不静默降级。
- 权限：操作者需同时具备 01 knowledge.candidate（customer_service 角色映射）
  与共享 commerce.import；服务身份无01角色映射，不能也不应用作本桥接身份。

运行：BACKFLOW_USERNAME=... BACKFLOW_PASSWORD=... \
      shared/ai-sale-suite/backend/.venv/bin/python scripts/backflow_01_candidates.py
可选环境变量：BACKFLOW_SHARED_BASE（默认 http://127.0.0.1:8004）、
BACKFLOW_CS_BASE（默认 http://127.0.0.1:8000）、BACKFLOW_CANDIDATE_ID（只处理指定候选）。
"""
import json
import os
import sys

import httpx

SHARED_BASE = os.environ.get('BACKFLOW_SHARED_BASE', 'http://127.0.0.1:8004').rstrip('/')
CS_BASE = os.environ.get('BACKFLOW_CS_BASE', 'http://127.0.0.1:8000').rstrip('/')
USERNAME = os.environ.get('BACKFLOW_USERNAME', '')
PASSWORD = os.environ.get('BACKFLOW_PASSWORD', '')
ONLY_CANDIDATE = os.environ.get('BACKFLOW_CANDIDATE_ID', '')


def main() -> int:
    if not USERNAME or not PASSWORD:
        print('错误：必须通过 BACKFLOW_USERNAME / BACKFLOW_PASSWORD 提供员工凭据（不接受硬编码）。', file=sys.stderr)
        return 2
    with httpx.Client(timeout=30, trust_env=False) as client:
        login = client.post(f'{SHARED_BASE}/api/auth/login', json={'username': USERNAME, 'password': PASSWORD})
        if login.status_code != 200:
            print(f'错误：共享后端登录失败 {login.status_code}: {login.text[:200]}', file=sys.stderr)
            return 2
        token = login.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}
        listing = client.get(f'{CS_BASE}/api/candidates', headers=headers)
        if listing.status_code != 200:
            print(f'错误：读取01候选失败 {listing.status_code}: {listing.text[:200]}', file=sys.stderr)
            return 2
        rows = listing.json()
        results = []
        for row in rows:
            data = row.get('data', {})
            if data.get('status') != 'pending':
                continue
            if ONLY_CANDIDATE and row['id'] != ONLY_CANDIDATE:
                continue
            source_ref = f"candidate:{row['id']}:owner:{row.get('owner', '')}"
            if data.get('source_ticket'):
                source_ref += f":ticket:{data['source_ticket']}"
            payload = {
                'product_code': data.get('product_code', ''),
                'title': data.get('title', ''),
                'content': data.get('content', ''),
                'source_type': '01-candidate',
                'source_ref': source_ref,
            }
            response = client.post(f'{SHARED_BASE}/api/commerce-flow/documents', json=payload,
                                   headers=headers | {'Idempotency-Key': f"cs01-candidate:{row['id']}"})
            if response.status_code == 200:
                body = response.json()
                results.append({'candidate_id': row['id'], 'document_id': body['id'],
                                'status': body['status'], 'created': body.get('created', False)})
            else:
                results.append({'candidate_id': row['id'], 'error': response.status_code,
                                'detail': response.text[:200]})
        summary = {'source': '01-candidates', 'operator': USERNAME, 'processed': len(results),
                   'created': sum(1 for r in results if r.get('created')),
                   'duplicates': sum(1 for r in results if r.get('created') is False),
                   'errors': sum(1 for r in results if 'error' in r), 'results': results}
        print(json.dumps(summary, ensure_ascii=False))
        return 1 if summary['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
