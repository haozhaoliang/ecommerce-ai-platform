# Delivery verification / 工程交付验收

[Current CI](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml) · [Historical verification](../public/VERIFICATION.md) · [Reproduction](../deployment/LOCAL_DEVELOPMENT.md)

The table below records a historical local release validation. The current commit has its own hosted CI and Pages checks. The historical run used a clean archive plus its change set, fresh Python virtual environments and fresh npm dependency installations on macOS x86_64, Python 3.11.5, and Node.js 26.7.0. The host's already installed PostgreSQL/pgvector binaries and Chromium were reused. PostgreSQL's demo database was new and isolated.

| Area | Result | Evidence |
| --- | --- | --- |
| 01 and scripted Agent contracts | PASS | 269 tests including enterprise Agent, MCP loopback transport, evidence, scope and 08 dataset regressions. Models were mocked or scripted. This does not measure real tool selection accuracy. |
| 07 project binding | PASS | Six in-process API tests use synthetic project identities and a stubbed downstream. Conflicting scope is rejected before dispatch. |
| 03 contracts | PASS | 28 tests for ASR adapter selection, lifespan, progress, export and task handling. |
| 02–06 frontend builds | PASS | Five npm builds in the clean archive; 03–06 also run TypeScript checks as part of build. 04–06 emitted large-chunk recommendations. |
| Database baseline and SQL migrations | PASS | A new temporary PostgreSQL instance loaded pgvector, started the shared API with the explicit psycopg2 driver and replayed all eight migrations. The Docker image runtime is separately covered by the hosted Compose job. |
| Browser workflow | PASS | Seven checks from `bash scripts/interview_demo.sh --browser-smoke` across 01, 03, 04, 05 and 06 with isolated stores. |
| RAG | PASS | [120 synthetic retrieval cases](RETRIEVAL.md), baseline and ablations. Local overlap harmed recall on this fixture. |
| Data engineering | PASS | [Synthetic verifier output](dataset-offline.json), reproducible via `python3 scripts/evaluation/dataset_benchmark.py`. |
| Documentation | PASS | Linked project pages and Markdown anchors checked. Mermaid rendered with Chromium. The historical inventory in that run counted 42 figures. |
| Runtime coverage | PARTIAL PASS | Fresh archive and dependencies on one macOS machine. The browser suite covers the five demo modules. 02, 07, 08 have independent roles and distinct evidence, and no eight-module one-command result is claimed. |
| Real providers, GPU and production SLA | NOT VERIFIED | Zero third-party model calls in this release work. Refer to historical provider results only within scope. |

## Commands

```bash
PYTHONPATH=01-ai-customer-service/customer-service \
  01-ai-customer-service/customer-service/.venv/bin/python -m pytest -q \
  tests/test_rag_explicit_scope.py tests/test_close_data_portal.py tests/test_mcp_project_scope.py \
  01-ai-customer-service/customer-service/tests/enterprise
(cd 03-live-clipping-agent/backend && .venv/bin/python -m pytest -q tests)
bash scripts/interview_demo.sh --browser-smoke
python3 scripts/check_public_docs.py
python3 scripts/evaluation/dataset_benchmark.py
```

The separate [runbook](../operations/RUNBOOK.md) describes the narrowly scoped Compose profile, data recovery and operational boundaries. Check the live CI page for actual results on the hosted runner. No independent penetration test, production load run, or open-ended security guarantee is recorded.

For the current source-linked gallery, see the [44-figure ledger](../public/DIAGRAM_REVIEW.md). The latest commit-specific CI and public browser evidence are linked from the [current GitHub Release](https://github.com/haozhaoliang/ecommerce-ai-platform/releases/latest).
