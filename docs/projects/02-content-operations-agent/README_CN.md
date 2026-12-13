# 人机协同式电商内容运营 Agent

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../02-content-agent/README.md)

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。

## 角色与技术栈

运营人员、审稿人、素材审核人员. Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

启动 02、独立 PostgreSQL 和共享认证，设置文本与图片为离线。选择候选主题、审阅草稿。交付用例额外配置商品和 SKU 及专用身份。

![人机协同式电商内容运营 Agent running example](../../screenshots/02-topic-review.png)

## 架构与业务流程

```mermaid
flowchart LR
    N0["Operator / scoped session"] -->|"request"| N1["LangGraph and checkpoints"]
    N1["LangGraph and checkpoints"] -->|"validation"| N2["Human decision"]
    N2["Human decision"] -->|"dispatch"| N3["Asset API"]
```

```mermaid
flowchart LR
    N0["主题输入 / Topic request"] -->|"input"| N1["人工选题 / Topic selection"]
    N1["人工选题 / Topic selection"] -->|"state"| N2["编辑与复核 / Draft review"]
    N2["编辑与复核 / Draft review"] -->|"result"| N3["素材交付 / Asset delivery"]
```

## 代码与契约

[`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py)

start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

## 工程难点

- **工作流与 Agent**。外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。
- **检查点**。PostgreSQL 保存线程状态，thread_id 标记中断位置。
- **选题中断**。先写候选再 interrupt 等待用户选择，避免系统替用户确认。
- **人工驳回**。Command 根据拒绝和反馈跳回 write_draft。

- **人工驳回后需要继续同一草稿**。通过 checkpoint 和 Command 回到写作节点并携带反馈。
- **文案审核通过与商品素材入库是不同动作**。版本与 SKU 同时传给专用交付节点，进入 05 待审核。

## 证据范围与贡献

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

xiaohongshu_v2-main。复用图和界面，平台集成服务身份、SKU 交付和用量台账。

驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。
