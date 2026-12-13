# 大模型 SFT 数据工程与离线评估系统

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/08-sft-data-and-evaluation/)

![数据工程与评估](../../portfolio/artwork/08-overview-zh.svg)

会话哈希决定固定分组。导出校验与预测评分各自是独立命令。

[离线状态页 · 数据工程入口](../../screenshots/08-training-status.png)

### 业务场景与设计

- **目标用户** · LLM 数据工程、标注审核和离线评估人员
- **业务痛点** · 聊天数据需要人工审核与脱敏。同一会话跨训练和测试会放大离线指标，数据集也需要完整性校验。
- **解决方案与选型** · 按会话哈希确定性拆分，输出 JSONL 与 SHA-256 清单，独立 CLI 对已有预测计算 EM 和字符 F1。

**如何复现此流程** · 用合成 JSONL 复现评估，核对数据集计数和篡改拒绝。静态状态页只用于查看入口。

**个人工程贡献** · 增加已审核数据导出、摘要清单、泄漏检查和离线评估。

**已有工程验证** · 可复现的合成数据检查记录为 62 条输入、2 条拒绝、50/4/6 拆分，并拒绝被篡改的文件。预测指标基于 3 条已有预测。

**已知限制** · 夹具检查精确重复及清单完整性。公开截图为离线状态页。未执行 GPU 训练。

#### 技术栈各负责什么

| 技术 | 在 08 中的职责 |
| --- | --- |
| [Python / SQLAlchemy](../../../docs/projects/08-sft-data-and-evaluation/diagrams/dataset-architecture.mmd) | 显式会话前缀约束授权导出，只处理人工确认的记录。 |
| [Regex / SHA-256](../../../docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | 对消息正文做规则脱敏，再按规范消息哈希去重。 |
| [Session Hash / Grouped Split](../../../docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | 用 session ID 或记录 ID 做确定性分桶，保证同会话进入同一集合。 |
| [JSONL / Manifest](../../../docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | 导出三套 JSONL 和文件摘要、计数、来源组及版本清单。 |
| [Leakage Check](../../../docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | 检查精确重复与会话跨集合，无法代替语义泄漏分析。 |
| [EM / 字符 F1](../../../docs/projects/08-sft-data-and-evaluation/diagrams/prediction-metrics.mmd) | 已有预测与参考答案去空白后做整串匹配与字符多重集重叠，按实际样本平均。 |

![SFT 数据清洗、脱敏与拆分](../../portfolio/artwork/08-split-zh.svg)

![完整性校验与离线评分](../../portfolio/artwork/08-evaluation-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../08-model-finetuning/README_CN.md)

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。

## 最短操作路径

打开静态页后用合成预测运行 evaluate_predictions.py。用独立已审核库导出，执行 verify_dataset.py 核对清单。

![大模型 SFT 数据工程与离线评估系统 running example](../../screenshots/08-training-status.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 授权 SFT 导出与清单校验架构

导出通过已授权的 SQLAlchemy 连接读取已审核数据，必须显式指定会话前缀。静态页不启动 CLI，预测评估也是独立命令，无模型执行。

[Mermaid](diagrams/dataset-architecture.mmd) · [SVG](diagrams/dataset-architecture.svg) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [prepare_sft.py L73](../../../08-model-finetuning/prepare_sft.py#L73) · [verify_dataset.py L12](../../../08-model-finetuning/verify_dataset.py#L12) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8)

![授权 SFT 导出与清单校验架构](diagrams/dataset-architecture.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

### 脱敏、去重和确定性会话拆分

80/10/10 是 SHA-256 桶比例，小样本条数不会强制按比例切齐。内容哈希以规范化后的消息为输入。缺会话 ID 时回退到记录 ID，规则脱敏与字节去重无法覆盖所有语义近似或身份线索。

[Mermaid](diagrams/grouped-split.mmd) · [SVG](diagrams/grouped-split.svg) · [prepare_sft.py L10](../../../08-model-finetuning/prepare_sft.py#L10) · [prepare_sft.py L19](../../../08-model-finetuning/prepare_sft.py#L19) · [test_close_data_portal.py](../../../tests/test_close_data_portal.py) · [dataset-offline.json](../../evaluation/dataset-offline.json)

![脱敏、去重和确定性会话拆分](diagrams/grouped-split.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

### 离线预测 Exact Match 和字符 F1

评估输入是已生成的预测。先去空白，再按整串计算 EM，字符 F1 用多重集交集，保留重复字计数。这个评估不反映生产推理表现或事实可靠性。

[Mermaid](diagrams/prediction-metrics.mmd) · [SVG](diagrams/prediction-metrics.svg) · [evaluate_predictions.py L8](../../../08-model-finetuning/evaluate_predictions.py#L8) · [dataset_benchmark.py](../../../scripts/evaluation/dataset_benchmark.py)

![离线预测 Exact Match 和字符 F1](diagrams/prediction-metrics.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

## 角色与技术栈

数据工程师、评估及审核人员. Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) · [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) · [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) · [`lora_config.json`](../../../08-model-finetuning/lora_config.json) · [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py)

输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。

## 工程难点

- **审核门禁**。要求 approved、审核时间、审核人和结构化角色。
- **正则脱敏**。固定规则处理手机号等格式，不能作为完全匿名化保证。
- **样本去重**。规范化后的消息内容作为 SHA-256 标识。
- **会话划分**。会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。

- **逐行随机拆分存在同会话泄漏风险**。改用确定性会话分组，按内容摘要去重并保留来源清单。
- **数据集传输后需要确认未被更改**。新增只读校验 CLI，比对摘要、版本、计数与来源分组。

## 证据范围与贡献

定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。

知乎微调课程代码是参考流水线；平台增加审核导出、摘要清单、离线评估及清单验证。

未审核或格式异常拒绝；跨分组和摘要不一致时 verifier 失败。规则脱敏需要人工复查，摘要不具备签名认证功能。
