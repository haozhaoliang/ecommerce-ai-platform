# -*- coding: utf-8 -*-
"""超级管理员RBAC管理接口；所有接口默认拒绝。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.models.database import get_db
from app.models.user import User
from app.models.rbac import AuditLog, Permission, Role, RolePermission, UserRole, UserSystemAccess
from app.deps import get_current_user
from app.services.rbac import has_permission, role_names

router = APIRouter(prefix="/api/rbac", tags=["RBAC"])


def require_rbac_admin(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    # 角色与系统授权属于最高敏感操作，只允许唯一 super_admin 执行。
    if "super_admin" not in role_names(db, current_user.id, getattr(current_user, "role", "")):
        raise HTTPException(403, detail={"code": 40300, "message": "仅超级管理员可以管理角色和系统授权"})
    return current_user


class RoleAssignment(BaseModel):
    roles: list[str] = Field(min_length=1)


class SystemAssignment(BaseModel):
    systems: list[str] = Field(min_length=1)


class RoleCreate(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    description: str = ""
    permissions: list[str] = []


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_rbac_admin)):
    return [{"id": u.id, "username": u.username, "active": u.is_active, "legacy_role": u.role,
             "roles": sorted(role_names(db, u.id, u.role)),
             "systems": [x.system_code for x in db.query(UserSystemAccess).filter_by(user_id=u.id).all()]}
            for u in db.query(User).order_by(User.id).all()]


@router.post("/users/{user_id}/roles")
def assign_roles(user_id: int, payload: RoleAssignment, db: Session = Depends(get_db), actor: User = Depends(require_rbac_admin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "用户不存在")
    roles = db.query(Role).filter(Role.name.in_(payload.roles)).all()
    if len(roles) != len(set(payload.roles)): raise HTTPException(422, "包含未知角色")
    db.query(UserRole).filter_by(user_id=user_id).delete()
    for role in roles: db.add(UserRole(user_id=user_id, role_id=role.id))
    user.role = "admin" if "super_admin" in payload.roles else "user"
    db.add(AuditLog(actor_user_id=actor.id, action="assign_roles", target_type="user", target_id=str(user_id), detail=",".join(payload.roles)))
    db.commit()
    return {"user_id": user_id, "roles": sorted(role_names(db, user.id, user.role))}


@router.post("/users/{user_id}/systems")
def assign_systems(user_id: int, payload: SystemAssignment, db: Session = Depends(get_db), actor: User = Depends(require_rbac_admin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "用户不存在")
    valid = {f"{i:02d}" for i in range(1, 9)}
    if not set(payload.systems) <= valid: raise HTTPException(422, "未知子系统")
    db.query(UserSystemAccess).filter_by(user_id=user_id).delete()
    for code in sorted(set(payload.systems)): db.add(UserSystemAccess(user_id=user_id, system_code=code, granted_by=actor.id))
    db.add(AuditLog(actor_user_id=actor.id, action="assign_systems", target_type="user", target_id=str(user_id), detail=",".join(payload.systems)))
    db.commit()
    return {"user_id": user_id, "systems": sorted(set(payload.systems))}


@router.post("/users/{user_id}/disable")
def disable_user(user_id: int, db: Session = Depends(get_db), actor: User = Depends(require_rbac_admin)):
    user = db.get(User, user_id)
    if not user: raise HTTPException(404, "用户不存在")
    if user.id == actor.id: raise HTTPException(400, "不能禁用当前管理员")
    user.is_active = False
    db.add(AuditLog(actor_user_id=actor.id, action="disable_user", target_type="user", target_id=str(user_id)))
    db.commit()
    return {"id": user_id, "is_active": False}


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), _: User = Depends(require_rbac_admin)):
    return [{"name": r.name, "description": r.description} for r in db.query(Role).order_by(Role.name).all()]


@router.get("/audit")
def audit_logs(db: Session = Depends(get_db), _: User = Depends(require_rbac_admin)):
    return [{"id": x.id, "actor_user_id": x.actor_user_id, "action": x.action, "target_type": x.target_type,
             "target_id": x.target_id, "outcome": x.outcome, "created_at": x.created_at.isoformat()} for x in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(200).all()]
