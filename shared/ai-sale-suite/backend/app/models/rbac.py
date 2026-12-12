# -*- coding: utf-8 -*-
"""RBAC 数据模型：用户可拥有多个角色，角色绑定权限和子系统访问范围。"""
from datetime import datetime
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from app.models.database import Base


class Role(Base):
    __tablename__ = "rbac_roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=False, default="")


class Permission(Base):
    __tablename__ = "rbac_permissions"
    id = Column(Integer, primary_key=True)
    code = Column(String(120), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=False, default="")


class UserRole(Base):
    __tablename__ = "rbac_user_roles"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id = Column(Integer, ForeignKey("rbac_roles.id", ondelete="CASCADE"), primary_key=True)


class RolePermission(Base):
    __tablename__ = "rbac_role_permissions"
    role_id = Column(Integer, ForeignKey("rbac_roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id = Column(Integer, ForeignKey("rbac_permissions.id", ondelete="CASCADE"), primary_key=True)


class UserSystemAccess(Base):
    __tablename__ = "rbac_user_system_access"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    system_code = Column(String(16), nullable=False)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "system_code", name="uq_rbac_user_system"),)


class AuditLog(Base):
    __tablename__ = "rbac_audit_logs"
    id = Column(Integer, primary_key=True)
    actor_user_id = Column(Integer, nullable=True)
    action = Column(String(120), nullable=False)
    target_type = Column(String(80), nullable=False, default="")
    target_id = Column(String(120), nullable=True)
    outcome = Column(String(32), nullable=False, default="success")
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
