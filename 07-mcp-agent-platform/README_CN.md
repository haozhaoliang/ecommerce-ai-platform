# 07 MCP 与 Agent 共享服务

本项目保留 MCP Gateway、LLM Gateway、RAG、Memory、Prompt Hub、项目认证、Token 配额和示例 Agent 的原有服务边界。

```bash
cp .env.example .env
uv sync
uv run python scripts/start_all_services.py
```

HTTP 网关建议映射到 8007，健康检查为 `/api/health`。项目 API Key 只从环境变量读取；未配置密钥时受保护接口不会接受空 Key。

轻量管理页可执行 `cd management && python -m http.server 3007`。

课程 Markdown 和原知识数据未迁入公开候选仓库。
