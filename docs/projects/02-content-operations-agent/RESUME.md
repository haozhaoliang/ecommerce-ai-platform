# Résumé / 人机协同式电商内容运营 Agent

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**人机协同式电商内容运营 Agent** · Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。 xiaohongshu_v2-main。复用图和界面，平台集成服务身份、SKU 交付和用量台账。

- 外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。
- PostgreSQL 保存线程状态，thread_id 标记中断位置。
- 先写候选再 interrupt 等待用户选择，避免系统替用户确认。
- Command 根据拒绝和反馈跳回 write_draft。

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

## English project entry

**Human-in-the-Loop Content Operations Agent** · Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX

Campaign teams need to choose the topic, review generated copy and control exactly which version is delivered against a SKU. Reused the recorded content-agent baseline; platform contributions include scoped delivery, SKU linkage and provider usage tracking.

- FastAPI workflow start.
- interrupt waits for selection.
- approve or loop to draft.
- delivery node sends approved version.

The screenshot shows the offline topic gate. A historical real-text run delivered after human review while keeping artwork offline.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- PostgreSQL 保存线程状态，thread_id 标记中断位置。
- 先写候选再 interrupt 等待用户选择，避免系统替用户确认。
- Command 根据拒绝和反馈跳回 write_draft。

- FastAPI workflow start.
- interrupt waits for selection.
- approve or loop to draft.
### LLM Application Engineer

- Command 根据拒绝和反馈跳回 write_draft。
- 注册与登录代理共享 auth，02 用匹配的签名配置读取共享 token。
- 工作流接口基于绑定身份定位线程。

- interrupt waits for selection.
- approve or loop to draft.
- delivery node sends approved version.
### Forward Deployed Engineer (FDE)

- 图片和文本提供方分别显式设置，文本通过不代表真实图像已生成。
- 交付同时需要 Product ID 和 SKU ID，缺两者表示未请求。
- 交付节点换取短期 bearer 并请求 05，匿名路径不可用。

- approve or loop to draft.
- delivery node sends approved version.
- FastAPI workflow start.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

补充说明 AsyncPostgresSaver 以 thread_id 保存中断状态，两个 interrupt 由人工决定。文本和图片 Provider 独立。

Explain the two human interrupts and thread-scoped PostgreSQL checkpoints. Text and image provider settings are independent.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
