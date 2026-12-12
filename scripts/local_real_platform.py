"""管理本机八项目进程。只拥有本入口启动的进程与专用 PostgreSQL。"""
import fcntl
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
CONTROL = RUNTIME / "local-real-platform"
STATE = CONTROL / "processes.json"
PG_BIN = RUNTIME / "postgres/bin"
PG_DATA = RUNTIME / "postgres-data"
PG_SOCKET = RUNTIME / "postgres-socket"
DATABASE = "ecommerce_ai"
TP_BASE = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
STD_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
STD_ASR = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
OPENER = build_opener(ProxyHandler({}))

PAGES = {
    "门户": (3000, "/"), "01 客服": (8000, "/"), "02 内容运营": (3002, "/"),
    "03 直播切片": (3003, "/"), "04 数据中台": (3004, "/admin"),
    "05 素材中心": (3005, "/materials"), "06 销售考核": (3006, "/quiz"),
    "07 MCP": (3007, "/"), "08 训练工具": (3008, "/"),
}


@dataclass
class Service:
    """启动指定子进程，并通过健康 URL 或 TCP 端口确认就绪。"""

    name: str
    cwd: Path
    argv: list
    port: int
    health: str | None
    env: dict


def service_plan(config):
    """给各服务注入独立配置，显式保持原账号库与 03 任务库分离。"""
    tp_key, std_key = (config[key] for key in ("DASHSCOPE_API_KEY", "DASHSCOPE_STANDARD_API_KEY"))
    model = config.get("ECOMMERCE_CHAT_MODEL") or "qwen3.8-flash"
    db_user = quote(config["ECOMMERCE_DB_USER"], safe="")
    db_password = quote(config["ECOMMERCE_DB_PASSWORD"], safe="")
    dsn = f"{db_user}:{db_password}@127.0.0.1:5432/{DATABASE}"
    db = f"postgresql://{dsn}"
    common = config.copy()
    common["NO_PROXY"] = ",".join(filter(None, (
        config.get("NO_PROXY"), "127.0.0.1", "localhost",
        "token-plan.cn-beijing.maas.aliyuncs.com", "dashscope.aliyuncs.com",
    )))
    common["no_proxy"] = common["NO_PROXY"]
    service_identity = config.get("SERVICE_CONTENT02_PASSWORD", "")
    clip_identity = config.get("SERVICE_LIVECLIP03_PASSWORD", "")
    clip_db = Path(config.get("ECOMMERCE_CLIP_SQLITE") or RUNTIME / "local-demo-03/tasks.sqlite").expanduser()
    if not clip_db.is_absolute():
        clip_db = ROOT / clip_db
    clip_db = clip_db.resolve()
    if not clip_db.is_relative_to(RUNTIME.resolve()):
        raise RuntimeError("03 SQLite 必须位于本仓库 .runtime 内，避免改写验收文件或外部数据库。")

    def python_service(name, project, args, port, health, **env):
        directory = ROOT / project
        return Service(name, directory, [str(directory / ".venv/bin/python"), "-B", *args],
                       port, health, dict(common, **env))

    def uvicorn(name, project, app, port, health, **env):
        return python_service(name, project,
                              ["-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(port)],
                              port, health, **env)

    shared = uvicorn(
        "shared", "shared/ai-sale-suite/backend", "app.main:app", 8004, "/health",
        DATABASE_URL=f"postgresql+psycopg2://{dsn}", AI_SALE_DEBUG="false",
        DATA_LLM_API_KEY=tp_key, DATA_LLM_BASE_URL=TP_BASE, DATA_LLM_MODEL=model,
        ARK_VISION_API_KEY=tp_key, ARK_VISION_BASE_URL=TP_BASE, ARK_VISION_MODEL=model,
        ARK_API_KEY=std_key, ARK_BASE_URL=STD_BASE,
        OPENAI_API_KEY=tp_key, OPENAI_BASE_URL=TP_BASE, OPENAI_MODEL=model,
        DEEPSEEK_API_KEY="", ASSESSMENT_LLM_API_KEY=tp_key,
        ASSESSMENT_LLM_BASE_URL=TP_BASE, ASSESSMENT_LLM_MODEL=model, QUIZ_OFFLINE_MODE="false",
    )
    services = [
        shared,
        uvicorn("01", "01-ai-customer-service/customer-service", "app.main:app", 8000, "/health",
                CS_MODE="integrated", CS_DEMO_IDENTITIES="0", CS_ALLOW_LANGSMITH_UPLOAD="0",
                BUSINESS_API_BASE_URL="http://127.0.0.1:8004", LLM_PROVIDER="token-plan",
                LLM_MODEL=model, CS_ALLOW_PAID_API="1",
                CS_RUNTIME_DIR=str(RUNTIME / "local-real-01"),
                CS_EXTERNAL_MAX_REQUESTS=config.get("CS_EXTERNAL_MAX_REQUESTS", "60"),
                CS_EXTERNAL_MAX_ESTIMATED_TOKENS=config.get("CS_EXTERNAL_MAX_ESTIMATED_TOKENS", "300000")),
        uvicorn("02", "02-content-agent", "app.main:app", 8002, "/health",
                DATABASE_URL=f"postgresql+asyncpg://{dsn}", POSTGRES_URI=db, DEBUG="false",
                SSO_JWT_SECRET=config["AI_SALE_JWT_SECRET_KEY"],
                SHARED_AUTH_BASE_URL="http://127.0.0.1:8004/api/auth",
                CONTENT_AGENT_PROVIDER="token-plan", IMAGE_PROVIDER="offline",
                LLM_API_KEY=tp_key, LLM_BASE_URL=TP_BASE, LLM_MODEL=model, LLM_MODEL_FAST=model,
                ASSET_CENTER_BASE_URL="http://127.0.0.1:8004",
                ASSET_CENTER_USERNAME="svc-content02", ASSET_CENTER_PASSWORD=service_identity),
        python_service("03", "03-live-clipping-agent/backend", [str(ROOT / "scripts/local_clip_app.py")],
                       8003, "/api/health", PYTHONPATH=str(ROOT / "03-live-clipping-agent/backend"),
                       DATABASE_URL=f"sqlite+aiosqlite:///{clip_db}",
                       STORAGE_DIR=str(clip_db.parent / "storage"), TEMP_DIR=str(clip_db.parent / "temp"),
                       OFFLINE_MOCK="false", ASR_PROVIDER="bailian-native",
                       ASR_API_KEY=std_key, ASR_BASE_URL=STD_ASR,
                       ASR_MODEL=config.get("ECOMMERCE_ASR_MODEL") or "qwen-audio-3.0-asr-flash",
                       DEEPSEEK_API_KEY=tp_key, DEEPSEEK_BASE_URL=TP_BASE, DEEPSEEK_MODEL=model,
                       ASSET_CENTER_BASE_URL="http://127.0.0.1:8004",
                       ASSET_CENTER_USERNAME="svc-liveclip03", ASSET_CENTER_PASSWORD=clip_identity),
    ]
    mcp = "07-mcp-agent-platform"
    for name, port in (("llm_gateway", 9001), ("rag_service", 9002),
                       ("memory_service", 9003), ("prompt_hub", 9004)):
        services.append(python_service(
            f"07-{name}", mcp, [f"shared/{name}/server.py"], port, None,
            LLM_CHAT_API_KEY=tp_key, LLM_CHAT_BASE_URL=TP_BASE, LLM_CHAT_MODEL=model,
            LLM_EMBEDDING_API_KEY=std_key, LLM_EMBEDDING_BASE_URL=STD_BASE,
            LLM_EMBEDDING_MODEL=config.get("ECOMMERCE_EMBEDDING_MODEL") or "text-embedding-v3",
        ))
    services.append(uvicorn("07-gateway", mcp, "gateway.main:app", 8007, "/api/health"))
    for project, port in (("02-content-agent", 3002), ("03-live-clipping-agent", 3003),
                          ("04-data-platform", 3004), ("05-ai-asset-center", 3005),
                          ("06-sales-assessment", 3006)):
        frontend = ROOT / project / "frontend"
        health = next(path for page_port, path in PAGES.values() if page_port == port)
        services.append(Service(f"{project[:2]}-ui", frontend,
                                [shutil.which("node") or "node", str(frontend / "node_modules/vite/bin/vite.js"),
                                 "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
                                port, health, dict(common, VITE_API_TARGET="http://127.0.0.1:8004",
                                                   NODE_OPTIONS="--dns-result-order=ipv4first")))
    services.extend([
        Service("07-ui", ROOT / mcp / "management",
                [sys.executable, "-B", "-m", "http.server", "3007", "--bind", "127.0.0.1"], 3007, "/", common),
        Service("08", ROOT / "08-model-finetuning/frontend",
                [sys.executable, "-B", "-m", "http.server", "3008", "--bind", "127.0.0.1"], 3008, "/", common),
        Service("portal", ROOT, [sys.executable, "-B", str(ROOT / "portal/server.py")],
                3000, "/", common),
    ])
    return services, clip_db


def check_config():
    """只检查文件和变量是否就绪，不访问数据库或外部 Provider。"""
    names = ("ECOMMERCE_DB_USER", "ECOMMERCE_DB_PASSWORD", "AI_SALE_JWT_SECRET_KEY",
             "DASHSCOPE_API_KEY", "DASHSCOPE_STANDARD_API_KEY")
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        raise RuntimeError("缺少本机配置：" + "、".join(missing))
    if os.environ.get("ECOMMERCE_DB_NAME") != DATABASE:
        raise RuntimeError("此入口仅使用原库 ecommerce_ai，请核对 .runtime/runtime.env。")
    if (os.environ.get("ECOMMERCE_DB_HOST"), os.environ.get("ECOMMERCE_DB_PORT")) != ("127.0.0.1", "5432"):
        raise RuntimeError("仅允许原库位于本机 127.0.0.1:5432。")
    if os.environ["DASHSCOPE_API_KEY"] == os.environ["DASHSCOPE_STANDARD_API_KEY"]:
        raise RuntimeError("Token Plan 和百炼标准 Key 应分别配置。")
    services, clip_db = service_plan(os.environ)
    prerequisites = [PG_BIN / "pg_ctl", PG_BIN / "pg_isready", PG_DATA / "PG_VERSION"]
    for service in services:
        prerequisites.extend([service.cwd, Path(service.argv[0])])
        if service.name.endswith("-ui") and len(service.argv) > 1 and service.argv[1].endswith("vite.js"):
            prerequisites.append(Path(service.argv[1]))
    missing_paths = sorted({str(path) for path in prerequisites if not path.exists()})
    if missing_paths:
        raise RuntimeError("缺少本地组件，启动器不会安装依赖：\n" + "\n".join(missing_paths))
    subprocess.run([services[3].argv[0], "-B", str(ROOT / "scripts/local_clip_app.py"), "--check-driver"],
                   check=True, env=services[3].env, cwd=services[3].cwd)
    if not os.environ.get("MCP_CUSTOMER_SERVICE_API_KEY") and not os.environ.get("MCP_WRITING_ASSISTANT_API_KEY"):
        print("提示：07 管理页可用，项目 API Key 缺失时受保护网关不会放行。", flush=True)
    return services, clip_db


def identity(pid):
    """用进程组及启动时间核对 PID，避免 PID 重用后误停其他进程。"""
    state = subprocess.run(["ps", "-p", str(pid), "-o", "stat=,pgid=,lstart="],
                           capture_output=True, text=True)
    fields = state.stdout.strip().split(maxsplit=1)
    if state.returncode != 0 or len(fields) != 2 or fields[0].startswith("Z"):
        return ""
    return fields[1]


def owned(record):
    return bool(record["identity"]) and identity(record["pid"]) == record["identity"]


def ownership_record(pid):
    return {"pid": pid, "identity": identity(pid)}


def read_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"services": [], "postgres": None}


def write_state(state):
    pending = STATE.with_suffix(".tmp")
    pending.write_text(json.dumps(state))
    pending.replace(STATE)


def port_open(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def ready(service, process):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            if service.health is None:
                if port_open(service.port):
                    return
            else:
                with OPENER.open(f"http://127.0.0.1:{service.port}{service.health}", timeout=1) as response:
                    if response.status == 200:
                        return
        except OSError:
            pass
        time.sleep(0.4)
    raise RuntimeError(f"{service.name} 启动未就绪，见 {CONTROL / (service.name + '.log')}")


def pg_control(action, *options):
    return [str(PG_BIN / "pg_ctl"), "-D", str(PG_DATA), *options, action]


def pg_pid():
    return int((PG_DATA / "postmaster.pid").read_text().splitlines()[0])


def prepare_postgres(state):
    """复用本仓库原 PostgreSQL，拒绝接入同端口的其他实例。"""
    status = subprocess.run(pg_control("status"), capture_output=True)
    if status.returncode == 0:
        if not port_open(5432):
            raise RuntimeError("本仓库 PostgreSQL 已启动，但 5432 不可用。")
        print("复用已运行的 PostgreSQL，关闭时保留。", flush=True)
    else:
        if port_open(5432):
            raise RuntimeError("5432 已被其他进程占用，本入口不会替换。")
        PG_SOCKET.mkdir(mode=0o700, exist_ok=True)
        options = shlex.join(["-p", "5432", "-h", "127.0.0.1", "-k", str(PG_SOCKET)])
        started = subprocess.run(pg_control("start", "-l", str(CONTROL / "postgres.log"),
                                             "-o", options, "-w", "-t", "15"), capture_output=True)
        if subprocess.run(pg_control("status"), capture_output=True).returncode == 0:
            state["postgres"] = ownership_record(pg_pid())
            write_state(state)
        if started.returncode != 0 or not state["postgres"]:
            raise RuntimeError(f"本地 PostgreSQL 未就绪，见 {CONTROL / 'postgres.log'}")
    check_database_login()


def check_database_login():
    """只读确认目标实例、库名及原管理员身份，不读取密码哈希。"""
    import psycopg2

    try:
        with psycopg2.connect(host="127.0.0.1", port=5432, dbname=DATABASE,
                              user=os.environ["ECOMMERCE_DB_USER"],
                              password=os.environ["ECOMMERCE_DB_PASSWORD"], connect_timeout=4,
                              options="-c default_transaction_read_only=on") as conn:
            with conn.cursor() as cur:
                # data_directory 对普通数据库角色不可读。用 PostgreSQL 返回的
                # 启动时间对照本目录 postmaster.pid，确认 TCP 连接属于同一实例。
                cur.execute("select current_database(), extract(epoch from pg_postmaster_start_time())")
                name, started_at = cur.fetchone()
                expected_start = int((PG_DATA / "postmaster.pid").read_text().splitlines()[2])
                if name != DATABASE or abs(float(started_at) - expected_start) > 2:
                    raise RuntimeError("数据库实例或名称不符，已拒绝启动应用。")
                cur.execute("select id, is_active from users where username = %s", (os.environ.get("ECOMMERCE_LOCAL_USERNAME", "admin"),))
                account = cur.fetchone()
                if not account or not account[1]:
                    raise RuntimeError("原库没有启用的指定账号，启动器不会创建或重置账号。")
                cur.execute("select to_regclass('rbac_user_roles'), to_regclass('rbac_roles')")
                has_mapping = False
                if all(cur.fetchone()):
                    cur.execute("""select exists(select 1 from rbac_user_roles ur
                        join rbac_roles r on r.id = ur.role_id
                        where ur.user_id = %s and r.name in ('customer_service','customer','ai_engineer'))""",
                                (account[0],))
                    has_mapping = cur.fetchone()[0]
                if not has_mapping:
                    print("提示：指定账号未见 01 客服角色映射；01 需要单独授权，启动器不改权限。", flush=True)
                cur.execute("select exists(select 1 from users where username = %s and is_active)",
                            ("svc-content02",))
                if not cur.fetchone()[0]:
                    print("提示：原库未见启用的 svc-content02，02→05 交付需要现有服务身份。", flush=True)
    except psycopg2.Error as exc:
        raise RuntimeError("原库只读连接或账户检查失败，请检查数据库凭据、架构及本机权限。") from exc


def stop_service(record):
    if not owned(record):
        return not port_open(record["port"])
    os.killpg(record["pid"], signal.SIGTERM)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and (owned(record) or port_open(record["port"])):
        time.sleep(0.2)
    return not owned(record) and not port_open(record["port"])


def stop(state):
    """逆序停本入口启动的进程；身份不符时不发信号。"""
    remaining = []
    for record in reversed(state["services"]):
        try:
            stopped = stop_service(record)
        except OSError:
            stopped = False
        if not stopped:
            remaining.append(record)
            print(f"{record['name']} 未确认关闭，保留记录，请检查 {record['port']}。", file=sys.stderr)
    state["services"] = list(reversed(remaining))
    pg = state["postgres"]
    if pg and not remaining:
        postgres_running = subprocess.run(pg_control("status"), capture_output=True).returncode == 0
        if postgres_running and owned(pg) and pg_pid() == pg["pid"]:
            result = subprocess.run(pg_control("stop", "-m", "fast", "-w", "-t", "15"))
            if result.returncode == 0:
                state["postgres"] = None
        elif not postgres_running:
            state["postgres"] = None
        else:
            print("PostgreSQL 身份已变化，保留当前进程。", file=sys.stderr)
    write_state(state)
    return not state["services"] and state["postgres"] is None


def readiness():
    if __package__:
        from .platform_readiness import write_report
    else:
        from platform_readiness import write_report

    return write_report(os.environ, PG_DATA, RUNTIME / "platform-readiness.json")


def start(state, services, clip_db):
    occupied = [str(service.port) for service in services if port_open(service.port)]
    if occupied or state["services"] or state["postgres"]:
        raise RuntimeError("检测到已有启动记录或端口占用。先运行 status；如由本入口启动，请先 down。"
                           + (" 端口：" + ", ".join(occupied) if occupied else ""))
    import certifi

    clip_db.parent.mkdir(parents=True, exist_ok=True)
    try:
        prepare_postgres(state)
        for service in services:
            env = dict(service.env, SSL_CERT_FILE=certifi.where(), REQUESTS_CA_BUNDLE=certifi.where())
            with (CONTROL / f"{service.name}.log").open("a") as output:
                process = subprocess.Popen(service.argv, cwd=service.cwd, env=env, stdin=subprocess.DEVNULL,
                                           stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
            state["services"].append(dict(ownership_record(process.pid), name=service.name, port=service.port))
            write_state(state)
            ready(service, process)
            print(f"就绪 {service.name} :{service.port}", flush=True)
    except (Exception, KeyboardInterrupt):
        stop(state)
        raise
    checks_passed = readiness()
    print("打开门户 http://127.0.0.1:3000/，使用配置的本地管理账号登录。", flush=True)
    return checks_passed


def main(action):
    if action == "readiness":
        return 0 if readiness() else 1
    if action == "check":
        check_config()
        print("配置与本地依赖检查通过。未启动服务，未验证云端额度或账号密码。")
        return 0
    if action == "status":
        state = read_state()
        tracked = {item["port"]: item for item in state["services"]}
        print("PostgreSQL :5432", "本入口启动" if state["postgres"] and owned(state["postgres"])
              else "外部监听" if port_open(5432) else "未监听")
        for label, (port, path) in PAGES.items():
            record = tracked.get(port)
            print(label, "本入口启动" if record and owned(record) and port_open(port)
                  else "外部监听" if port_open(port) else "未监听", f"http://127.0.0.1:{port}{path}")
        return 0
    services, clip_db = check_config() if action == "up" else (None, None)
    if action == "down" and not STATE.exists():
        print("没有本入口的运行记录，未停止其他进程。")
        return 0
    CONTROL.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (CONTROL / "operation.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = read_state()
        if action == "down":
            if not stop(state):
                return 1
            print("本入口启动的服务已关闭；复用的 PostgreSQL 和其他进程保留。")
        else:
            return 0 if start(state, services, clip_db) else 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1]))
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"执行失败：{exc}", file=sys.stderr)
        sys.exit(1)
