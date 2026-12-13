# 大模型 SFT 数据工程与离线评估系统

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../08-model-finetuning/README_CN.md)

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。

## 角色与技术栈

数据工程师、评估及审核人员. Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

打开静态页后用合成预测运行 evaluate_predictions.py。用独立已审核库导出，执行 verify_dataset.py 核对清单。

![大模型 SFT 数据工程与离线评估系统 running example](../../screenshots/08-training-status.png)

## 架构与业务流程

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
