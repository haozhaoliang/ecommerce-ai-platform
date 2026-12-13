# Local setup and reproduction / 本地安装与复现

[English README](../../README.md) · [中文首页](../../README_CN.md) · [Verification scope](../public/VERIFICATION.md)

## Five-module offline quickstart / 五模块离线快速启动

Use an ordinary local user with Bash, Python 3.11, uv, Node.js 22.12+ and npm. Install PostgreSQL command-line tools with the pgvector extension for that installation. The scripts need `initdb`, `pg_ctl`, and `psql` together. Set `INTERVIEW_PG_BIN` if `pg_config` points to a different installation. The launcher keeps databases, logs and temporary credentials in a run-specific environment.

安装 Bash、Python 3.11、uv、Node.js 22.12+、npm，以及装有对应 pgvector 扩展的 PostgreSQL 工具。启动器从本地分配端口，创建隔离数据和临时账号。以下命令从仓库根目录执行。

```bash
(cd shared/ai-sale-suite/backend && uv sync --locked --python 3.11)
(cd 01-ai-customer-service/customer-service && uv sync --locked --python 3.11)
(cd 03-live-clipping-agent/backend && uv sync --locked --extra demo --python 3.11)
for project in 03-live-clipping-agent 04-data-platform 05-ai-asset-center 06-sales-assessment; do
  (cd "$project/frontend" && npm ci) || exit 1
done
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

1. Open the URL printed by the launcher. Use the temporary credentials in your own terminal.
2. In 03, open the completed synthetic task. Download the original fixture from the guide. Deliver the fixture to 05 with the guide's exact SKU.
3. In 05, download and inspect the receipt's media, approve the asset and submit it to 04.
4. In 04, supply a verified product knowledge paragraph, approve, then publish.
5. In 01, ask about the exact SKU and inspect the knowledge ID/version. In 06 generate one question and inspect its source using the reviewer account. The sales account should not have the reviewer preview.
6. Stop with Ctrl+C. Review isolated local logs under `.runtime/browser-demo/` as needed.

打开终端打印的导航地址，使用临时账号。按 03 交付、05 审核、04 补正文并发布、01 查看引用、06 复核和考生权限的顺序体验。Ctrl+C 关闭服务。本流程无须原数据库和真实模型密钥，历史验收复用了已安装依赖。

## Independent module setup / 八模块独立启动

| Module | Independent setup and demo |
| --- | --- |
| [01 Customer service](../../01-ai-customer-service/customer-service/README.md) | Locked Python dependencies, FastAPI on 8000, standalone synthetic mode or integrated shared roles. Read a source and inspect the evidence panel. |
| [02 Content Agent](../../02-content-agent/README.md) | Python requirements + constraints, disposable PostgreSQL for checkpoints and an explicitly configured shared auth API, Vue/Vite via npm, API on 8002 and UI on 3002. Select a topic and review a draft before trying delivery. |
| [03 Live Clipping](../../03-live-clipping-agent/README.md) | Locked backend, explicit task storage and ASR/LLM configuration; API on 8003, React UI on 3003. Native FFmpeg is needed for server-side media operations. Export or deliver a prepared synthetic clip. |
| [04 Data Platform](../../04-data-platform/README_CN.md) | Shared API on 8004, frontend on 3004. Open the knowledge review page and inspect publication eligibility. |
| [05 Asset Center](../../05-ai-asset-center/README_CN.md) | Shared API plus local or configured object storage, frontend on 3005. Inspect a receipt and its file. |
| [06 Sales Assessment](../../06-sales-assessment/README_CN.md) | Shared API and an explicitly configured quiz mode, frontend on 3006. Generate then preview a question with a reviewer identity. |
| [07 MCP Platform](../../07-mcp-agent-platform/README_CN.md) | Separate uv environment, HTTP gateway on 8007 and MCP services on 9001–9004; optional UI on 3007. View public health before configuring protected project calls. |
| [08 Training utilities](../../08-model-finetuning/README_CN.md) | Static page on 3008, standard-library offline prediction evaluator and SQLAlchemy export utility. Reproduce sample evaluation with your own synthetic JSONL. |

The standalone [portal server](../../portal/server.py) runs with `python3 portal/server.py` on port 3000. It reports configured endpoints and their health. Its status cards are not a substitute for database migrations, authorized service calls or a verified workflow. Default ports above apply to local standalone profiles; the isolated launcher uses dynamic loopback ports.

### Shared backend for 04, 05 and 06

Provision a disposable PostgreSQL database with pgvector and configure `DATABASE_URL`, a private `AI_SALE_JWT_SECRET_KEY`, and `MATERIAL_STORAGE_PROVIDER=local` with a private writable `MATERIAL_LOCAL_ROOT`. See the [root example](../../.env.example) and [backend configuration](../../shared/ai-sale-suite/backend/app/config.py). Use the [versioned SQL migrations](../../infrastructure/postgres/migrations) for the schema, including quiz source/review fields, and create explicit local identities using the [admin bootstrap](../../scripts/init_super_admin.py). The [isolated launcher](../../scripts/interview_demo.py) is the working example for database creation, migrations, storage and seed data. Run the API from the repository root after the shared uv installation:

```bash
bash scripts/start_shared_backend.sh
# In separate terminals, repeat for 04-data-platform, 05-ai-asset-center and 06-sales-assessment:
(cd 04-data-platform/frontend && npm ci && npm run dev)
```

For cross-app delivery, provision least-privilege service identities with [the provisioning script](../../scripts/provision_service_identity.py) in your disposable environment and configure matching credentials in 02 or 03. Shared login alone does not grant the 01 role mapping, and 07 uses separate project credentials.

04–06 共用 PostgreSQL/pgvector、JWT、角色与素材存储配置。已有测试库需应用对应迁移。独立前端启动后通过共享后台完成授权。跨模块交付需要专用服务身份和可用素材存储。首次体验可跳过手工配置。

## Providers and tests / 模型模式与复验

| Area | Offline path | Real path |
| --- | --- | --- |
| 01 | Deterministic demo extraction from published text; hash embedding and local ranking available | Configure chat, embedding or rerank independently as needed |
| 02 | `CONTENT_AGENT_PROVIDER=offline` and `IMAGE_PROVIDER=offline` | Explicit text provider and separate image configuration with appropriate credentials |
| 03 | Completed task fixture for the guided demo, or the explicit backend offline mock path | Configured ASR and analysis adapters. ASR credits and media constraints must be available |
| 04–06 shared backend | Local storage, local retrieval options and quiz template demo | Configure embedding, rerank, text/vision and assessment independently where used |
| 07–08 | Health, authorized tool discovery or local 08 utilities | 07 model services require explicit project/provider credentials; 08 training needs separate setup |

A configured provider mode can have external side effects and costs. Use local-only secrets, review provider environment examples and set an explicit call budget before any real model run. Some legacy 04 distillation paths have a documented deterministic fallback if credentials are absent. Treat that result as offline. Workflow failure, provider failure and publication eligibility remain separate.

真实服务配置不随仓库分发。Provider 失败与显式离线要分别标记。04 的部分旧知识提炼入口缺配置时可走规则回退，该输出仍属离线。浏览器自动验收命令和历史证据见[验证范围](../public/VERIFICATION.md)。
