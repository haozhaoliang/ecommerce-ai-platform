# Interview guide / 企业 MCP 工具与模型服务网关

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。 MCP_Agent-master/mcp-demo。复用共享工具；平台修改会话生命周期、目录适配和联通证据。 历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。

## 3 分钟项目介绍

按角色（应用开发者、网关维护者及服务账号）、实际运行路径、一个可重现异常和验证证据展开。启动独立网关与四个工具服务，先看公开 health，再用独立项目 Key 查询受保护接口；可单独展示目录 stdio。 复盘 首次调用后 HTTP 500 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#http-tool-discovery-and-call-lifecycle)。以 GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。 为入口，沿着 [`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) · [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) · [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) · [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) 说明代码责任、状态门禁及降级。最后交代 无项目 Key 拒绝受保护接口；配额进程内且重启清空；存活或工具发现不代替真实 Provider 测试。

## 20 道实现与验证题

### 1. 协议边界的实现和边界是什么？

前端使用业务 HTTP；网关到服务使用 MCP。 建议沿 [`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「协议边界」的验收或反例？

解释 Tool Calling 与 MCP 的层次差异。 记录输入、所走分支及实际状态。前端使用业务 HTTP；网关到服务使用 MCP。

### 3. 工具发现的实现和边界是什么？

网关按服务连接管理并调用 list tools。 建议沿 [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「工具发现」的验收或反例？

查找健康结果中工具计数的来源。 记录输入、所走分支及实际状态。网关按服务连接管理并调用 list tools。

### 5. 模型路由的实现和边界是什么？

LLM 服务独立报告自身模型能力，不能外推全平台共用。 建议沿 [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「模型路由」的验收或反例？

01 客服和 07 的默认路径区别。 记录输入、所走分支及实际状态。LLM 服务独立报告自身模型能力，不能外推全平台共用。

### 7. 项目身份的实现和边界是什么？

X-API-Key 对应项目，门户 JWT 不等价。 建议沿 [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「项目身份」的验收或反例？

匿名 /api/quota/usage 的受保护状态。 记录输入、所走分支及实际状态。X-API-Key 对应项目，门户 JWT 不等价。

### 9. 配额的实现和边界是什么？

QuotaTracker 只在进程内。 建议沿 [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「配额」的验收或反例？

如何说明多进程和重启限制？ 记录输入、所走分支及实际状态。QuotaTracker 只在进程内。

### 11. HTTP 会话的实现和边界是什么？

FastMCP 的 stateless_http 配置修复连续会话边界。 建议沿 [`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「HTTP 会话」的验收或反例？

比较受退出影响的有状态会话与当前路径。 记录输入、所走分支及实际状态。FastMCP 的 stateless_http 配置修复连续会话边界。

### 13. stdio的实现和边界是什么？

目录工具以独立子进程处理 SDK 协议。 建议沿 [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「stdio」的验收或反例？

对比 streamable HTTP 的地址与生命周期。 记录输入、所走分支及实际状态。目录工具以独立子进程处理 SDK 协议。

### 15. 目录只读的实现和边界是什么？

有共享目录配置时使用专用身份按准确 SKU 查询。 建议沿 [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「目录只读」的验收或反例？

验证未知 SKU 和失效 token。 记录输入、所走分支及实际状态。有共享目录配置时使用专用身份按准确 SKU 查询。

### 17. 存储的实现和边界是什么？

Chroma 服务处理知识检索，Memory 使用 SQLite。 建议沿 [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「存储」的验收或反例？

解释为什么两者的状态不可混作全平台数据库。 记录输入、所走分支及实际状态。Chroma 服务处理知识检索，Memory 使用 SQLite。

### 19. Prompt的实现和边界是什么？

Prompt Hub 提供模板服务，当前没有由此推导出的全平台版本治理。 建议沿 [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「Prompt」的验收或反例？

说明怎样验收真正的 prompt rollout。 记录输入、所走分支及实际状态。Prompt Hub 提供模板服务，当前没有由此推导出的全平台版本治理。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

8007 HTTP gateway; 9001–9004 MCP; optional shared catalog for the separate stdio server. 启动独立网关与四个工具服务，先看公开 health，再用独立项目 Key 查询受保护接口；可单独展示目录 stdio。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

QuotaTracker 只在进程内。 GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

网关按服务连接管理并调用 list tools。 有共享目录配置时使用专用身份按准确 SKU 查询。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

无项目 Key 拒绝受保护接口；配额进程内且重启清空；存活或工具发现不代替真实 Provider 测试。 Chroma 服务处理知识检索，Memory 使用 SQLite。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

比较受退出影响的有状态会话与当前路径。 历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。

## 5 道故障及决策追问

### 26. 如何复盘「首次调用后 HTTP 500」？

下游 FastMCP 调整为无状态 HTTP 会话，避免关闭会话破坏任务组。 可核对 shared/*/server.py；历史连续健康与工具发现。 目前证据未涵盖生产并发。

### 27. 如何复盘「需要复用商品查询工具」？

stdio 目录适配通过共享服务读取可售数，保留离线合成路径。 可核对 stdio_catalog_server.py；历史与 REST 结果核对。 示例接入不代表所有业务模块经 07。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

8007 HTTP gateway; 9001–9004 MCP; optional shared catalog for the separate stdio server. 接着核对契约与身份。GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。

### 29. 如何向面试官解释截图与真实调用证据的范围？

历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

无项目 Key 拒绝受保护接口；配额进程内且重启清空；存活或工具发现不代替真实 Provider 测试。 说明怎样验收真正的 prompt rollout。

## 容易受到质疑的内容和补强建议

历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。 复习「HTTP 会话」的对照实验与「需要复用商品查询工具」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

检索与记忆工具绑定已认证的项目 ID。QuotaTracker 仅进程内按日期计数，独立目录 stdio 不经过 HTTP 网关。

RAG and memory are bound to the authenticated project. Quota is process-local, and the catalog stdio adapter bypasses the HTTP Gateway.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
