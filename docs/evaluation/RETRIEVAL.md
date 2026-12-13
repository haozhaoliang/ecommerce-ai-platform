# Synthetic retrieval comparison / 合成检索对照与消融

Run from the repository root after installing the locked 01 dependencies.

```bash
OMP_NUM_THREADS=1 01-ai-customer-service/customer-service/.venv/bin/python -B scripts/evaluation/retrieval_benchmark.py \
  --dataset /tmp/commerce-retrieval-fixture.json \
  --output /tmp/commerce-retrieval-report.json
```

The fixture generator fixes 12 synthetic products, each with ten question patterns. The benchmark uses published public documents, one expected document per case, and asks for up to three results. It invokes the same `RAG.search` path as the customer-service module with alternative retrieval and ranking options that are available only through internal calls. The scripted rewrite and confirmed SKU in the contextual cases are fixture inputs. This does not measure whether a real model infers the same SKU or rewrite. These questions represent 120 generated cases, not 120 independently annotated observations.

| Variant | Recall@3 | MRR | Median ms |
| --- | ---: | ---: | ---: |
| Dense, test-hash | 0.767 | 0.739 | 1.551 |
| BM25Plus | 0.758 | 0.736 | 2.164 |
| RRF hybrid | 0.775 | 0.742 | 2.439 |
| RRF + overlap rerank | 0.650 | 0.636 | 2.606 |
| RRF + overlap + explicit scope + fixture rewrite | 0.908 | 0.908 | 2.256 |
| Full fixture minus explicit scope | 0.717 | 0.704 | 2.797 |
| Full fixture minus fixture rewrite | 0.725 | 0.725 | 1.992 |
| Full fixture minus local reranker | 1.000 | 1.000 | 2.208 |

[Machine-readable results, precision, NDCG and miss IDs](retrieval-offline.json). Only local query execution is timed. The run used macOS on x86_64, Python 3.11.5 and one OpenMP thread, with 0 external calls. Single relevant-document recall equals hit rate. Precision uses fixed K, including empty result slots. Exact latency will vary per host.

召回提升来自明确范围和题库提供的改写线索，只能证明组件在该受控语料上的变化。本地词项重排在该语料拉低召回，不能将该结论外推到远程 Cross-Encoder。结果不用于改变现有默认重排策略。动态价格、过期库存、人工转接、知识撤回和权限属于契约测试范围。本报告不声称完成真实模型问答、代理规划准确率或大样本泛化评估。
