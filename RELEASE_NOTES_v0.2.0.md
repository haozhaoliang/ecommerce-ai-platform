# v0.2.0 — Project dossiers and offline engineering verification

- Added eight bilingual project dossiers, dedicated architectures, résumé entries, and 240 technical interview questions and answers. The eight projects remain part of one monorepo.
- Added an explicit SKU evidence boundary ahead of optional RAG rewrite, plus a dataset verifier for file digests, version, counts, provenance and cross-split membership.
- Added a 120-case deterministic synthetic retrieval comparison. Hybrid fusion, explicit scope, fixture rewrite and local overlap rerank are reported independently. The local reranker lowered recall on this fixture.
- Bound the MCP gateway’s retrieval and memory tool scope to the authenticated project, with six isolated API regression tests.
- Added offline CI and a scoped Docker Core bootstrap. The normal isolated browser launcher still runs five modules.
- The clean macOS archive passed 269 Agent/RAG/dataset tests, 28 clipping contract tests, five frontend builds and seven browser workflow checks. The host reused its PostgreSQL/pgvector tools and Chromium. Third-party model calls: zero.

The release does not claim representative model quality, verified GPU training, a one-command deployment for all eight modules or production-scale testing. See [the delivery verification record](https://github.com/haozhaoliang/ecommerce-ai-platform/blob/v0.2.0/docs/evaluation/DELIVERY.md) and [project index](https://github.com/haozhaoliang/ecommerce-ai-platform/blob/v0.2.0/docs/portfolio/PROJECT_INDEX.md).
