#!/usr/bin/env bash
# 清洁工作区的隔离演示入口。应用依赖需先按 README 准备。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/shared/ai-sale-suite/backend/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "共享后端依赖尚未准备。请先阅读 README 的「首次体验」一节。" >&2
  exit 1
fi
exec "$PYTHON" -B "$ROOT/scripts/interview_demo.py" "$@"
