# 06 AI 销售考核

本项目复用 `shared/ai-sale-suite/backend` 的知识出题、销售作答、LLM 评分、人工复核和历史记录能力。独立前端默认打开 `/quiz`，后端暂与项目 04、05 共享。

```bash
cd shared/ai-sale-suite/backend && uv run uvicorn app.main:app --port 8004
cd 06-sales-assessment/frontend && npm ci && npm run dev
```

LLM 评分仅作为辅助意见，必须保留人工复核状态和评分依据。

