#!/usr/bin/env bash
# 仅在用户显式授权计费后启用已有Token Plan专用凭据；不修改全局Shell配置。
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
if [[ "${CS_ALLOW_PAID_API:-0}" != "1" ]]; then
  echo '未授权真实API。请阅读README并由用户显式设置CS_ALLOW_PAID_API=1。' >&2
  exit 1
fi
# Shell导出优先于.env（load_dotenv override=False）；不修改.env本身。
export LLM_PROVIDER=token-plan
cd "$PROJECT_DIR"
exec .venv/bin/python run.py
