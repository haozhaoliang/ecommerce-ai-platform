"""02至05的可恢复交付节点；不重复生成内容，不自动批准生成素材。

Stage 1 身份贯通：交付前先以专用服务账号（ASSET_CENTER_USERNAME/PASSWORD，
如 svc-content02）登录共享后端换取短期访问Token，再携带Bearer调用资产中心。
服务账号仅持有 asset.deliver/asset.register 权限，与用户身份分离；
凭据缺失时响亮失败，不回退匿名调用，也不使用任何硬编码管理员Token。
"""
import os
import httpx
from urllib.parse import urljoin
from dotenv import load_dotenv
from langchain_core.runnables import RunnableConfig
from app.graph.state import AgentState

load_dotenv()


async def deliver_assets_node(state: AgentState, config: RunnableConfig) -> dict:
    if not state.get("product_id") and not state.get("sku_id"):
        return {"delivery_status": "not_requested"}
    if not state.get("product_id") or not state.get("sku_id"):
        raise ValueError("交付必须同时指定Product ID和SKU ID")
    if state.get("review_status") != "approved":
        raise ValueError("运营文案尚未批准，不允许交付")
    base_url = os.environ.get("ASSET_CENTER_BASE_URL", "http://127.0.0.1:8004")
    payload = {"task_id": config["configurable"]["thread_id"],
               "product_id": state["product_id"], "sku_id": state["sku_id"],
               "version": state.get("delivery_version", 1),
               "title": state.get("selected_topic") or state["topic_direction"],
               "content": state["article_content"],
               "image_urls": [urljoin(os.environ.get("CONTENT_PUBLIC_BASE_URL", "http://127.0.0.1:8002"), url)
                              for url in state.get("image_urls", [])]}
    # 服务身份凭据来自环境变量（.env），缺失即失败，避免静默匿名交付。
    svc_username = os.environ.get("ASSET_CENTER_USERNAME")
    svc_password = os.environ.get("ASSET_CENTER_PASSWORD")
    if not svc_username or not svc_password:
        raise ValueError("缺少ASSET_CENTER_USERNAME/ASSET_CENTER_PASSWORD服务身份凭据，无法交付")
    base = base_url.rstrip('/')
    # 单次请求；网络失败保留失败节点供恢复，服务端唯一键保证重复交付无副作用。
    async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
        login = await client.post(f"{base}/api/auth/login",
                                  json={"username": svc_username, "password": svc_password})
        login.raise_for_status()
        token = login.json()["access_token"]
        response = await client.post(f"{base}/api/asset-governance/generated", json=payload,
                                     headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
    return {"delivery_id": response.json()["id"], "delivery_status": "pending_review"}
