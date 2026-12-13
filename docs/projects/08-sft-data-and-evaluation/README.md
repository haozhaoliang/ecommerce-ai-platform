# LLM SFT Data Engineering and Offline Evaluation

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/08-sft-data-and-evaluation/)

![dataset evidence](../../portfolio/artwork/08-overview-en.svg)

A session hash assigns groups deterministically. Export verification and prediction scoring are separate commands.

[Offline status screen · pipeline entry](../../screenshots/08-training-status.png)

### Use case and design

- **Target users** · LLM data engineers, annotation reviewers and offline evaluation engineers
- **Business problem** · Conversation data needs review and sanitization. Overlapping sessions inflate evaluation and exports need integrity checks.
- **Engineering approach** · Split deterministically by session, export JSONL and a SHA-256 manifest, and score existing predictions using independent EM and character F1 utilities.

**How to reproduce this workflow** · Run the evaluator with synthetic JSONL and inspect split counts and tamper detection. The static status page identifies entry points.

**Engineering contribution** · Added reviewed-data export, manifest checks, cross-split checks and offline evaluation.

**Recorded engineering results** · The synthetic fixture records 62 inputs, two rejections, splits of 50/4/6, and successful tamper rejection. Prediction metrics use three existing predictions.

**Known limits** · The fixture checks exact overlaps and manifest integrity. The public capture is an offline status screen. GPU training has not been carried out.

#### What each technology does

| Technology | Role in project 08 |
| --- | --- |
| [Python / SQLAlchemy](../../../docs/projects/08-sft-data-and-evaluation/diagrams/dataset-architecture.mmd) | Read authorized records with an explicit session prefix and a human approval gate. |
| [Regex / SHA-256](../../../docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | Apply rule-based PII redaction, then deduplicate canonical messages by hash. |
| [Session Hash / Grouped Split](../../../docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | Use a session ID or record ID for deterministic grouped splits. |
| [JSONL / Manifest](../../../docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | Write three JSONL splits with file hashes, counts, group information and version. |
| [Leakage Check](../../../docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | Check exact duplicates and session overlaps across splits; semantic leakage requires separate analysis. |
| [EM / character F1](../../../docs/projects/08-sft-data-and-evaluation/diagrams/prediction-metrics.mmd) | Normalize whitespace and measure exact match plus character multiset overlap on existing predictions. |

![SFT data preparation and grouped splitting](../../portfolio/artwork/08-split-en.svg)

![Dataset integrity and offline scoring](../../portfolio/artwork/08-evaluation-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../08-model-finetuning/README_CN.md)

A reviewed data source needs reproducible SFT exports, verifiable partitions and simple evaluation of predictions already generated.

## Shortest demo

Inspect the static status page, evaluate supplied synthetic predictions, then verify a dataset exported from an authorized reviewed source.

![LLM SFT Data Engineering and Offline Evaluation running example](../../screenshots/08-training-status.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Authorized SFT export and verification

The export reads approved rows from an authorized SQLAlchemy connection with a required session prefix. The static page does not start these CLIs. Prediction evaluation is a separate command with no model execution.

[Mermaid](diagrams/dataset-architecture.mmd) · [SVG](diagrams/dataset-architecture.svg) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [prepare_sft.py L73](../../../08-model-finetuning/prepare_sft.py#L73) · [verify_dataset.py L12](../../../08-model-finetuning/verify_dataset.py#L12) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8)

![Authorized SFT export and verification](diagrams/dataset-architecture.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  USER["Data engineer CLI invocation"] --> A["prepare_sft.py · required session prefix"]
  A --> DB[("Authorized reviewed dataset<br/>labeled_conversations")]:::data
  DB --> AP{"Human approval and usable messages?"}
  AP -->|"no"| RJ["Reject with reason"]
  AP -->|"yes"| CLEAN["Redact + dedup + group by session"]
  CLEAN --> FILES[("train, validation, test JSONL<br/>manifest.json with hashes")]:::data
  FILES --> VERIFY["verify_dataset.py · read-only integrity checks"]
  EVAL["Separate CLI + precomputed prediction JSONL"] --> SCORE["Exact match and char-overlap F1"]
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Deterministic split and sanitization

The requested 80/10/10 policy partitions SHA-256 buckets, not exact proportions on small datasets. Content hashes cover normalized messages. A missing session_id falls back to record ID; rule masking and digest deduplication do not guarantee semantic anonymization or near-duplicate detection.

[Mermaid](diagrams/grouped-split.mmd) · [SVG](diagrams/grouped-split.svg) · [prepare_sft.py L10](../../../08-model-finetuning/prepare_sft.py#L10) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [test_close_data_portal.py](../../../tests/test_close_data_portal.py) · [dataset-offline.json](../../evaluation/dataset-offline.json)

![Deterministic split and sanitization](diagrams/grouped-split.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  S["Rows in stable id order"] --> HUMAN{"approved and reviewer metadata present?"}
  HUMAN -->|no| BAD["Record rejection reason; no body"]:::error
  HUMAN -->|yes| STRUCT{"Parsed user/assistant list with valid turn order?"}
  STRUCT -->|no| BAD
  STRUCT -->|yes| PII["Regex redaction and stripped message text"]
  PII --> H{"SHA-256 of canonical messages already seen?"}
  H -->|yes| BAD
  H -->|no| GROUP["Group hash of session_id or record ID"]
  GROUP --> BUCKET["int(first 8 hex chars, 16) % 100"]
  BUCKET -->|0 to 79| TR["train.jsonl"]
  BUCKET -->|80 to 89| VA["validation.jsonl"]
  BUCKET -->|90 to 99| TE["test.jsonl"]
  TR --> M["Manifest: file hashes, counts, source groups, version"]
  VA --> M
  TE --> M
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Offline prediction scoring

The evaluator consumes precomputed predictions. It removes whitespace and compares full strings for EM; character F1 uses multiset overlap, including repeated characters. It measures neither inference quality in production nor factual grounding.

[Mermaid](diagrams/prediction-metrics.mmd) · [SVG](diagrams/prediction-metrics.svg) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8) · [dataset_benchmark.py](../../../scripts/evaluation/dataset_benchmark.py)

![Offline prediction scoring](diagrams/prediction-metrics.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  P["JSONL with reference and prediction"] --> E{"At least one row?"}
  E -->|no| R["Raise ValueError"]:::error
  E -->|yes| W["Remove whitespace from both strings"]
  W --> EM["Exact match · whole string comparison"]
  W --> C["Multiset overlap · Counter(ref) ∩ Counter(pred)"]
  C --> F["F1 = 2 × overlap / (len(ref) + len(pred))<br/>both empty → 1"]
  EM --> AVG["Average each metric across actual rows"]
  F --> AVG
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

</details>

## Roles and stack

data engineers, evaluators and reviewers. Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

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
