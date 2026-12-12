#!/usr/bin/env bash
# 07 MCP 服务的可复现启动入口；不自动发起模型请求。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${ROOT}/07-mcp-agent-platform/.venv"
export VIRTUAL_ENV="$VENV"
export PATH="$VENV/bin:$PATH"
source "${ROOT}/scripts/provider_network_env.sh"
cd "${ROOT}/07-mcp-agent-platform"
# --no-kill：端口被占用时跳过而不是自动杀进程，避免误杀其他服务（进程清理由人工核实后执行）。
exec python scripts/start_all_services.py --no-kill "$@"

