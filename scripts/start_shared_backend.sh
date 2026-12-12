#!/usr/bin/env bash
# 04/05/06 共享后端启动入口；评分 Provider 通过显式开关启用。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${ROOT}/shared/ai-sale-suite/backend/.venv"
export VIRTUAL_ENV="$VENV"
export PATH="$VENV/bin:$PATH"
source "${ROOT}/scripts/provider_network_env.sh"
# 共享后端与04/05/06共用项目专用PostgreSQL；避免回落到sqlite或课程默认值。
if [ -f "${ROOT}/.runtime/runtime.env" ]; then
  set -a
  source "${ROOT}/.runtime/runtime.env"
  set +a
  export DATABASE_URL="postgresql+psycopg2://${ECOMMERCE_DB_USER}:${ECOMMERCE_DB_PASSWORD}@${ECOMMERCE_DB_HOST}:${ECOMMERCE_DB_PORT}/${ECOMMERCE_DB_NAME}"
elif [ -z "${DATABASE_URL:-}" ]; then
  # Stage 8B fail-closed：缺少 runtime.env 且未显式设置 DATABASE_URL 时立即失败，
  # 禁止静默回落 SQLite；测试/离线模式请显式导出 DATABASE_URL。
  echo "错误：缺少 .runtime/runtime.env 且未显式设置 DATABASE_URL，拒绝以 SQLite 静默启动。" >&2
  exit 1
fi
if [ "${ASSESSMENT_LLM_PROVIDER:-}" = "token-plan" ]; then
  export ASSESSMENT_LLM_API_KEY="${ASSESSMENT_LLM_API_KEY:-${DASHSCOPE_API_KEY:-}}"
  export ASSESSMENT_LLM_BASE_URL="${ASSESSMENT_LLM_BASE_URL:-https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1}"
  export ASSESSMENT_LLM_MODEL="${ASSESSMENT_LLM_MODEL:-qwen3.8-flash}"
fi
# Stage 12A：04 知识提炼/RAG 的 Chat Provider 便捷映射（与 Embedding 的 ARK_* 分离）。
# DATA_LLM_PROVIDER=token-plan 时复用系统环境中的 DASHSCOPE_API_KEY（Token Plan Key）；
# 也可直接导出 DATA_LLM_API_KEY/BASE_URL/MODEL 指向任意 OpenAI 兼容服务。
if [ "${DATA_LLM_PROVIDER:-}" = "token-plan" ]; then
  export DATA_LLM_API_KEY="${DATA_LLM_API_KEY:-${DASHSCOPE_API_KEY:-}}"
  export DATA_LLM_BASE_URL="${DATA_LLM_BASE_URL:-https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1}"
  export DATA_LLM_MODEL="${DATA_LLM_MODEL:-qwen3.8-flash}"
fi
# Stage 12C：04 学员名单提取 VLM 便捷映射（12B 实测 Token Plan 视觉理解可用）。
# DATA_VLM_PROVIDER=token-plan 时复用系统环境中的 DASHSCOPE_API_KEY（Token Plan Key）；
# 也可直接导出 ARK_VISION_API_KEY/BASE_URL/MODEL 指向任意 OpenAI 兼容视觉服务。
if [ "${DATA_VLM_PROVIDER:-}" = "token-plan" ]; then
  export ARK_VISION_API_KEY="${ARK_VISION_API_KEY:-${DASHSCOPE_API_KEY:-}}"
  export ARK_VISION_BASE_URL="${ARK_VISION_BASE_URL:-https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1}"
  export ARK_VISION_MODEL="${ARK_VISION_MODEL:-qwen3.8-flash}"
fi
cd "${ROOT}/shared/ai-sale-suite/backend"
exec uvicorn app.main:app --host 127.0.0.1 --port "${SHARED_BACKEND_PORT:-8004}"
