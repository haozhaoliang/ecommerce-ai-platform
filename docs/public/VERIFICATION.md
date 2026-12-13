# Verification and evidence / 验证范围与证据

[Current release verification](../evaluation/DELIVERY.md) · [Architecture](ARCHITECTURE.md) · [Reproduction and setup](../deployment/LOCAL_DEVELOPMENT.md) · [Screenshot gallery](../screenshots/README.md)

## Evidence levels / 证据分层

| Evidence | What was observed | Scope |
| --- | --- | --- |
| Pre-release browser run from a clean source archive with existing dependencies | Seven checks passed. Guide and synthetic file, SKU delivery and receipt hash, 05 download and approval, 04 text and publication, 01 offline ID/version citation, 06 draft/source preview, and candidate exclusion. | Five modules and a guide. This run reused dependencies and zero external model calls. |
| Pre-release targeted regression | 19 selected 01 tests passed. TypeScript checks passed for the four demo frontends. During release preparation, 3 readiness and budget unit tests passed. | Selected checks only. This describes the earlier v0.1.0 snapshot. |
| Earlier real-provider workflow on synthetic data | 01 returned a cited answer for newly published knowledge. 02 completed text selection, draft, review and delivery to 05 with offline artwork. 06 saved a real generated question as pending review with the published source. | Separate bounded runs. These results are historical and were not repeated for documentation. |
| Earlier real ASR and browser export on synthetic speech | A 35.553-second source produced one transcript and one clip plan. The plan spans 0.160–35.584 s. The exported ZIP contained one decodable MP4, measured at 35.47 s. | Real ASR and chat fed the plan. The resumed analysis reused the stored ASR result. A later ASR request returned `Arrearage`. |
| Documentation update | Captured 02 offline topic selection and 08 static status. Verified Mermaid rendering and documentation links. | These checks did not repeat previous real-provider or cross-module acceptance. |
| Earlier provider and gateway contract checks | Embedding returned 1,024 dimensions and rerank ranked the expected sample first. 07 health and project authorization were checked separately. | Adapter and access checks. They do not establish retrieval quality at scale or validate all external 07 tools. |

这些是不同环境、不同范围的证据。发布前源码归档复用了已装依赖，通过 7 项浏览器检查；另有 01 的 19 项定向回归、演示前端 TypeScript 校验和发布准备期间的 3 项单元测试。历史真实服务使用合成数据，覆盖 01 引用、02 文本交付、03 转录/分析/导出和 06 单题草稿。向量维度、重排首位和 07 鉴权属于单项契约证据。最近一次真实 ASR 因 `Arrearage` 失败。文档专项复用这些结果，真实模型调用为零。

## Repeatable checks / 复验入口

| Check | Where to look |
| --- | --- |
| Five-module browser path and role isolation | [Browser smoke](../../scripts/interview_browser_smoke.py) |
| HTTP contracts, byte integrity, publish and withdraw | [Isolated acceptance](../../scripts/interview_acceptance.py) |
| Shared identity and RBAC, clip receipts and quiz ownership | [Identity regression](../../tests/test_stage1_identity.py), [clip delivery](../../tests/test_stage5_clip_delivery.py), [quiz preview permissions](../../tests/test_quiz_preview_permissions.py) |
| Readiness and budget guardrails | [Targeted tests](../../tests/test_interview_readiness.py), [02 ledger regression](../../tests/test_stage11_budget_ledger.py) |
| Clipping edge cases | [03 tests](../../03-live-clipping-agent/backend/tests) cover offline mode, task progress and lifecycle, export and ASR provider contracts. |
| Provider comparison and retrieval boundary | [01 enterprise tests](../../01-ai-customer-service/customer-service/tests/enterprise), [embedding isolation](../../shared/ai-sale-suite/backend/tests/test_stage12c_embedding_isolation.py), [native rerank](../../shared/ai-sale-suite/backend/tests/test_commerce_reranker_native.py) |

```bash
bash scripts/interview_demo.sh --browser-smoke
shared/ai-sale-suite/backend/.venv/bin/python -B scripts/interview_acceptance.py
```

Browser checks require Playwright from the 01 dev dependency group and compatible Chromium. After syncing the locked 01 environment, install its browser with `01-ai-customer-service/customer-service/.venv/bin/python -m playwright install chromium`, or set `INTERVIEW_CHROMIUM_EXECUTABLE` to an existing compatible Chromium executable. The launcher creates separate runtime state and closes the temporary services. The browser test begins with a completed synthetic video task and its checked-in MP4. It checks delivery and download bytes rather than transcribing the clip. Test code remains available without publishing internal logs, model prompts, raw traces, credentials or database extracts.

浏览器验收需要 Playwright 和兼容的 Chromium。浏览器路径从已完成的合成任务开始，核对交付和下载字节。日志、模型输入输出原文、凭据和数据库导出保持在本地。

## Known gaps / 已知缺口

Production load, production security review, live image generation, cloud RTC and GPU fine-tuning have no complete public acceptance evidence. See the current release verification for archive installation and CI coverage. 08 output counts and sample metrics must come from the actual data supplied by the reader. An offline fixture or provider health probe is insufficient evidence of live model quality.

从零安装、完整 CI、生产负载和安全、真实配图、云 RTC、GPU 微调暂无完整公开验收。08 指标应由用户提供的实际样本产生，离线夹具与服务存活检查不能用于评价真实模型质量。
