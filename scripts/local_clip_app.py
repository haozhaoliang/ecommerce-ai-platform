"""以本地 SQLite 启动 03；启动前拦截会自动续跑的旧任务。"""
import asyncio
import importlib.util
import sys
import sysconfig


def ensure_sqlite_driver():
    """复用现有基础 Python 安装中的可选驱动，避免启动时安装依赖。"""
    if importlib.util.find_spec("aiosqlite") is not None:
        return
    base_packages = sysconfig.get_path("purelib", vars={"base": sys.base_prefix})
    sys.path.append(base_packages)
    try:
        import aiosqlite  # noqa: F401
    finally:
        sys.path.remove(base_packages)


async def prepare_database():
    """仅初始化指定的本地库，并确认应用启动不会自动处理旧任务。"""
    from sqlalchemy import func, select
    from app.db import Base, async_session, engine
    from app.models.database import Task

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with async_session() as session:
        active = await session.scalar(
            select(func.count()).select_from(Task).where(~Task.status.in_(("done", "failed")))
        )
    await engine.dispose()
    if active:
        raise RuntimeError(f"切片库有 {active} 个未结束任务，启动会自动续跑。请先选择新的切片库。")


if __name__ == "__main__":
    ensure_sqlite_driver()
    if "--check-driver" not in sys.argv:
        asyncio.run(prepare_database())
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=8003)
