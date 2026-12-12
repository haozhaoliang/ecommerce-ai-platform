# 05 AI 素材中心

本项目复用 `shared/ai-sale-suite/backend` 的素材元数据、对象存储、OCR、隐私打码、VLM 描述和知识导出能力。独立前端默认打开 `/materials`，后端暂与项目 04、06 共享。

```bash
cd shared/ai-sale-suite/backend && uv run uvicorn app.main:app --port 8004
cd 05-ai-asset-center/frontend && npm ci && npm run dev
```

对象存储密钥必须通过本地 `.env` 配置，仓库只保留空模板。

