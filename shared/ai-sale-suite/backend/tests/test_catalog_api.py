"""统一商品接口离线契约测试，不连接真实 PostgreSQL 或模型服务。

Stage 11 修复：Stage 1 起 catalog 路由默认拒绝未认证请求；本测试在进程内
SQLite 中复用真实 seed_rbac/has_permission 逻辑，供给 operator 角色测试用户
并仅覆盖 get_current_user（模拟已登录），权限判定本身不放宽、不 Mock。
"""

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.deps import get_current_user
from app.models.database import Base, get_db
from app.models.rbac import UserRole  # noqa: F401  确保 RBAC 表纳入 create_all
from app.models.user import User
from app.routers.catalog import router
from app.services.rbac import seed_rbac

TEST_USERNAME = "catalog-contract-tester"


def build_client(authenticated: bool = True) -> TestClient:
    """使用进程内 SQLite 验证 API 行为，生产仍使用 PostgreSQL。"""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed_rbac(session)
        user = User(username=TEST_USERNAME, hashed_password="not-used", role="user")
        session.add(user)
        session.commit()
        # operator 角色自带 catalog.read/catalog.write，走真实权限矩阵。
        from app.models.rbac import Role
        role = session.query(Role).filter_by(name="operator").one()
        session.add(UserRole(user_id=user.id, role_id=role.id))
        session.commit()

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    if authenticated:
        def override_user(db: Session = Depends(get_db)):
            # 仅替代“已登录”这一事实；require_permission 仍查真实 RBAC 表。
            return db.query(User).filter_by(username=TEST_USERNAME).one()
        app.dependency_overrides[get_current_user] = override_user
    return TestClient(app)


def test_unauthenticated_catalog_rejected() -> None:
    """未登录访问必须 401，锁定 Stage 1 鉴权行为不被放宽。"""
    client = build_client(authenticated=False)
    # 选用真实存在的 GET 路由（/products 仅 POST，405 属正常语义，不为测试改写）。
    assert client.get("/api/catalog/products/search", params={"query": "合成"}).status_code == 401


def test_catalog_price_and_inventory_flow() -> None:
    client = build_client()
    product = client.post(
        "/api/catalog/products",
        json={"product_code": "P-001", "name": "合成测试商品"},
    )
    assert product.status_code == 200
    sku = client.post(
        "/api/catalog/skus",
        json={
            "product_id": product.json()["id"],
            "sku_code": "SKU-001",
            "name": "蓝色款",
            "attributes": {"color": "blue"},
        },
    )
    assert sku.status_code == 200
    assert client.put("/api/catalog/skus/SKU-001/price", json={"amount": "99.00"}).status_code == 200
    assert client.put(
        "/api/catalog/skus/SKU-001/inventory",
        json={"on_hand": 10, "reserved": 3},
    ).status_code == 200

    price = client.get("/api/catalog/skus/SKU-001/effective-price")
    stock = client.get("/api/catalog/skus/SKU-001/availability")
    assert price.json()["amount"] == "99.00"
    assert stock.json()["available"] == 7
