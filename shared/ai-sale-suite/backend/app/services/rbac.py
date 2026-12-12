# -*- coding: utf-8 -*-
"""RBAC 查询和初始化逻辑，默认拒绝未知权限。

Stage 1 扩展（统一身份与权限贯通）：
- 权限词表同时覆盖 01 冻结版客服权限码与共享后端业务权限码，两侧共用同一词表；
- ROLE_PERMISSIONS 为显式“角色→权限”种子矩阵，启动时幂等绑定；super_admin 仍拥有全部权限；
- customer_service_role() 提供共享角色到 01 客服角色的显式映射，管理类角色不自动获得客服身份；
- record_audit() 复用既有 rbac_audit_logs 表为业务写操作留痕，随业务事务一起提交。
"""
from sqlalchemy import and_, select
from sqlalchemy.orm import Session
from app.models.rbac import AuditLog, Permission, Role, RolePermission, UserRole, UserSystemAccess

ROLE_DESCRIPTIONS = {
    "super_admin": "平台超级管理员",
    "business_admin": "业务管理员",
    "customer_service": "客服人员",
    "operator": "运营人员",
    "data_admin": "数据管理员",
    "reviewer": "审核人员",
    "sales": "销售人员",
    "ai_engineer": "AI工程师",
    "guest": "待审批访客",
    "customer": "客服客户（01集成身份）",
    "service_content02": "02内容交付服务身份（非人类账号）",
    "service_liveclip03": "03直播切片交付服务身份（非人类账号）",
    "service_mcp07": "07 MCP目录查询服务身份（非人类账号）",
}
PERMISSIONS = {
    "portal.access": "访问统一门户",
    "system.01": "访问客服系统", "system.02": "访问运营系统",
    "system.03": "访问切片系统", "system.04": "访问数据中台",
    "system.05": "访问素材中心", "system.06": "访问销售考核",
    "system.07": "访问MCP系统", "system.08": "访问训练系统",
    "rbac.manage": "管理用户角色权限", "config.manage": "管理系统配置",
    "model.manage": "管理模型与资源", "audit.read": "查看审计日志",
    "knowledge.review": "审核和发布知识", "assessment.review": "复核销售考核",
    # ---- 01 冻结版客服权限词表（与 01 enterprise/security.py PERMISSIONS 逐码对应）----
    "chat": "客服对话", "catalog.read": "读取商品事实",
    "knowledge.public": "检索已发布公开知识", "knowledge.internal": "检索内部知识",
    "knowledge.candidate": "提交候选知识", "memory.own": "访问本人记忆",
    "list.own": "访问本人会话列表", "ticket.own": "访问本人工单",
    "ticket.manage": "管理工单", "playbook.manage": "管理话术剧本",
    "metrics.read": "读取运营指标", "developer": "开发者调试能力",
    # ---- 共享后端业务权限码（Stage 1 新增）----
    "catalog.write": "写入商品与价格库存", "knowledge.build": "构建内部知识库",
    "commerce.import": "导入商品资料暂存", "commerce.conversation.submit": "提交客服对话回流",
    "commerce.conversation.review": "审核客服对话回流",
    "asset.deliver": "接收02生成内容交付", "asset.read": "读取素材治理数据",
    "asset.register": "登记已上传素材关联",
    "materials.read": "读取素材库", "materials.write": "写入素材库",
    "quiz.take": "参加销售考核作答", "quiz.manage": "管理考核试卷",
}

# 显式角色权限种子矩阵：只授予该角色完成本职工作所需的最小权限。
# super_admin 不在此矩阵中，由 seed_rbac 绑定全部权限；business_admin/guest 暂不预绑权限，
# 需要时由超级管理员通过 RBAC 管理接口显式授权，避免猜测性放权。
ROLE_PERMISSIONS = {
    "customer_service": {
        "portal.access", "system.01", "chat", "catalog.read", "knowledge.public",
        "knowledge.internal", "knowledge.candidate", "memory.own", "list.own",
        "ticket.own", "ticket.manage", "playbook.manage", "metrics.read",
        "commerce.conversation.submit",
    },
    "customer": {
        "portal.access", "system.01", "chat", "catalog.read", "knowledge.public",
        "memory.own", "list.own", "ticket.own",
    },
    "ai_engineer": {
        "portal.access", "system.01", "system.07", "chat", "catalog.read",
        "knowledge.public", "memory.own", "list.own", "ticket.own", "developer",
    },
    "operator": {
        "portal.access", "system.02", "system.04", "system.05",
        "catalog.read", "catalog.write", "commerce.import",
        "asset.deliver", "asset.register", "asset.read",
        "materials.read", "materials.write",
    },
    "data_admin": {
        "portal.access", "system.04", "system.05", "system.06",
        "knowledge.review", "knowledge.build", "knowledge.internal",
        "commerce.import", "commerce.conversation.review", "asset.read",
        "materials.read", "materials.write", "quiz.manage", "audit.read",
    },
    "reviewer": {
        "portal.access", "system.04", "system.05", "system.06",
        "knowledge.review", "assessment.review", "asset.read",
        "commerce.conversation.review", "materials.read",
    },
    "sales": {
        "portal.access", "system.06", "quiz.take", "knowledge.public", "catalog.read",
    },
    # 服务身份：仅允许02交付链路所需写入，不授予门户或任何人类系统访问。
    "service_content02": {"asset.deliver", "asset.register"},
    # Stage 5：03切片交付仅需上传素材+登记关联+读取目录/治理数据；
    # 不授予 asset.deliver（02文本交付专用）、knowledge.review 或任何人类系统/门户访问。
    "service_liveclip03": {"materials.write", "materials.read", "asset.register", "asset.read", "catalog.read"},
    # Stage 07：07 MCP catalog_lookup 只需只读商品事实；不授予任何写入、
    # 知识审核、门户或人类系统访问权限，保持最小权限服务身份。
    "service_mcp07": {"catalog.read"},
}

# 01 冻结版 /me 契约要求 systems 含命名别名 customer_service；数字码继续兼容现有前端。
SYSTEM_ALIASES = {"01": "customer_service"}

# 共享角色 → 01 客服角色的显式映射；super_admin 等管理角色不自动映射，
# 管理员如需使用01集成身份，必须被显式授予 customer_service/ai_engineer/customer 之一。
CS_ROLE_BY_SHARED_ROLE = {
    "customer_service": "employee",
    "ai_engineer": "developer",
    "customer": "customer",
}
_CS_ROLE_PRIORITY = ("employee", "developer", "customer")


def seed_rbac(db: Session) -> None:
    """幂等种子：角色、权限词表、super_admin 全量绑定及显式角色权限矩阵。"""
    for name, description in ROLE_DESCRIPTIONS.items():
        db.query(Role).filter_by(name=name).first() or db.add(Role(name=name, description=description))
    for code, description in PERMISSIONS.items():
        db.query(Permission).filter_by(code=code).first() or db.add(Permission(code=code, description=description))
    db.commit()
    # 超级管理员拥有全部权限；不自动把普通注册用户提升为管理员。
    super_role = db.query(Role).filter_by(name="super_admin").one()
    permissions = db.query(Permission).all()
    for permission in permissions:
        if not db.query(RolePermission).filter_by(role_id=super_role.id, permission_id=permission.id).first():
            db.add(RolePermission(role_id=super_role.id, permission_id=permission.id))
    # Stage 1：按显式矩阵为业务角色绑定最小权限；已存在的绑定不重复插入。
    for role_name, codes in ROLE_PERMISSIONS.items():
        role = db.query(Role).filter_by(name=role_name).one()
        for code in sorted(codes):
            permission = db.query(Permission).filter_by(code=code).one()
            if not db.query(RolePermission).filter_by(role_id=role.id, permission_id=permission.id).first():
                db.add(RolePermission(role_id=role.id, permission_id=permission.id))
    db.commit()


def role_names(db: Session, user_id: int, legacy_role: str = "") -> set[str]:
    names = {name for (name,) in db.query(Role.name).join(UserRole, UserRole.role_id == Role.id).filter(UserRole.user_id == user_id).all()}
    if legacy_role == "admin":
        names.add("super_admin")
    return names


def has_permission(db: Session, user, permission: str) -> bool:
    names = role_names(db, user.id, getattr(user, "role", ""))
    if "super_admin" in names:
        return True
    return db.query(Permission).join(RolePermission, RolePermission.permission_id == Permission.id).join(UserRole, UserRole.role_id == RolePermission.role_id).filter(UserRole.user_id == user.id, Permission.code == permission).first() is not None


def has_system_access(db: Session, user, system_code: str) -> bool:
    if "super_admin" in role_names(db, user.id, getattr(user, "role", "")):
        return True
    return db.query(UserSystemAccess).filter_by(user_id=user.id, system_code=system_code).first() is not None


def user_permissions(db: Session, user) -> list[str]:
    """服务端计算用户实际权限码；super_admin 返回全词表，与 has_permission 短路语义一致。"""
    if "super_admin" in role_names(db, user.id, getattr(user, "role", "")):
        return sorted(PERMISSIONS)
    rows = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .filter(UserRole.user_id == user.id)
        .all()
    )
    return sorted({code for (code,) in rows})


def user_systems(db: Session, user) -> list[str]:
    """服务端计算可访问子系统：数字码加01契约别名；super_admin 覆盖全部子系统。"""
    if "super_admin" in role_names(db, user.id, getattr(user, "role", "")):
        codes = {f"{i:02d}" for i in range(1, 9)}
    else:
        codes = {x.system_code for x in db.query(UserSystemAccess).filter_by(user_id=user.id).all()}
    return sorted(codes | {SYSTEM_ALIASES[code] for code in codes if code in SYSTEM_ALIASES})


def customer_service_role(roles) -> str | None:
    """共享角色集合 → 01 客服角色；多角色按 employee>developer>customer 取优先，无映射返回 None。"""
    mapped = {CS_ROLE_BY_SHARED_ROLE[role] for role in roles if role in CS_ROLE_BY_SHARED_ROLE}
    return next((role for role in _CS_ROLE_PRIORITY if role in mapped), None)


def record_audit(db: Session, actor_user_id, action: str, target_type: str,
                 target_id=None, outcome: str = "success", detail: str | None = None) -> None:
    """复用既有 RBAC 审计表记录业务写操作；只加入当前会话，随业务事务一起提交。"""
    db.add(AuditLog(
        actor_user_id=actor_user_id, action=action, target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        outcome=outcome, detail=detail,
    ))
