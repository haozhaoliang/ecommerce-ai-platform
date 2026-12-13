# RBAC 权限矩阵

| 角色 | 默认状态 | 主要权限 |
|---|---|---|
| `super_admin` | 仅CLI初始化 | 八个系统、用户/角色/授权、配置、模型、审计及本地服务管理 |
| `business_admin` | 管理员授权 | 业务数据和治理流程 |
| `operator` | 管理员授权 | 02运营及已授权素材流程 |
| `data_admin` | 管理员授权 | 04数据治理、知识审核 |
| `reviewer` | 管理员授权 | 素材/知识审核与发布 |
| `sales` | 管理员授权 | 06销售考核及本人业务数据 |
| `customer_service` | 管理员授权 | 01客服及会话回流 |
| `ai_engineer` | 管理员授权 | 07工具、模型资源和审计 |
| `guest` | 新注册默认 | 无子系统访问权限，等待审批 |

系统访问通过 `rbac_user_system_access` 单独授予；功能权限通过角色关联。后端依赖默认拒绝，前端隐藏菜单不是安全边界。

## Identity and service boundaries / 身份与服务边界

```mermaid
sequenceDiagram
    actor User
    participant Portal as Portal
    participant Auth as Shared auth and RBAC
    participant UI as SSO-enabled module UI
    participant Delivery as 02 or 03 backend
    participant Shared as Shared asset API
    User->>Portal: Sign in with shared account
    Portal->>Auth: POST /api/auth/login
    Auth-->>Portal: Shared token and user state
    Portal-->>User: One-time code
    User->>UI: Open module with code
    UI->>Portal: Consume code once
    Portal-->>UI: Shared access token
    UI->>Auth: Resolve identity and granted access
    Delivery->>Auth: Sign in as its service account
    Auth-->>Delivery: Scoped bearer token
    Delivery->>Shared: Deliver or look up SKU with service token
    Shared->>Shared: Check endpoint permission, SKU and replay state
```

The illustrated SSO bootstrap is implemented in the local portal and supporting UIs such as 02 and 04–06. The one-time code is kept in portal memory for 60 seconds and consumed on exchange. Shared system access and role permissions are distinct. 01 Integrated maps explicit shared roles and validates task ownership. 07 authorizes protected routes with a project key independent of shared SSO. 08's status page is static.

SSO 一次性短码含服务端期限，兑换后删除。02/03 使用独立服务身份向共享交付接口授权，05、04 的人工审核与发布由各自权限控制。01 Integrated 还检查客服角色和任务归属。07 的项目 Key 与门户身份独立。

## Controls and limits / 控制与边界

| Control | Implemented behavior and scope |
| --- | --- |
| Human approvals | 02 must resume human selection and review; 05 reviews asset suitability; 04 controls knowledge publication; 06 protects preview and keeps human review separate from AI grading. |
| Least privilege | Service identities receive named permissions. `knowledge.public` gates the trusted snapshot, and case-specific guards protect review and attempt ownership. Anonymous health is separate from protected routes. |
| Replay and provenance | Receipt keys and digests preserve provenance across retries. Review records and source refs are traceable. RAG final citations track the validated version. |
| Budgets | 01 has task and external budgets, 02 writes usage entries, and 07 has in-memory project accounting. The portal reads available ledger data. These mechanisms have different counting and durability semantics. |
| Auditing | [RBAC service](../../shared/ai-sale-suite/backend/app/services/rbac.py) and workflow routes record selected privileged events. Trace/evidence and audit logs serve different purposes. The repository contains no private run logs or credentials. |
| Deployment limits | Local identity paths and service credentials need environment-specific deployment hardening. Multi-instance SSO, persistent project quotas, production security testing and recovery are unverified. |

Sources include [portal SSO](../../portal/server.py), [authorization dependencies](../../shared/ai-sale-suite/backend/app/deps/__init__.py), [service provisioning](../../scripts/provision_service_identity.py), [gateway authentication](../../07-mcp-agent-platform/gateway/auth.py) and [quota middleware](../../07-mcp-agent-platform/gateway/quota.py).
