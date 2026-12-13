# 08 Model Training and Fine-tuning / 模型训练与微调

[部署](../docs/deployment/LOCAL_DEVELOPMENT.md) · [验收范围](../docs/public/VERIFICATION.md) · [源码来源](../docs/SOURCE_MANIFEST.md)

08 separates approved-data preparation, offline prediction evaluation and a training reference pipeline. The tools help inspect dataset provenance and evaluate predictions that already exist. Training remains an explicit, separate research activity.

| Entry | Input and output |
| --- | --- |
| [prepare_sft.py](prepare_sft.py) | `build` takes approved records with an explicit session prefix. It redacts content, deduplicates and assigns deterministic session-level 80/10/10 splits. It writes messages JSONL and a SHA-256 manifest with `trained: false`. |
| [evaluate_predictions.py](evaluate_predictions.py) | `evaluate` takes JSONL rows with `reference` and `prediction`. It computes whitespace-normalized exact match and character-overlap F1, and rejects empty input. Keep `id` and `model_version` in the file for traceability. |
| [lora_config.json](lora_config.json), [reference pipeline](reference_pipeline) | LoRA/QLoRA/SFT and evaluation reference scripts for separately configured environments and authorized datasets |
| [Static status page](frontend/index.html) | Documents current capabilities and explicitly states that training has not run. |

通过 `DATABASE_URL` 访问独立的已审核数据源，数据库账号与授权在环境侧配置。训练前检查导出的脱敏与样本来源。按会话拆分减少记录跨集合的泄漏，不能消除全部语义重叠。EM 和字符 F1 用于离线对照，不能替代电商事实正确性、人工评审或业务指标。

```bash
# From the repository root. The page performs no training or inference.
python3 -m http.server 3008 --bind 127.0.0.1 --directory 08-model-finetuning/frontend
python3 08-model-finetuning/evaluate_predictions.py path/to/synthetic_predictions.jsonl
# With the shared Python environment and an authorized, isolated database:
shared/ai-sale-suite/backend/.venv/bin/python 08-model-finetuning/prepare_sft.py --session-prefix synthetic- --output .runtime/demo-dataset
```

Public [data/portal tests](../tests/test_close_data_portal.py) cover deterministic, redacted exports on synthetic fixtures. The training page has been viewed offline. No GPU training, trained weight distribution, DPO implementation or domain-performance comparison is evidenced here.
