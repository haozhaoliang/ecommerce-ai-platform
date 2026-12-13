# Interview guide / 大模型 SFT 数据工程与离线评估系统

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

需要将人工审核的数据转换为可复查的训练样本，并对已有预测做透明的离线评估。 知乎微调课程代码是参考流水线；平台增加审核导出、摘要清单、离线评估及清单验证。 定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。

## 3 分钟项目介绍

按角色（数据工程师、评估及审核人员）、实际运行路径、一个可重现异常和验证证据展开。打开静态页后用合成预测运行 evaluate_predictions.py。用独立已审核库导出，执行 verify_dataset.py 核对清单。 复盘 逐行随机拆分存在同会话泄漏风险 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#manifest-verification-and-leakage-checks)。以 输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。 为入口，沿着 [`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) · [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) · [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) · [`lora_config.json`](../../../08-model-finetuning/lora_config.json) · [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py) 说明代码责任、状态门禁及降级。最后交代 未审核或格式异常拒绝；跨分组和摘要不一致时 verifier 失败。规则脱敏需要人工复查，摘要不具备签名认证功能。

## 20 道实现与验证题

### 1. 审核门禁的实现和边界是什么？

要求 approved、审核时间、审核人和结构化角色。 建议沿 [`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「审核门禁」的验收或反例？

为什么修改正文后必须确认结构化对话同步？ 记录输入、所走分支及实际状态。要求 approved、审核时间、审核人和结构化角色。

### 3. 正则脱敏的实现和边界是什么？

固定规则处理手机号等格式，不能作为完全匿名化保证。 建议沿 [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「正则脱敏」的验收或反例？

抽样核对语义可识别信息。 记录输入、所走分支及实际状态。固定规则处理手机号等格式，不能作为完全匿名化保证。

### 5. 样本去重的实现和边界是什么？

规范化后的消息内容作为 SHA-256 标识。 建议沿 [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「样本去重」的验收或反例？

相同内容不同原始记录如何处理？ 记录输入、所走分支及实际状态。规范化后的消息内容作为 SHA-256 标识。

### 7. 会话划分的实现和边界是什么？

会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。 建议沿 [`lora_config.json`](../../../08-model-finetuning/lora_config.json) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「会话划分」的验收或反例？

说明按行划分为何造成会话泄漏。 记录输入、所走分支及实际状态。会话组经哈希落入 80/10/10 桶，小样本比例非严格相等。

### 9. 清单版本的实现和边界是什么？

版本是三个文件摘要构成的指纹。 建议沿 [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「清单版本」的验收或反例？

改动一个文件怎样影响验证？ 记录输入、所走分支及实际状态。版本是三个文件摘要构成的指纹。

### 11. 来源完整性的实现和边界是什么？

校验来源声明与实际样本哈希的对应关系。 建议沿 [`prepare_sft.py`](../../../08-model-finetuning/prepare_sft.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「来源完整性」的验收或反例？

摘要不是签名，如何理解威胁边界？ 记录输入、所走分支及实际状态。校验来源声明与实际样本哈希的对应关系。

### 13. 泄漏防范的实现和边界是什么？

验证器检查同一会话不能跨分区。 建议沿 [`verify_dataset.py`](../../../08-model-finetuning/verify_dataset.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「泄漏防范」的验收或反例？

语义近重复需要额外检测。 记录输入、所走分支及实际状态。验证器检查同一会话不能跨分区。

### 15. 精确匹配的实现和边界是什么？

EM 比较去空白后的整条预测，分值可复算。 建议沿 [`evaluate_predictions.py`](../../../08-model-finetuning/evaluate_predictions.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「精确匹配」的验收或反例？

解释 F1 可能高而 EM 为零。 记录输入、所走分支及实际状态。EM 比较去空白后的整条预测，分值可复算。

### 17. 字符 F1的实现和边界是什么？

字符多重集交叠，不反映事实正确性或语义同义。 建议沿 [`lora_config.json`](../../../08-model-finetuning/lora_config.json) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「字符 F1」的验收或反例？

列出需要人评的电商例子。 记录输入、所走分支及实际状态。字符多重集交叠，不反映事实正确性或语义同义。

### 19. 训练边界的实现和边界是什么？

LoRA 配置状态为未训练，评估消费已有预测，不执行推理。 建议沿 [`test_close_data_portal.py`](../../../tests/test_close_data_portal.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「训练边界」的验收或反例？

面试时区分数据导出、训练、推理与评估。 记录输入、所走分支及实际状态。LoRA 配置状态为未训练，评估消费已有预测，不执行推理。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

Static and evaluation CLI independent; export uses SQLAlchemy and a read-only authorized reviewed-data connection. 打开静态页后用合成预测运行 evaluate_predictions.py。用独立已审核库导出，执行 verify_dataset.py 核对清单。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

版本是三个文件摘要构成的指纹。 输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

固定规则处理手机号等格式，不能作为完全匿名化保证。 EM 比较去空白后的整条预测，分值可复算。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

未审核或格式异常拒绝；跨分组和摘要不一致时 verifier 失败。规则脱敏需要人工复查，摘要不具备签名认证功能。 字符多重集交叠，不反映事实正确性或语义同义。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

摘要不是签名，如何理解威胁边界？ 定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。

## 5 道故障及决策追问

### 26. 如何复盘「逐行随机拆分存在同会话泄漏风险」？

改用确定性会话分组，按内容摘要去重并保留来源清单。 可核对 prepare_sft.py；合成分组回归。 不消除跨会话语义相似样本。

### 27. 如何复盘「数据集传输后需要确认未被更改」？

新增只读校验 CLI，比对摘要、版本、计数与来源分组。 可核对 verify_dataset.py；篡改和分组冲突测试。 依赖可信清单，未实现签名。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

Static and evaluation CLI independent; export uses SQLAlchemy and a read-only authorized reviewed-data connection. 接着核对契约与身份。输入为 approved 结构化对话或预测 JSONL；输出三份 messages JSONL、manifest，或 EM 和字符 F1 摘要。

### 29. 如何向面试官解释截图与真实调用证据的范围？

定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

未审核或格式异常拒绝；跨分组和摘要不一致时 verifier 失败。规则脱敏需要人工复查，摘要不具备签名认证功能。 面试时区分数据导出、训练、推理与评估。

## 容易受到质疑的内容和补强建议

定向合成测试覆盖脱敏、去重、会话拆分、摘要损坏和泄漏拒绝。状态页标记未执行训练。参考脚本未报告 GPU 训练结果。 复习「来源完整性」的对照实验与「数据集传输后需要确认未被更改」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

导出、完整性校验和已有预测评估由独立 CLI 执行。结果不证明已训练模型，也不证明消除语义近重复。

Separate CLI paths export, verify, and score existing predictions. Digests and group checks do not establish training success or semantic isolation.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
