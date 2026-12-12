#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 1：幂等供给平台服务身份与验收管理员（仅本地使用，不入库任何密码）。

业务职责：
- 创建 02→05 交付专用服务账号 svc-content02，仅绑定 service_content02 角色
  （asset.deliver / asset.register），与用户身份分离，无管理权限。
- Stage 5：可选创建 03→05 切片交付服务账号 svc-liveclip03，仅绑定
  service_liveclip03 角色（materials.write/read、asset.register/read、catalog.read），
  仅在显式提供 SERVICE_LIVECLIP03_PASSWORD 时执行，缺失时跳过不影响既有供给。
- Stage 07：可选创建 07 MCP 目录查询服务账号 svc-mcp07，仅绑定 service_mcp07 角色
  （catalog.read 只读），仅在显式提供 SERVICE_MCP07_PASSWORD 时执行，缺失时跳过。
- 可选创建隔离验收管理员 stage1-admin（legacy role=admin → super_admin 兜底），
  仅在显式提供 STAGE1_ADMIN_PASSWORD 时执行，用于权限矩阵与验收脚本。
- 密码来源：环境变量或 .runtime/runtime.env（本机文件，已 gitignore）。
- 数据库：默认读取 runtime.env 的 ECOMMERCE_DB_*；STAGE1_DB_NAME 可覆盖库名，
  便于在隔离合成库验证而不触碰真实业务数据。
调用链：本脚本 → app.services.rbac.seed_rbac（幂等种子）→ users/user_roles 表。
异常边界：凭据缺失响亮失败；重复执行不重复建号、不改已有密码。
"""
import os
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
runtime_env = ROOT / '.runtime/runtime.env'
credentials = {}
if runtime_env.exists():
    credentials = dict(line.split('=', 1) for line in runtime_env.read_text().splitlines()
                       if '=' in line and not line.strip().startswith('#'))
# 进程环境变量优先于 runtime.env
for key in ('ECOMMERCE_DB_USER', 'ECOMMERCE_DB_PASSWORD', 'ECOMMERCE_DB_HOST',
            'ECOMMERCE_DB_PORT', 'ECOMMERCE_DB_NAME', 'SERVICE_CONTENT02_PASSWORD',
            'SERVICE_LIVECLIP03_PASSWORD', 'SERVICE_MCP07_PASSWORD',
            'STAGE1_ADMIN_PASSWORD', 'STAGE1_DB_NAME', 'AI_SALE_JWT_SECRET_KEY'):
    if os.environ.get(key):
        credentials[key] = os.environ[key]

db_name = credentials.get('STAGE1_DB_NAME') or credentials['ECOMMERCE_DB_NAME']
os.environ['DATABASE_URL'] = 'postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}'.format(
    user=quote(credentials['ECOMMERCE_DB_USER']), password=quote(credentials['ECOMMERCE_DB_PASSWORD']),
    host=credentials['ECOMMERCE_DB_HOST'], port=credentials['ECOMMERCE_DB_PORT'], name=db_name)
if credentials.get('AI_SALE_JWT_SECRET_KEY'):
    os.environ['AI_SALE_JWT_SECRET_KEY'] = credentials['AI_SALE_JWT_SECRET_KEY']

sys.path.insert(0, str(ROOT / 'shared/ai-sale-suite/backend'))
from app.models.database import get_session_local  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.rbac import Role, UserRole  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.rbac import seed_rbac  # noqa: E402


def ensure_user(db, username: str, password: str, role_names: list[str], legacy_role: str = 'user') -> str:
    """幂等建号：已存在则只补齐角色绑定，不覆盖密码；返回 created/exists。"""
    user = db.query(User).filter_by(username=username).first()
    created = user is None
    if created:
        if len(password) < 12:
            raise SystemExit(f'{username} 密码必须至少12位')
        user = User(username=username, nickname=username, hashed_password=hash_password(password),
                    role=legacy_role, is_active=True)
        db.add(user)
        db.flush()
    for name in role_names:
        role = db.query(Role).filter_by(name=name).one()
        if not db.query(UserRole).filter_by(user_id=user.id, role_id=role.id).first():
            db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    return 'created' if created else 'exists'


def main():
    svc_password = credentials.get('SERVICE_CONTENT02_PASSWORD')
    if not svc_password:
        raise SystemExit('缺少 SERVICE_CONTENT02_PASSWORD（写入 .runtime/runtime.env 或环境变量）')
    db = get_session_local()()
    try:
        seed_rbac(db)
        result = {'database': db_name}
        result['svc-content02'] = ensure_user(db, 'svc-content02', svc_password, ['service_content02'])
        # Stage 5：03 切片交付服务身份为可选供给；未提供凭据时保持既有行为不变。
        liveclip_password = credentials.get('SERVICE_LIVECLIP03_PASSWORD')
        if liveclip_password:
            result['svc-liveclip03'] = ensure_user(db, 'svc-liveclip03', liveclip_password, ['service_liveclip03'])
        # Stage 07：07 MCP catalog_lookup 只读服务身份；未提供凭据时保持既有行为不变。
        mcp07_password = credentials.get('SERVICE_MCP07_PASSWORD')
        if mcp07_password:
            result['svc-mcp07'] = ensure_user(db, 'svc-mcp07', mcp07_password, ['service_mcp07'])
        admin_password = credentials.get('STAGE1_ADMIN_PASSWORD')
        # STAGE1_SERVICE_ONLY=1：真实库只供给服务身份，不创建隔离验收管理员。
        if admin_password and not os.environ.get('STAGE1_SERVICE_ONLY'):
            result['stage1-admin'] = ensure_user(db, 'stage1-admin', admin_password, ['super_admin'], legacy_role='admin')
        print(result)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == '__main__':
    main()
