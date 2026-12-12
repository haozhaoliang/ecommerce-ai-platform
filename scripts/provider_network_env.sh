#!/usr/bin/env bash
# 为当前项目进程准备安全的 CA 与阿里域名直连环境；不读取或打印任何密钥。
set -euo pipefail

export NO_PROXY="${NO_PROXY:-},token-plan.cn-beijing.maas.aliyuncs.com,localhost,127.0.0.1"
export no_proxy="$NO_PROXY"

# 优先使用当前 Python 环境的 certifi，避免继承失效的系统/Anaconda CA 路径。
PYTHON_BIN="${PYTHON_BIN:-python}"
if [ -n "${VIRTUAL_ENV:-}" ] && [ -x "$VIRTUAL_ENV/bin/python" ]; then
  PYTHON_BIN="$VIRTUAL_ENV/bin/python"
fi
CERTIFI_PATH="$("$PYTHON_BIN" -c 'import certifi; print(certifi.where())' 2>/dev/null || true)"
if [ -n "$CERTIFI_PATH" ] && [ -f "$CERTIFI_PATH" ]; then
  export SSL_CERT_FILE="$CERTIFI_PATH"
  export REQUESTS_CA_BUNDLE="$CERTIFI_PATH"
  export CURL_CA_BUNDLE="$CERTIFI_PATH"
else
  echo "未找到当前 Python 环境的 certifi CA 文件" >&2
  exit 1
fi
