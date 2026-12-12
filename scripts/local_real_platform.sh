#!/usr/bin/env bash
# 本机八项目入口。配置来源为本机环境；只有 up 会启动服务。
set -eo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ACTION="${1:-}"
case "$ACTION" in
  up|check|readiness)
    test -r .runtime/runtime.env || { echo "缺少 .runtime/runtime.env" >&2; exit 1; }
    set -a
    source .runtime/runtime.env
    set +a
    PROVIDER_FILE="${ECOMMERCE_PROVIDER_ENV:-$HOME/.config/ecommerce-ai/provider_env.sh}"
    if [ -f "$PROVIDER_FILE" ]; then
      set -a
      source "$PROVIDER_FILE"
      set +a
    fi
    ;;
  down|status) ;;
  *) echo "用法：bash scripts/local_real_platform.sh {check|up|status|readiness|down}" >&2; exit 2 ;;
esac
exec "$ROOT/shared/ai-sale-suite/backend/.venv/bin/python" -B scripts/local_real_platform.py "$ACTION"
