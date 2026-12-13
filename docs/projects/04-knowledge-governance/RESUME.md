# Résumé / 企业商品知识治理与发布平台

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**企业商品知识治理与发布平台** · React, FastAPI, SQLAlchemy, PostgreSQL, pgvector

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。 ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。

- 交付标识和视频元数据可追溯，独立正文决定客服可用内容。
- pending、approved、published 和 withdrawn 由服务端约束。
- 知识发布模型维护 ID 和版本，消费侧以版本核对引用。
- knowledge.public 门控可信快照，知识审核权限独立。

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

## English project entry

**Product Knowledge Governance Platform** · React, FastAPI, SQLAlchemy, PostgreSQL, pgvector

Teams need a traceable transition from a source asset to reviewed customer-facing knowledge and a revocable version. Reused ai-sale governance and UI; platform changes cover SKU linkage, publication and withdrawal integration.

- Source and SKU are linked.
- Reviewer verifies publishable facts.
- Approved version reaches verified snapshot.
- Consumer eligibility is removed.

Synthetic browser and contract checks cover publication, withdrawal and downstream consumption. Historical VLM and distillation are separate scoped observations.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- pending、approved、published 和 withdrawn 由服务端约束。
- 知识发布模型维护 ID 和版本，消费侧以版本核对引用。
- knowledge.public 门控可信快照，知识审核权限独立。

- Source and SKU are linked.
- Reviewer verifies publishable facts.
- Approved version reaches verified snapshot.
### LLM Application Engineer

- knowledge.public 门控可信快照，知识审核权限独立。
- 撤回使知识失去已发布且已验证资格，保留来源以供审计。
- complete 代表消费方能据此同步完整可信集合。

- Reviewer verifies publishable facts.
- Approved version reaches verified snapshot.
- Consumer eligibility is removed.
### Forward Deployed Engineer (FDE)

- 兼容旧资料的可空幂等键用于防重复导入。
- 共享 pgvector 适配器和 01本地 FAISS 是不同边界。
- 有配置时可用模型辅助产出候选，后续人工审批继续执行。

- Approved version reaches verified snapshot.
- Consumer eligibility is removed.
- Source and SKU are linked.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

素材批准、知识正文审批、版本发布为独立动作。01 读授权快照，06 在共享后端直接读已发布知识。

Asset review and knowledge publication are separate. 01 fetches a snapshot; 06 reads verified articles within the shared backend.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
