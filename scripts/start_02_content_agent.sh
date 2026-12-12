#!/usr/bin/env bash
# 02 运营 Agent 的可复现启动入口：先固定解释器，再加载 TLS/代理环境。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${ROOT}/02-content-agent/.venv"
export VIRTUAL_ENV="$VENV"
export PATH="$VENV/bin:$PATH"
export DEBUG="true"
export CONTENT_AGENT_PROVIDER="${CONTENT_AGENT_PROVIDER:-token-plan}"
# Stage 11：显式离线模式（CONTENT_AGENT_PROVIDER=offline）强制图片也走离线，
# 保证零付费调用；真实模式默认图片离线，行为与既有验收一致。
if [ "${CONTENT_AGENT_PROVIDER}" = "offline" ]; then
  export IMAGE_PROVIDER="offline"
else
  export IMAGE_PROVIDER="${IMAGE_PROVIDER:-offline}"
fi
source "${ROOT}/scripts/provider_network_env.sh"
# 02 的 Checkpoint 必须使用项目运行时 PostgreSQL 凭据，而不是课程示例值。
# runtime.env 只在本机存在，不纳入版本库；该专用连接串优先于课程示例或残留环境变量。
if [ -f "${ROOT}/.runtime/runtime.env" ]; then
  set -a
  source "${ROOT}/.runtime/runtime.env"
  set +a
  export DATABASE_URL="postgresql+asyncpg://${ECOMMERCE_DB_USER}:${ECOMMERCE_DB_PASSWORD}@${ECOMMERCE_DB_HOST}:${ECOMMERCE_DB_PORT}/${ECOMMERCE_DB_NAME}"
  export POSTGRES_URI="postgresql://${ECOMMERCE_DB_USER}:${ECOMMERCE_DB_PASSWORD}@${ECOMMERCE_DB_HOST}:${ECOMMERCE_DB_PORT}/${ECOMMERCE_DB_NAME}"
fi
export SSO_JWT_SECRET="${SSO_JWT_SECRET:-${AI_SALE_JWT_SECRET_KEY:-}}"
# Stage 1：02→05 交付使用专用服务身份；密码仅存本机 runtime.env，不入库。
export ASSET_CENTER_BASE_URL="${ASSET_CENTER_BASE_URL:-http://127.0.0.1:8004}"
if [ -n "${SERVICE_CONTENT02_PASSWORD:-}" ]; then
  export ASSET_CENTER_USERNAME="${ASSET_CENTER_USERNAME:-svc-content02}"
  export ASSET_CENTER_PASSWORD="${ASSET_CENTER_PASSWORD:-${SERVICE_CONTENT02_PASSWORD}}"
fi
if [ "${CONTENT_AGENT_PROVIDER:-}" = "token-plan" ]; then
  export LLM_API_KEY="${LLM_API_KEY:-${DASHSCOPE_API_KEY:-}}"
  export LLM_BASE_URL="${LLM_BASE_URL:-https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1}"
  export LLM_MODEL="${LLM_MODEL:-qwen3.8-flash}"
  export LLM_MODEL_FAST="${LLM_MODEL_FAST:-qwen3.8-flash}"
fi
cd "${ROOT}/02-content-agent"
exec uvicorn app.main:app --host 127.0.0.1 --port "${CONTENT_AGENT_PORT:-8002}"
