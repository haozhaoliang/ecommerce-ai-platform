"""本地业务就绪检查，区分 HTTP 存活、数据库契约与实际业务入口。

启动器在服务健康后调用本模块。检查使用原库的只读事务、固定回环地址及已有
服务身份。报告只包含白名单状态和可操作的错误项，不包含响应正文或身份凭据。
"""
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from .platform_smoke import run_smoke
else:
    from platform_smoke import run_smoke

SCHEMA = {
    'knowledge_documents': ('dedup_key',),
    'conversation_events': ('dedup_key',),
    'quiz_attempts': ('owner_user_id',),
    'quizzes': ('review_status', 'reviewed_by', 'reviewed_at', 'product_code', 'source_refs', 'generation_mode'),
    'generated_deliveries': ('asset_ids', 'document_id', 'payload_digest'),
}
KNOWN_SKU = 'DEMO-THERMOS-500ML'


def inspect_database(cur, expected_start, username="admin"):
    """检查曾导致页面 500 的实际字段，并读取 指定账号 的 01 角色映射。"""
    cur.execute('select current_database(), extract(epoch from pg_postmaster_start_time())')
    name, started_at = cur.fetchone()
    if name != 'ecommerce_ai' or abs(float(started_at) - expected_start) > 2:
        return [
            ('04/05/06', '共享库结构', 'blocked', '数据库与本地启动器目标不一致。'),
            ('01', '指定账号 客服角色', 'blocked', '共享库身份尚未核对。'),
        ]
    cur.execute(
        "select table_name,column_name from information_schema.columns "
        "where table_schema='public' and table_name=any(%s)",
        (list(SCHEMA),),
    )
    actual = set(cur.fetchall())
    missing = [f'{table}.{column}' for table, columns in SCHEMA.items()
               for column in columns if (table, column) not in actual]
    cur.execute("""select exists(
        select 1 from users u join rbac_user_roles ur on u.id=ur.user_id
        join rbac_roles r on r.id=ur.role_id
        where u.username=%s and u.is_active
        and r.name in ('customer_service','customer','ai_engineer')
    )""", (username,))
    cs_mapping = cur.fetchone()[0]
    return [
        ('04/05/06', '共享库结构', 'blocked' if missing else 'ready',
         '缺少字段 ' + '、'.join(missing) if missing else '关键审核、出题和交付字段齐全。'),
        ('01', '指定账号 客服角色', 'ready' if cs_mapping else 'blocked',
         '已有 01 角色映射。' if cs_mapping else '指定账号 缺少 01 显式角色映射。'),
    ]


def database_checks(config, pg_data):
    import psycopg2

    if (config.get('ECOMMERCE_DB_HOST'), config.get('ECOMMERCE_DB_PORT'),
            config.get('ECOMMERCE_DB_NAME')) != ('127.0.0.1', '5432', 'ecommerce_ai'):
        return [('04/05/06', '共享库结构', 'blocked', '请核对本库启动配置。')]
    try:
        expected_start = int((pg_data / 'postmaster.pid').read_text().splitlines()[2])
        with psycopg2.connect(host='127.0.0.1', port=5432, dbname='ecommerce_ai',
                              user=config['ECOMMERCE_DB_USER'], password=config['ECOMMERCE_DB_PASSWORD'],
                              connect_timeout=4, options='-c default_transaction_read_only=on -c statement_timeout=4000') as db:
            with db.cursor() as cur:
                return inspect_database(cur, expected_start, config.get("ECOMMERCE_LOCAL_USERNAME", "admin"))
    except (psycopg2.Error, OSError, IndexError, KeyError, ValueError):
        return [('04/05/06', '共享库结构', 'blocked', '无法只读核对本机数据库和权限结构。')]


def request_json(port, route, *, token=None, body=None):
    opener = build_opener(ProxyHandler({}))
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if body is not None:
        headers['Content-Type'] = 'application/json'
    data = json.dumps(body).encode() if body is not None else None
    req = Request(f'http://127.0.0.1:{port}{route}', data=data, headers=headers)
    with opener.open(req, timeout=5) as response:
        return json.loads(response.read(262144))


def service_checks(config, fetch=request_json):
    """只登录已有服务身份，检查 05 配置和真实 03 转发；无素材写入请求。"""
    results = []
    for project, account, variable in (
        ('02', 'svc-content02', 'SERVICE_CONTENT02_PASSWORD'),
        ('03', 'svc-liveclip03', 'SERVICE_LIVECLIP03_PASSWORD'),
    ):
        try:
            password = config.get(variable)
            if not password:
                results.append((project, '交付身份', 'blocked', f'缺少 {variable}。'))
                continue
            login = fetch(8004, '/api/auth/login', body={'username': account, 'password': password})
            if login['user']['username'] != account or not login['access_token']:
                raise ValueError()
            if project == '03':
                perms = set(login['user']['permissions'])
                if not {'catalog.read', 'materials.read', 'materials.write', 'asset.register'} <= perms:
                    results.append((project, '交付身份', 'blocked', '03 服务身份缺少目录或素材交付权限。'))
                    continue
                storage = fetch(8004, '/api/materials/status', token=login['access_token'])
                results.append(('05', '素材存储', 'ready' if storage.get('configured') is True else 'blocked',
                                '共享后端报告存储已配置。' if storage.get('configured') is True
                                else '共享后端报告存储未配置。'))
                found = fetch(8003, f'/api/delivery/skus?query={KNOWN_SKU}')
                matches = sum(item.get('sku') == KNOWN_SKU for item in found['items'])
                results.append(('03', '交付弹窗搜索', 'ready' if matches == 1 else 'blocked',
                                '目标合成 SKU 可由 03 搜到。' if matches == 1
                                else f'03 目录未返回唯一的 {KNOWN_SKU}。'))
            else:
                perms = set(login['user']['permissions'])
                allowed = {'asset.deliver', 'asset.register'} <= perms
                results.append((project, '交付身份', 'ready' if allowed else 'blocked',
                                '02 服务身份具备交付权限。' if allowed else '02 服务身份缺少交付权限。'))
        except HTTPError as error:
            results.append((project, '交付预检', 'blocked', f'本机接口返回 HTTP {error.code}。'))
        except (URLError, OSError, ValueError, KeyError, TypeError):
            results.append((project, '交付预检', 'blocked', '本机服务或接口契约不可用。'))

    gateway_key = any(config.get(name) for name in (
        'MCP_CUSTOMER_SERVICE_API_KEY', 'MCP_WRITING_ASSISTANT_API_KEY',
    ))
    results.append(('07', '网关项目凭据', 'unchecked' if gateway_key else 'warning',
                    '已设置项目凭据，受保护入口需单独验证。' if gateway_key else '未配置项目凭据，管理页仍可打开。'))
    results.append(('08', '训练运行方式', 'manual', '工作台可打开，训练和评估单独运行。'))
    return results


def write_report(config, pg_data, output):
    """原子发布一次就绪报告，门户保留生成时间供读者核对。"""
    checks = database_checks(config, pg_data) + service_checks(config)
    http = run_smoke()
    rows = [dict(project=project, name=name, state=state, detail=detail)
            for project, name, state, detail in checks]
    report = {'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'checks': rows, 'http': http}
    output.parent.mkdir(parents=True, exist_ok=True)
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=output.parent, delete=False) as pending:
        json.dump(report, pending, ensure_ascii=False, indent=2)
    Path(pending.name).replace(output)
    for row in rows:
        print(f"{row['project']} {row['name']} [{row['state']}] {row['detail']}")
    for row in http:
        if row['status'] != 'available':
            print(f"{row['check']} [{row['status']}]")
    print('就绪报告已保存；检查未调用模型或修改业务数据。')
    return not any(row['state'] == 'blocked' for row in rows) and all(
        row['status'] == 'available' for row in http
    )
