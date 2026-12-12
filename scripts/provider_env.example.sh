#!/usr/bin/env bash
# =============================================================================
# 全平台模型 Provider 环境变量模板（Stage 12A）
#
# 用法：把本文件复制到仓库之外（例如 ~/.config/ecommerce-ai/provider_env.sh），
# 在你的系统 shell 配置中 source 它并填入真实 Key；启动脚本会原样继承这些
# 系统环境变量。仓库内任何 .env / runtime.env 都不写入模型密钥。
#
# 约定：
#   - DASHSCOPE_API_KEY          = 阿里 Token Plan Key（Chat 优先通道）
#   - DASHSCOPE_STANDARD_API_KEY = 百炼标准 Key（默认业务空间，Embedding/Rerank/ASR/VLM 按需付费）
#   - 所有 *_BASE_URL / *_MODEL 均可随时替换为其他 OpenAI 兼容服务，无需改代码。
#   - 未配置 Key 时各模块响亮报错（fail-closed），不会静默降级为 Mock；
#     离线验收请显式使用各模块的 offline 开关（如 CONTENT_AGENT_PROVIDER=offline、
#     OFFLINE_MOCK=1、QUIZ_OFFLINE_MODE=true）。
# =============================================================================

# ── 两把主 Key（只在系统环境填写，禁止提交仓库） ─────────────────────────────
export DASHSCOPE_API_KEY=""            # Token Plan
export DASHSCOPE_STANDARD_API_KEY=""   # 百炼标准（默认业务空间）

# ── 01 AI 客服（冻结源码，仅进程环境注入；load_dotenv override=False，env 优先） ──
# 真实调用前还需 CS_ALLOW_PAID_API=1，且受 external_budget 限额约束（只收紧不放宽）。
# export LLM_PROVIDER="token-plan"                 # Chat 走 Token Plan
# export LLM_MODEL="qwen3.8-flash"
# export CS_ALLOW_PAID_API="1"                     # 显式授权付费调用时才置 1
# export CS_EMBEDDING_PROVIDER="dashscope"         # Embedding 走百炼标准
# export CS_EMBEDDING_API_KEY="${DASHSCOPE_STANDARD_API_KEY}"
# export CS_EMBEDDING_MODEL="qwen3.7-text-embedding"
# export CS_RERANK_API_KEY="${DASHSCOPE_STANDARD_API_KEY}"
# export CS_RERANK_MODEL="qwen3.7-text-rerank"

# ── 02 运营 Agent（start_02_content_agent.sh 已内置 token-plan 分支） ──────────
# export CONTENT_AGENT_PROVIDER="token-plan"       # 默认即 token-plan；离线用 offline
# export LLM_MODEL="qwen3.8-flash"                 # 可换 Token Plan 内任意模型

# ── 03 直播切片 Agent ─────────────────────────────────────────────────────────
# LLM 分析：DEEPSEEK_* 为历史变量名，纯环境覆盖即可指向 Token Plan（零代码）。
# export DEEPSEEK_API_KEY="${DASHSCOPE_API_KEY}"
# export DEEPSEEK_BASE_URL="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
# export DEEPSEEK_MODEL="qwen3.8-flash"
# ASR：Stage 12A 起 Provider 中立（OpenAI 兼容 /audio/transcriptions，
# 必须返回 verbose_json 的 segment 级时间戳；不满足会响亮报错）。
# Stage 12C 实测：百炼兼容模式无 /audio/transcriptions 路由（404）；
# 百炼语音请走 ASR_PROVIDER=bailian-native（原生端点，句级毫秒时间戳自动映射 segments）。
# export ASR_PROVIDER="bailian-native"
# export ASR_BASE_URL="https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
# export ASR_MODEL="qwen-audio-3.0-asr-flash"
# export ASR_API_KEY="${DASHSCOPE_STANDARD_API_KEY}"
# export ASR_BASE_URL=""                           # 完整转录端点 URL；留空=Groq 默认
# export ASR_MODEL=""                              # 留空=whisper-large-v3-turbo
# export OFFLINE_MOCK="1"                          # 显式离线验收开关（与真实调用互斥）

# ── 04 数据中台（共享后端） ───────────────────────────────────────────────────
# Chat（知识提炼/RAG）：DATA_LLM_* 专用凭据，与旧版 Embedding 的 ARK_* 分离。
# 便捷方式：DATA_LLM_PROVIDER=token-plan（启动脚本自动映射 DASHSCOPE_API_KEY）。
# export DATA_LLM_PROVIDER="token-plan"
# export DATA_LLM_MODEL="qwen3.8-flash"            # 可换 Token Plan 内任意模型
# 或直接指定任意兼容服务：
# export DATA_LLM_API_KEY="${DASHSCOPE_API_KEY}"
# export DATA_LLM_BASE_URL="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
# 旧版 Embedding（text-embedding-v3，OpenAI 兼容 /embeddings）→ 百炼标准：
# export ARK_API_KEY="${DASHSCOPE_STANDARD_API_KEY}"
# export ARK_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
# export ARK_EMBEDDING_MODEL="text-embedding-v3"
# 电商知识库 Embedding/Rerank（Stage 3 链路）→ 百炼标准：
# export COMMERCE_EMBEDDING_PROVIDER="openai-compatible"
# 密钥由适配器直接读 DASHSCOPE_STANDARD_API_KEY（COMMERCE_EMBEDDING_API_KEY 不被读取）。
# export COMMERCE_EMBEDDING_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
# export COMMERCE_EMBEDDING_MODEL="text-embedding-v3"   # 需 1024 维；切换模型后需重嵌入
# Stage 12C：Rerank 走百炼原生协议；BASE_URL 仅用于推导 host，
# 或直接填完整原生端点（含 /services/rerank/）覆盖。
# export COMMERCE_RERANK_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
# VLM（学员名单提取，OpenAI 兼容 chat + base64 图片）：12B 实测 Token Plan
# chat 模型内建视觉理解（qwen3.8-flash 等），无需独立 VL 型号与按量额度。
# 便捷方式：DATA_VLM_PROVIDER=token-plan（启动脚本自动映射 DASHSCOPE_API_KEY）。
# export DATA_VLM_PROVIDER="token-plan"
# export ARK_VISION_API_KEY="${DASHSCOPE_API_KEY}"      # Token Plan Key
# export ARK_VISION_BASE_URL="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
# export ARK_VISION_MODEL="qwen3.8-flash"               # TP 内任意视觉理解模型
# 百炼 STD 的 qwen3-vl-plus 需按量额度（12B 曾 403 仅免费额度模式），非默认选择。

# ── 06 销售考核（共享后端，start_shared_backend.sh 已内置 token-plan 分支） ────
# export ASSESSMENT_LLM_PROVIDER="token-plan"
# export ASSESSMENT_LLM_MODEL="qwen3.8-flash"
# export QUIZ_OFFLINE_MODE="false"                 # 显式离线出题时置 true

# ── 07 LLM 网关（Stage 12A：Chat/Embedding 双凭据拆分，回落历史 ARK_*） ────────
# export LLM_CHAT_API_KEY="${DASHSCOPE_API_KEY}"        # Chat → Token Plan
# export LLM_CHAT_BASE_URL="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
# export LLM_CHAT_MODEL="qwen3.8-flash"
# export LLM_EMBEDDING_API_KEY="${DASHSCOPE_STANDARD_API_KEY}"  # Embedding → 百炼标准
# export LLM_EMBEDDING_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
# export LLM_EMBEDDING_MODEL="text-embedding-v3"
