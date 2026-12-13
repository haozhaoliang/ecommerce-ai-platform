# Architecture decisions / 架构决策

[System architecture](../public/ARCHITECTURE.md) · [Capabilities](AI_CAPABILITY_MATRIX.md)

| Decision | Alternative and trade-off | Evidence |
| --- | --- | --- |
| Live facts through a guarded business API | Indexing price and stock would ease lookup, but a static document cannot establish current availability. An independent price result survives an old stock observation. | [01 application and tools](../projects/01-grounded-commerce-support/ARCHITECTURE.md) |
| Known SKU before optional rewrite | Applying model-generated rewrites before fixing scope could allow retrieval from another product. Empty scope now exits before rewrite. The tool requires an explicit known code, which avoids guessing a reference. | [Added scope test](../../tests/test_rag_explicit_scope.py) |
| RRF before configured rerank | Score summation would mix unlike scales. RRF uses order only. Further reranking can be valuable but uses a separate provider/heuristic and can change recall. | [Synthetic ablation](../evaluation/RETRIEVAL.md) |
| Human content gates and resume | Automatic publication is simpler but removes topic and editorial accountability. Checkpointing reuses the same thread and leaves deployment dependent on a database. | [02 design](../projects/02-content-operations-agent/ARCHITECTURE.md) |
| 04–06 shared database and API | Independent services would require explicit distributed identity and state coordination. The shared backend keeps current governance boundaries clear; cross-module tests are required on schema changes. | [Data model](../public/DATA_MODEL.md) |
| Stable receipt and payload digest | Retries by file name or raw checksum alone cannot distinguish the business operation from changed content under one delivery identity. | [05 design](../projects/05-sku-asset-delivery/ARCHITECTURE.md) |
| Project-scoped MCP | APIs can call providers directly. Where tools are shared, MCP helps discovery and dispatch. Separate clients remain supported and current quota is process-local. | [07 design](../projects/07-mcp-tool-gateway/ARCHITECTURE.md) |
| Session-group dataset split and verification | Uniform random row splits can leak the same conversation. Stable hashing preserves groups, though small splits are not exactly proportional. A checksum is not a signature. | [08 design](../projects/08-sft-data-and-evaluation/ARCHITECTURE.md) |

These records describe current design reasoning. Existing upstream architecture is attributed in the [source manifest](../SOURCE_MANIFEST.md). The SKU contract and manifest verification are changes in this release.
