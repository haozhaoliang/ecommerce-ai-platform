# LLM SFT Data Engineering and Offline Evaluation

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../08-model-finetuning/README_CN.md)

A reviewed data source needs reproducible SFT exports, verifiable partitions and simple evaluation of predictions already generated.

## Roles and stack

data engineers, evaluators and reviewers. Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Inspect the static status page, evaluate supplied synthetic predictions, then verify a dataset exported from an authorized reviewed source.

![LLM SFT Data Engineering and Offline Evaluation running example](../../screenshots/08-training-status.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Reviewed rows or predictions"] -->|"request"| N1["Export or evaluation CLI"]
    N1["Export or evaluation CLI"] -->|"validation"| N2["Grouping and format checks"]
    N2["Grouping and format checks"] -->|"dispatch"| N3["JSONL + manifest"]
```

```mermaid
flowchart LR
    N0["已审核输入 / Approved input"] -->|"input"| N1["脱敏与去重 / Redact and deduplicate"]
    N1["脱敏与去重 / Redact and deduplicate"] -->|"state"| N2["会话分组 / Group and split"]
    N2["会话分组 / Group and split"] -->|"result"| N3["校验与评分 / Verify and evaluate"]
```

## Code and contracts

[`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) · [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) · [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) · [`lora_config.json`](../../../08-model-finetuning/lora_config.json) · [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py)

Static and evaluation CLI independent; export uses SQLAlchemy and a read-only authorized reviewed-data connection.

## Engineering trade-offs

- Read authorized labeled rows
- Validate role order and sample digest
- Deterministic train and evaluation groups
- Verify artifact or score external predictions

- Validate role order and sample digest.
- Verify artifact or score external predictions.

## Evidence and contributions

Synthetic contracts cover export governance, metrics, tampering and split leakage. The UI explicitly reports that training has not run.

Retains authorized fine-tuning references. Platform work covers approved-data export, snapshots, offline metrics and verification.

See the architecture dossier for failure boundaries, alternatives and supporting code.
