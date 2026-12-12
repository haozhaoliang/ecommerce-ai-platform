#!/usr/bin/env bash
# 仅停止本项目登记的服务，不触碰PostgreSQL或其他作品集进程。
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
services=(08-frontend 07-frontend 07 06-frontend 05-frontend 04-frontend 03-frontend 03 content02-frontend content02 01-rtc 01 shared portal)
for service in "${services[@]}"; do
  "$ROOT/scripts/service_ctl.sh" stop "$service" || true
done
echo "已停止本项目PID文件登记的服务。"
