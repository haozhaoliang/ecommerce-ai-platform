#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交互式初始化唯一超级管理员；密码只从终端读取，不写入参数或日志。"""
import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared/ai-sale-suite/backend"))
from app.models.database import get_engine, get_session_local, Base
from app.models.user import User
from app.models.rbac import Role, UserRole, UserSystemAccess
from app.services.auth import hash_password
from app.services.rbac import seed_rbac


def main():
    parser = argparse.ArgumentParser(description="初始化超级管理员")
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    password = getpass.getpass("超级管理员密码（不回显）: ")
    confirm = getpass.getpass("再次输入密码: ")
    if len(password) < 12 or password != confirm:
        raise SystemExit("密码必须至少12位且两次输入一致")
    db = get_session_local()()
    try:
        seed_rbac(db)
        user = db.query(User).filter_by(username=args.username).first()
        if user is None:
            # 仅在目标账号不存在时创建；已有账号会在下方安全升级。
            user = User(username=args.username, nickname=args.username,
                        hashed_password=hash_password(password), role="admin", is_active=True)
            db.add(user)
            db.flush()

        existing_super = db.query(UserRole).join(Role, Role.id == UserRole.role_id).filter(Role.name == "super_admin").first()
        if existing_super and existing_super.user_id != user.id:
            raise SystemExit("已有其他超级管理员，拒绝创建第二个超级管理员")
        legacy_admin = db.query(User).filter(User.role == "admin", User.id != user.id).first()
        if legacy_admin:
            raise SystemExit("已有其他旧版管理员账号，拒绝改变唯一管理员边界")

        # 目标账号保留原用户ID及业务数据，仅更新密码和唯一超级管理员身份。
        user.hashed_password = hash_password(password)
        user.role = "admin"
        user.is_active = True
        db.query(UserRole).filter_by(user_id=user.id).delete()
        super_role = db.query(Role).filter_by(name="super_admin").one()
        db.add(UserRole(user_id=user.id, role_id=super_role.id))
        # 显式写入八个系统授权，便于门户展示；后端仍以super_admin身份兜底授权。
        db.query(UserSystemAccess).filter_by(user_id=user.id).delete()
        for system_code in (f"{i:02d}" for i in range(1, 9)):
            db.add(UserSystemAccess(user_id=user.id, system_code=system_code, granted_by=user.id))
        db.commit()
        print(f"超级管理员已就绪: {args.username}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
