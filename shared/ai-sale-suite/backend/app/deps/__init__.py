# -*- coding: utf-8 -*-
"""
认证依赖注入
用于 FastAPI 路由中获取当前登录用户
"""
from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session as DBSession

from app.models.database import get_db
from app.models.user import User
from app.services.auth import decode_token
from app.services.rbac import has_permission, has_system_access

# Bearer Token 提取器
security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: DBSession = Depends(get_db)
) -> User:
    """
    获取当前登录用户（必须登录）
    用法: current_user: User = Depends(get_current_user)
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40100, "message": "未提供认证凭证"}
        )
    
    token = credentials.credentials
    payload = decode_token(token)
    
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40102, "message": "Token 无效或已过期"}
        )
    
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40102, "message": "Token 类型错误"}
        )
    
    username: str = payload.get("sub")
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40102, "message": "Token 无效"}
        )
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40102, "message": "用户不存在"}
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": 40102, "message": "账户已被禁用"}
        )
    
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: DBSession = Depends(get_db)
) -> Optional[User]:
    """
    获取当前用户（可选，未登录返回 None）
    用于既支持登录又支持匿名的接口
    """
    if credentials is None:
        return None
    
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """
    要求管理员权限
    用法: admin: User = Depends(require_admin)
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": 40300, "message": "权限不足，需要管理员角色"}
        )
    return current_user


def require_permission(permission: str):
    """创建默认拒绝的功能权限依赖。"""
    def dependency(current_user: User = Depends(get_current_user), db: DBSession = Depends(get_db)):
        if not has_permission(db, current_user, permission):
            raise HTTPException(status_code=403, detail={"code": 40300, "message": "权限不足"})
        return current_user
    return dependency


def require_any_permission(*permissions: str):
    """创建持有任一所列权限即放行的默认拒绝依赖。

    用于多角色共用的只读端点（如考核复核者需要读取试卷与作答列表）；
    资源归属仍由端点内部校验，本依赖只解决功能级准入。
    """
    def dependency(current_user: User = Depends(get_current_user), db: DBSession = Depends(get_db)):
        if not any(has_permission(db, current_user, permission) for permission in permissions):
            raise HTTPException(status_code=403, detail={"code": 40300, "message": "权限不足"})
        return current_user
    return dependency


def require_system(system_code: str):
    """创建子系统访问权限依赖。"""
    def dependency(current_user: User = Depends(get_current_user), db: DBSession = Depends(get_db)):
        if not has_system_access(db, current_user, system_code):
            raise HTTPException(status_code=403, detail={"code": 40300, "message": "未获授权访问该子系统"})
        return current_user
    return dependency
