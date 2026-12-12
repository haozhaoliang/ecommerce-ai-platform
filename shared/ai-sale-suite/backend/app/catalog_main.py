"""统一商品数据服务的轻量启动入口。

所属项目：共享业务数据底座。
当完整数据中台尚未安装 OCR、对象存储等重依赖时，本入口只启动 Product/SKU、
价格和库存 API，供客服最小业务闭环使用。它不会替代 `app.main` 的完整业务能力。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.models import catalog as _catalog_models  # noqa: F401  注册 SQLAlchemy 模型
from app.models.database import Base, get_engine
from app.routers.catalog import router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """开发环境启动时创建缺失表；生产环境应先执行版本化迁移。"""

    Base.metadata.create_all(bind=get_engine())
    yield


app = FastAPI(
    title="E-Commerce Catalog API",
    description="统一 Product、SKU、价格与库存服务",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:3001",
        "http://localhost:3001",
    ],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "Authorization", "Idempotency-Key"],
)
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    """供门户和部署探针检查进程是否可用。"""

    return {"status": "healthy", "service": "catalog"}

