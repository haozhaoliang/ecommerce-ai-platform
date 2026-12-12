"""轻量 Catalog 应用入口测试。"""

from fastapi.testclient import TestClient

from app.catalog_main import app


def test_catalog_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["service"] == "catalog"

