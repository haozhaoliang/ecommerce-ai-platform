# Architecture and technical deep dive / 大模型 SFT 数据工程与离线评估系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。 A reviewed data source needs reproducible SFT exports, verifiable partitions and simple evaluation of predictions already generated.

## Runtime and contracts

Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1. Static and evaluation CLI independent; export uses SQLAlchemy and a read-only authorized reviewed-data connection.. 输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。

[`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) · [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) · [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) · [`lora_config.json`](../../../08-model-finetuning/lora_config.json) · [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py)

## Architecture

```mermaid
flowchart LR
    N0["Reviewed rows or predictions"] -->|"request"| N1["Export or evaluation CLI"]
    N1["Export or evaluation CLI"] -->|"validation"| N2["Grouping and format checks"]
    N2["Grouping and format checks"] -->|"dispatch"| N3["JSONL + manifest"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["已审核输入 / Approved input"] -->|"input"| N1["脱敏与去重 / Redact and deduplicate"]
    N1["脱敏与去重 / Redact and deduplicate"] -->|"state"| N2["会话分组 / Group and split"]
    N2["会话分组 / Group and split"] -->|"result"| N3["校验与评分 / Verify and evaluate"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Reviewed rows or predictions
    participant K as Export or evaluation CLI
    participant G as Grouping and format checks
    participant S as JSONL + manifest
    C->>K: Submit
    K->>G: Validate reviewed sample
    alt Eligible
        G-->>K: Validated state
        K->>S: Verify or score independently
        S-->>K: Result or reference
        K-->>C: Artifact verification or metrics
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Reviewed rows or predictions" as Input
    state "Export or evaluation CLI" as Check
    state "Grouping and format checks" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

未审核或格式异常拒绝；跨分组和摘要不一致时 verifier 失败。规则脱敏需要人工复查，摘要不具备签名认证功能。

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
