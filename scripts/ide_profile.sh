#!/usr/bin/env bash
# Trae/VS Code任务入口：单项目启动仍复用统一PID管理。
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
profile="${1:-all}"
case "$profile" in
  all) exec "$ROOT/scripts/start_all.sh" ;;
  core) for s in portal shared content02 content02-frontend 04-frontend 05-frontend 06-frontend; do "$ROOT/scripts/service_ctl.sh" start "$s" || exit 1; done; open "http://127.0.0.1:3000" 2>/dev/null || true ;;
  portal) "$ROOT/scripts/service_ctl.sh" start portal; open "http://127.0.0.1:3000" 2>/dev/null || true ;;
  01) "$ROOT/scripts/service_ctl.sh" start shared; "$ROOT/scripts/service_ctl.sh" start 01; open "http://127.0.0.1:8000" 2>/dev/null || true ;;
  02) "$ROOT/scripts/service_ctl.sh" start shared; "$ROOT/scripts/service_ctl.sh" start content02; "$ROOT/scripts/service_ctl.sh" start content02-frontend; open "http://127.0.0.1:3002" 2>/dev/null || true ;;
  03) "$ROOT/scripts/service_ctl.sh" start 03; "$ROOT/scripts/service_ctl.sh" start 03-frontend; open "http://127.0.0.1:3003" 2>/dev/null || true ;;
  04) "$ROOT/scripts/service_ctl.sh" start shared; "$ROOT/scripts/service_ctl.sh" start 04-frontend; open "http://127.0.0.1:3004/admin" 2>/dev/null || true ;;
  05) "$ROOT/scripts/service_ctl.sh" start shared; "$ROOT/scripts/service_ctl.sh" start 05-frontend; open "http://127.0.0.1:3005/materials" 2>/dev/null || true ;;
  06) "$ROOT/scripts/service_ctl.sh" start shared; "$ROOT/scripts/service_ctl.sh" start 06-frontend; open "http://127.0.0.1:3006/quiz" 2>/dev/null || true ;;
  07) "$ROOT/scripts/service_ctl.sh" start 07 ;;
  08) "$ROOT/scripts/service_ctl.sh" start 08-frontend; open "http://127.0.0.1:3008" 2>/dev/null || true ;;
  stop) exec "$ROOT/scripts/stop_all.sh" ;;
  *) echo "未知配置: $profile" >&2; exit 2 ;;
esac
