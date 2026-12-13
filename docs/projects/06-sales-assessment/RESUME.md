# Résumé / AI 销售培训与智能考核系统

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**AI 销售培训与智能考核系统** · React, FastAPI, PostgreSQL, Pydantic, optional chat assessment

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。 ai-sale-course-main。保留共享考核功能；平台扩展商品知识来源、审核状态与待复核预览。

- 商品知识出题要求有效商品编码，来源为已发布可信知识。
- 保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。
- 离线模板和 LLM 来源、模式分别记账。
- 新题先草稿，只有批准后才能进入考生路径。

离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。

## English project entry

**AI Sales Training and Assessment** · React, FastAPI, PostgreSQL, Pydantic, optional chat assessment

Sales teams need source-linked draft questions, reviewer-only answer previews and a separate candidate lifecycle. Reused the recorded assessment baseline. Added published source linkage, draft review and permission-checked previews.

- Filter verified product knowledge.
- Offline template or configured model.
- Reviewer sees protected preview.
- Approval and ownership checks.

Offline browser evidence covers reviewer and candidate isolation. Earlier real generation saved one source-linked draft.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- 保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。
- 离线模板和 LLM 来源、模式分别记账。
- 新题先草稿，只有批准后才能进入考生路径。

- Filter verified product knowledge.
- Offline template or configured model.
- Reviewer sees protected preview.
### LLM Application Engineer

- 新题先草稿，只有批准后才能进入考生路径。
- 审核员可在批准前看到题干、答案和已有来源。
- 保存 attempt owner 并限制跨账号读取和写入。

- Offline template or configured model.
- Reviewer sees protected preview.
- Approval and ownership checks.
### Forward Deployed Engineer (FDE)

- 模型作为辅助评判，人工可以另行复核。
- 答案提交需要完整题号与合法状态。
- quiz 来源和审核字段由既有迁移定义。

- Reviewer sees protected preview.
- Approval and ownership checks.
- Filter verified product knowledge.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

来源保存在试卷级别。服务端分别保护复核预览和开考，尚未验证代表性评分准确率。

Provenance is quiz-level. Protected review and start paths are separate; representative grading accuracy remains unevaluated.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
