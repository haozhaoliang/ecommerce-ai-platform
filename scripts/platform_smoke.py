#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""平台统一只读冒烟检查（Stage 11 工程化完善）。

业务职责：对已启动的平台服务做一轮轻量 HTTP 存活与关键契约检查，输出统一
结果表并落盘 .runtime/platform-smoke.json；不启动/停止任何服务，不写业务数据，
不调用模型接口。与门户 /api/services 使用同一端口约定（Stage 0）。

检查项：
- 各子应用前后端健康探测（同门户 probe 语义）；
- 门户 /api/status、/api/budget JSON 契约；
- 共享后端鉴权守卫：未登录访问 catalog 搜索必须 401（服务在线时才检查）；
- 07 网关 /api/health（在线时才检查）。

用法：python3 scripts/platform_smoke.py [--require 01,02,shared,portal]
退出码：0=全部必选服务可用且契约通过；1=存在失败。未列入 --require 的服务
stopped 不计失败，只如实报告。
"""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
# 与 portal/server.py 保持一致的端口约定；shared/portal 为平台级服务。
BACKENDS = {
    '01': (8000, '/health'), '02': (8002, '/health'), '03': (8003, '/api/health'),
    'shared': (8004, '/health'), '07': (8007, '/api/health'),
}
FRONTENDS = {'portal': 3000, '02': 3002, '03': 3003, '04': 3004, '05': 3005,
             '06': 3006, '07': 3007, '08': 3008}


def probe(url, timeout=3):
    """返回 (状态, 详情)；状态∈available/stopped/error，详情为 HTTP 码或原因。"""
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=timeout) as response:
            return 'available', response.status
    except HTTPError as exc:
        return 'error', exc.code
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, 'reason', exc)
        text = str(reason)
        return ('stopped' if 'refused' in text.lower() else 'error'), text


def get_json(url, timeout=3):
    with build_opener(ProxyHandler({})).open(url, timeout=timeout) as response:
        return json.loads(response.read(262144))


def run_smoke():
    """执行全部只读检查，返回结构化结果（不做任何写操作）。"""
    results = []

    def add(name, status, detail=''):
        results.append({'check': name, 'status': status, 'detail': str(detail)})

    for name, (port, path) in BACKENDS.items():
        status, detail = probe(f'http://127.0.0.1:{port}{path}')
        add(f'backend:{name}', status, detail)
    for name, port in FRONTENDS.items():
        status, detail = probe(f'http://127.0.0.1:{port}/')
        add(f'frontend:{name}', status, detail)

    # 门户契约：services 列表覆盖 8 个项目；budget 只读汇聚含 projects 字段。
    if next(r['status'] for r in results if r['check'] == 'frontend:portal') == 'available':
        try:
            services = get_json('http://127.0.0.1:3000/api/status')
            ok = isinstance(services, list) and len(services) == 8
            add('contract:portal-status', 'available' if ok else 'error',
                f'{len(services) if isinstance(services, list) else "?"} projects')
            budget = get_json('http://127.0.0.1:3000/api/budget')
            ok = isinstance(budget.get('projects'), list) and len(budget['projects']) == 8
            add('contract:portal-budget', 'available' if ok else 'error', 'projects=8' if ok else 'bad shape')
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            add('contract:portal-status', 'error', exc)

    # 共享后端鉴权守卫：未登录必须 401（401 属预期，记为通过）。
    if next(r['status'] for r in results if r['check'] == 'backend:shared') == 'available':
        status, detail = probe('http://127.0.0.1:8004/api/catalog/products/search?query=smoke')
        add('contract:shared-auth-401', 'available' if detail == 401 else 'error',
            f'HTTP {detail}（预期 401）')

    return results


def main():
    parser = argparse.ArgumentParser(description='平台统一只读冒烟检查')
    parser.add_argument('--require', default='', help='必须 available 的服务名，逗号分隔')
    args = parser.parse_args()
    required = {name.strip() for name in args.require.split(',') if name.strip()}

    results = run_smoke()
    failures = []
    for row in results:
        name = row['check'].split(':', 1)[1]
        if row['status'] == 'error' and row['check'].startswith('contract:'):
            failures.append(row['check'])
        if name in required and row['status'] != 'available':
            failures.append(row['check'])
    report = {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
              'required': sorted(required), 'results': results, 'failures': failures}
    out = ROOT / '.runtime' / 'platform-smoke.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    width = max(len(row['check']) for row in results)
    for row in results:
        print(f"{row['check']:<{width}}  {row['status']:<10} {row['detail']}")
    print(f"\n结果已写入 {out}")
    if failures:
        print('失败项: ' + ', '.join(failures))
        return 1
    print('冒烟通过（未列入 --require 的 stopped 服务不计失败）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
