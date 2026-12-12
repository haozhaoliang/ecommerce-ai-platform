#!/usr/bin/env bash
# 本地服务按 PID 管理，避免宽泛 pkill 误停其它项目。
# 平台端口约定（Stage 0，2026-12-09）：01=8000（前后端同源） 02=8002 03=8003 共享=8004 07网关=8007；
# 前端：门户3000 02=3002 03=3003 04=3004 05=3005 06=3006 07管理页=3007 08=3008；01 RTC=3001 仅可选。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUNTIME="${ROOT}/.runtime"
PID_DIR="${RUNTIME}/pids"
LOG_DIR="${RUNTIME}/logs"
mkdir -p "$PID_DIR" "$LOG_DIR"
PORT=""

usage() { echo "用法: $0 {start|stop|status|logs} {portal|shared|01|01-rtc|content02|content02-frontend|03|03-frontend|04-frontend|05-frontend|06-frontend|07|07-frontend|08-frontend}"; exit 2; }
[ $# -ge 2 ] || usage
ACTION="$1"; SERVICE="$2"
case "$SERVICE" in
  shared) NAME="shared"; PORT=8004; EXPECT="--port 8004"; CMD="source ~/.zshrc >/dev/null 2>&1 || true; export ASSESSMENT_LLM_PROVIDER=token-plan; exec \"$ROOT/scripts/start_shared_backend.sh\"" ;;
  content02) NAME="content02"; PORT=8002; EXPECT="--port 8002"; CMD="source ~/.zshrc >/dev/null 2>&1 || true; export CONTENT_AGENT_PROVIDER=\"${CONTENT_AGENT_PROVIDER:-token-plan}\"; exec \"$ROOT/scripts/start_02_content_agent.sh\"" ;;
  portal) NAME="portal"; PORT=3000; EXPECT="portal/server.py"; CMD="python3 \"$ROOT/portal/server.py\"" ;;
  content02-frontend) NAME="content02-frontend"; PORT=3002; EXPECT="02-content-agent/frontend"; CMD="cd \"$ROOT/02-content-agent/frontend\" && npm run dev -- --host 127.0.0.1 --port 3002 --strictPort" ;;
  assessment-frontend) NAME="assessment-frontend"; PORT=3006; EXPECT="06-sales-assessment/frontend"; CMD="cd \"$ROOT/06-sales-assessment/frontend\" && VITE_API_TARGET=http://127.0.0.1:8004 npm run dev -- --host 127.0.0.1 --port 3006 --strictPort" ;;
  01) NAME="01"; PORT=8000; EXPECT="01-ai-customer-service/customer-service"; CMD="cd \"$ROOT/01-ai-customer-service/customer-service\" && source \"$ROOT/scripts/provider_network_env.sh\" && export ASSISTANT_MODE=\${ASSISTANT_MODE:-customer} && exec \"$ROOT/01-ai-customer-service/customer-service/.venv/bin/python\" run.py 2>/dev/null || exec python3 run.py" ;;
  01-rtc) NAME="01-rtc"; PORT=3001; EXPECT="01-ai-customer-service/rtc"; CMD="cd \"$ROOT/01-ai-customer-service/rtc\" && npm run start" ;;
  03) NAME="03"; PORT=8003; EXPECT="03-live-clipping-agent/backend"; CMD="cd \"$ROOT/03-live-clipping-agent/backend\" && (command -v uv >/dev/null && uv run uvicorn app.main:app --host 127.0.0.1 --port 8003 || python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8003)" ;;
  03-frontend) NAME="03-frontend"; PORT=3003; EXPECT="03-live-clipping-agent/frontend"; CMD="cd \"$ROOT/03-live-clipping-agent/frontend\" && npm run dev -- --host 127.0.0.1 --port 3003 --strictPort" ;;
  04-frontend) NAME="04-frontend"; PORT=3004; EXPECT="04-data-platform/frontend"; CMD="cd \"$ROOT/04-data-platform/frontend\" && npm run dev -- --host 127.0.0.1 --port 3004 --strictPort" ;;
  05-frontend) NAME="05-frontend"; PORT=3005; EXPECT="05-ai-asset-center/frontend"; CMD="cd \"$ROOT/05-ai-asset-center/frontend\" && npm run dev -- --host 127.0.0.1 --port 3005 --strictPort" ;;
  06-frontend) NAME="06-frontend"; PORT=3006; EXPECT="06-sales-assessment/frontend"; CMD="cd \"$ROOT/06-sales-assessment/frontend\" && VITE_API_TARGET=http://127.0.0.1:8004 npm run dev -- --host 127.0.0.1 --port 3006 --strictPort" ;;
  07) NAME="07"; EXPECT="07-mcp-agent-platform"; CMD="exec \"$ROOT/scripts/start_07_services.sh\"" ;;
  07-frontend) NAME="07-frontend"; PORT=3007; EXPECT="07-mcp-agent-platform/management"; CMD="cd \"$ROOT/07-mcp-agent-platform/management\" && python3 -m http.server 3007 --bind 127.0.0.1" ;;
  08-frontend) NAME="08-frontend"; PORT=3008; EXPECT="08-model-finetuning/frontend"; CMD="cd \"$ROOT/08-model-finetuning/frontend\" && python3 -m http.server 3008 --bind 127.0.0.1" ;;
  *) usage ;;
esac
PID_FILE="$PID_DIR/${NAME}.pid"; LOG_FILE="$LOG_DIR/${NAME}.log"
read_pid() { [ -f "$PID_FILE" ] && cat "$PID_FILE" || true; }
is_target() {
  local pid="$1" cmd
  [ -n "$pid" ] || return 1
  cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  [[ "$cmd" == *"$EXPECT"* ]]
}
case "$ACTION" in
  start)
    old="$(read_pid)"
    if is_target "$old"; then echo "$NAME already running pid=$old"; exit 0; fi
    if [ -n "$PORT" ] && command -v lsof >/dev/null 2>&1; then
      occupied="$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
      if [ -n "$occupied" ] && [[ "$(ps -p "$occupied" -o command= 2>/dev/null || true)" == *"$EXPECT"* ]]; then
        echo "$NAME already healthy pid=$occupied (复用现有进程)"; echo "$occupied" > "$PID_FILE"; exit 0
      fi
    fi
    rm -f "$PID_FILE"
    # Linux使用setsid；macOS无setsid时使用nohup，仍只按PID和命令身份停止。
    if command -v setsid >/dev/null 2>&1; then
      nohup setsid bash -lc "$CMD" >>"$LOG_FILE" 2>&1 &
    else
      nohup bash -lc "$CMD" >>"$LOG_FILE" 2>&1 &
    fi
    pid=$!; echo "$pid" > "$PID_FILE"; echo "$NAME started pid=$pid log=$LOG_FILE" ;;
  stop)
    pid="$(read_pid)"
    if ! is_target "$pid"; then rm -f "$PID_FILE"; echo "$NAME not running"; exit 0; fi
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid"
    for _ in {1..30}; do is_target "$pid" || break; sleep 0.2; done
    if is_target "$pid"; then echo "目标进程未在超时内退出: $pid"; exit 1; fi
    rm -f "$PID_FILE"; echo "$NAME stopped" ;;
  status)
    pid="$(read_pid)"; if is_target "$pid"; then echo "$NAME running pid=$pid"; else echo "$NAME stopped"; fi ;;
  logs) tail -n "${3:-80}" "$LOG_FILE" 2>/dev/null || true ;;
  *) usage ;;
esac
