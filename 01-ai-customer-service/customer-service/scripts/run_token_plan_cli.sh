#!/usr/bin/env bash
# CLI连接已经启动并授权的正式Web服务，不创建第二个Agent执行入口。
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"
exec .venv/bin/python chat_cli.py "$@"
