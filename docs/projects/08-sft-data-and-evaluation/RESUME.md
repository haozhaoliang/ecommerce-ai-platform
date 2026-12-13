# Résumé / 大模型 SFT 数据工程与离线评估系统

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**大模型 SFT 数据工程与离线评估系统** · Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。 知乎微调课程代码是参考流水线；平台增加审核导出、摘要清单、离线评估及清单验证。

- 要求 approved、审核时间、审核人和结构化角色。
- 固定规则处理手机号等格式，不能作为完全匿名化保证。
- 规范化后的消息内容作为 SHA-256 标识。
- 会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。

定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。

## English project entry

**LLM SFT Data Engineering and Offline Evaluation** · Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1

A reviewed data source needs reproducible SFT exports, verifiable partitions and simple evaluation of predictions already generated. Retains authorized fine-tuning references. Platform work covers approved-data export, snapshots, offline metrics and verification.

- Read authorized labeled rows.
- Validate role order and sample digest.
- Deterministic train and evaluation groups.
- Verify artifact or score external predictions.

Synthetic contracts cover export governance, metrics, tampering and split leakage. The UI explicitly reports that training has not run.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- 固定规则处理手机号等格式，不能作为完全匿名化保证。
- 规范化后的消息内容作为 SHA-256 标识。
- 会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。

- Read authorized labeled rows.
- Validate role order and sample digest.
- Deterministic train and evaluation groups.
### LLM Application Engineer

- 会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。
- 版本是三个文件摘要构成的指纹。
- 校验来源声明与实际样本哈希的对应关系。

- Validate role order and sample digest.
- Deterministic train and evaluation groups.
- Verify artifact or score external predictions.
### Forward Deployed Engineer (FDE)

- 验证器检查同一会话不能跨分区。
- EM 比较去空白后的整条预测，分值可复算。
- 字符多重集交叠，不反映事实正确性或语义同义。

- Deterministic train and evaluation groups.
- Verify artifact or score external predictions.
- Read authorized labeled rows.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

导出、完整性校验和已有预测评估由独立 CLI 执行。结果不证明已训练模型，也不证明消除语义近重复。

Separate CLI paths export, verify, and score existing predictions. Digests and group checks do not establish training success or semantic isolation.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
