# Architecture and technical deep dive / 大模型 SFT 数据工程与离线评估系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。 A reviewed data source needs reproducible SFT exports, verifiable partitions and simple evaluation of predictions already generated.

## Runtime and contracts

Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1. Static and evaluation CLI independent; export uses SQLAlchemy and a read-only authorized reviewed-data connection.. 输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。

[`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) · [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) · [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) · [`lora_config.json`](../../../08-model-finetuning/lora_config.json) · [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Authorized SFT export and verification

The export reads approved rows from an authorized SQLAlchemy connection with a required session prefix. The static page does not start these CLIs. Prediction evaluation is a separate command with no model execution.

导出通过已授权的 SQLAlchemy 连接读取已审核数据，必须显式指定会话前缀。静态页不启动 CLI，预测评估也是独立命令，无模型执行。

[Mermaid](diagrams/dataset-architecture.mmd) · [SVG](diagrams/dataset-architecture.svg) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [prepare_sft.py L73](../../../08-model-finetuning/prepare_sft.py#L73) · [verify_dataset.py L12](../../../08-model-finetuning/verify_dataset.py#L12) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8)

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

### Deterministic split and sanitization

The requested 80/10/10 policy partitions SHA-256 buckets, not exact proportions on small datasets. Content hashes cover normalized messages. A missing session_id falls back to record ID; rule masking and digest deduplication do not guarantee semantic anonymization or near-duplicate detection.

80/10/10 是 SHA-256 桶比例，小样本条数不会强制按比例切齐。内容哈希以规范化后的消息为输入。缺会话 ID 时回退到记录 ID，规则脱敏与字节去重无法覆盖所有语义近似或身份线索。

[Mermaid](diagrams/grouped-split.mmd) · [SVG](diagrams/grouped-split.svg) · [prepare_sft.py L10](../../../08-model-finetuning/prepare_sft.py#L10) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [test_close_data_portal.py](../../../tests/test_close_data_portal.py) · [dataset-offline.json](../../evaluation/dataset-offline.json)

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

### Manifest verification and leakage checks

The verifier detects mismatches relative to the manifest. A digest is not a signature. Guarantees cover declared session groups and repeated exact content, not semantic leakage between different conversations.

校验器检测实际文件与清单之间的不一致。摘要不具备签名认证能力。检查覆盖声明的会话组和精确重复内容，不能证明不同会话不存在语义泄漏。

[Mermaid](diagrams/manifest-verification.mmd) · [SVG](diagrams/manifest-verification.svg) · [verify_dataset.py L12](../../../08-model-finetuning/verify_dataset.py#L12) · [test_close_data_portal.py](../../../tests/test_close_data_portal.py) · [dataset_benchmark.py](../../../scripts/evaluation/dataset_benchmark.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  IN["Manifest and three fixed JSONL files"] --> F["Re-read bytes; recompute hashes and line counts"]
  F --> H{"Hashes, counts and version match?"}
  H -->|no| X["Reject tampered or incomplete export"]:::error
  H -->|yes| COLL["Recompute per-sample hashes"]
  COLL --> Q{"Declared sources match actual rows?<br/>No duplicate digest or cross-split group?"}
  Q -->|no| L["Reject source mismatch, duplicate or session leakage"]:::error
  Q -->|yes| OK["verified=true with counts and group summary"]
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Offline prediction scoring

The evaluator consumes precomputed predictions. It removes whitespace and compares full strings for EM; character F1 uses multiset overlap, including repeated characters. It measures neither inference quality in production nor factual grounding.

评估输入是已生成的预测。先去空白，再按整串计算 EM，字符 F1 用多重集交集，保留重复字计数。这个评估不反映生产推理表现或事实可靠性。

[Mermaid](diagrams/prediction-metrics.mmd) · [SVG](diagrams/prediction-metrics.svg) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8) · [dataset_benchmark.py](../../../scripts/evaluation/dataset_benchmark.py)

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

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 审核门禁 | 要求 approved、审核时间、审核人和结构化角色。 | 为什么修改正文后必须确认结构化对话同步？ |
| 会话划分 | 会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。 | 说明按行划分为何造成会话泄漏。 |
| 泄漏防范 | 验证器检查同一会话不能跨分区。 | 语义近重复需要额外检测。 |

## Technical Deep Dive

### 审核门禁

要求 approved、审核时间、审核人和结构化角色。

讨论与验证。为什么修改正文后必须确认结构化对话同步？

### 正则脱敏

固定规则处理手机号等格式，不能作为完全匿名化保证。

讨论与验证。抽样核对语义可识别信息。

### 样本去重

规范化后的消息内容作为 SHA-256 标识。

讨论与验证。相同内容不同原始记录如何处理？

### 会话划分

会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。

讨论与验证。说明按行划分为何造成会话泄漏。

### 清单版本

版本是三个文件摘要构成的指纹。

讨论与验证。改动一个文件怎样影响验证？

### 来源完整性

校验来源声明与实际样本哈希的对应关系。

讨论与验证。摘要不是签名，如何理解威胁边界？

### 泄漏防范

验证器检查同一会话不能跨分区。

讨论与验证。语义近重复需要额外检测。

### 精确匹配

EM 比较去空白后的整条预测，分值可复算。

讨论与验证。解释 F1 可能高而 EM 为零。

### 字符 F1

字符多重集交叠，不反映事实正确性或语义同义。

讨论与验证。列出需要人评的电商例子。

### 训练边界

LoRA 配置状态为未训练，评估消费已有预测，不执行推理。

讨论与验证。面试时区分数据导出、训练、推理与评估。

## Engineering cases / 工程案例

### 逐行随机拆分存在同会话泄漏风险

- 实现。改用确定性会话分组，按内容摘要去重并保留来源清单。
- 证据。prepare_sft.py；合成分组回归。
- 限制。不消除跨会话语义相似样本。

### 数据集传输后需要确认未被更改

- 实现。新增只读校验 CLI，比对摘要、版本、计数与来源分组。
- 证据。verify_dataset.py；篡改和分组冲突测试。
- 限制。依赖可信清单，未实现签名。

## Evidence and implementation limits

定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。 Synthetic contracts cover export governance, metrics, tampering and split leakage. The UI explicitly reports that training has not run.

知乎微调课程代码是参考流水线；平台增加审核导出、摘要清单、离线评估及清单验证。 Retains authorized fine-tuning references. Platform work covers approved-data export, snapshots, offline metrics and verification.
