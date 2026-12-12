#!/usr/bin/env bash
# 全平台一键启动：只管理本项目PID文件，不使用宽泛pkill。
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
services=(portal shared 01 content02 content02-frontend 03 03-frontend 04-frontend 05-frontend 06-frontend 07 07-frontend 08-frontend)
failed=0
for service in "${services[@]}"; do
  if ! "$ROOT/scripts/service_ctl.sh" start "$service"; then
    echo "[失败] $service（其余服务继续启动）" >&2
    failed=1
  fi
done
sleep 2
for service in "${services[@]}"; do
  if ! "$ROOT/scripts/service_ctl.sh" status "$service"; then
    echo "[未运行] $service" >&2
    failed=1
  fi
done
if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:3000" || true; fi
if [ "$failed" -ne 0 ]; then
  echo "平台已部分启动；请执行 scripts/service_ctl.sh logs <服务> 查看失败原因。" >&2
  exit 1
fi
echo "平台启动完成: http://127.0.0.1:3000"
