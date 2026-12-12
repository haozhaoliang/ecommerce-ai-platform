# -*- coding: utf-8 -*-
"""
数据库连接配置
"""
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from typing import Optional

# 延迟初始化
_engine = None
_SessionLocal = None
Base = declarative_base()


def get_engine():
    """获取数据库引擎 (延迟初始化)"""
    global _engine
    if _engine is None:
        from app.config import get_settings
        settings = get_settings()

        # Stage 8B fail-closed：未显式配置 DATABASE_URL 时直接报错，
        # 不允许平台运行模式静默回落 SQLite 空库。
        if not settings.database_url:
            raise RuntimeError(
                "DATABASE_URL 未配置：禁止静默回落 SQLite。"
                "请通过 .runtime/runtime.env 提供 PostgreSQL 配置，"
                "或为测试/离线模式显式设置 DATABASE_URL（如 sqlite:///./offline.db）。"
            )

        # 根据数据库类型配置不同参数（sqlite 仅来自显式配置，属测试/离线模式）
        if settings.database_url.startswith("sqlite"):
            _engine = create_engine(
                settings.database_url,
                connect_args={"check_same_thread": False}
            )
        else:
            _engine = create_engine(
                settings.database_url,
                pool_pre_ping=True,
                pool_size=10,
                max_overflow=20
            )
    return _engine


def get_session_local():
    """获取会话工厂"""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


# 兼容性别名
@property
def engine():
    return get_engine()


@property  
def SessionLocal():
    return get_session_local()


def get_db():
    """获取数据库会话"""
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
