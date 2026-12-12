# 04 AI 数据中台

本项目复用 `shared/ai-sale-suite/backend` 的 ETL、清洗、脱敏、暂存审核、知识发布和训练数据导出能力。独立前端默认打开 `/admin`，后端暂与项目 05、06 共享，避免复制三套成熟业务逻辑。

```bash
cd shared/ai-sale-suite/backend && uv run uvicorn app.main:app --port 8004
cd 04-data-platform/frontend && npm ci && npm run dev
```

当前迁移阶段不包含真实微信数据库；请只使用合法合成数据。

