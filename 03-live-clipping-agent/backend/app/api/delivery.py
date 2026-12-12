"""Stage 5：03 直播切片 → 05 素材中心的交付代理接口。

业务职责：
- 浏览器端 FFmpeg.wasm 生成的真实 MP4 切片先上传到本服务，再由本服务以
  svc-liveclip03 服务身份转发到共享后端 /api/asset-governance/clips；
  服务凭据只存在于后端进程（.env / 环境变量），绝不暴露给浏览器。
- 提供商品/SKU 搜索代理（复用 Stage 2 只读目录接口），供前端选择关联 SKU。
- 切片元数据（标题/起止时间/源视频名）以本服务数据库中的任务与切片记录为权威，
  不信任浏览器随意填写，保证 05 侧可追溯到真实来源任务。

调用链：03前端 → 本路由 → 共享后端登录换短期Token → Bearer 转发 multipart。
状态变化：本服务只读任务/切片表，不写库；素材登记与幂等收据由共享后端单事务完成。
异常边界：凭据缺失503；任务/切片不存在404；task_id非法UUID或空文件422；
文件超限413；上游连接失败502；上游4xx/5xx原样透传状态码与detail（含幂等冲突409）。
"""

from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.models import Clip, Task

router = APIRouter(prefix="/api/delivery", tags=["delivery"])

# 与共享后端 /api/asset-governance/clips 的 100MB 上限保持一致，提前在代理侧拦截。
MAX_CLIP_BYTES = 100 * 1024 * 1024


def _require_credentials() -> None:
    """服务凭据缺失时响亮失败（503），不允许无身份交付或静默Mock。"""
    if not settings.asset_center_username or not settings.asset_center_password:
        raise HTTPException(
            status_code=503,
            detail="素材中心服务凭据未配置（ASSET_CENTER_USERNAME / ASSET_CENTER_PASSWORD）",
        )


async def _login(client: httpx.AsyncClient) -> str:
    """用服务身份登录共享后端换取短期访问Token；失败映射为502上游错误。"""
    base = settings.asset_center_base_url.rstrip("/")
    try:
        resp = await client.post(
            f"{base}/api/auth/login",
            json={"username": settings.asset_center_username,
                  "password": settings.asset_center_password},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"无法连接素材中心: {exc}") from exc
    if resp.status_code != 200:
        raise HTTPException(status_code=502,
                            detail=f"素材中心服务身份登录失败（HTTP {resp.status_code}）")
    return resp.json()["access_token"]


@router.get("/skus")
async def search_skus(query: str = "", limit: int = 20):
    """代理 Stage 2 商品搜索只读接口，返回共享平台真实商品/SKU 目录。

    响应保持 Stage 2 契约 {"items":[{product_id,sku,name,...}]} 原样透传，
    供 03 前端选择交付目标 SKU；本接口不写任何数据。
    """
    _require_credentials()
    # Stage 2 目录接口要求 query 非空；空搜索词直接返回空结果，语义与其空分词一致。
    if not query.strip():
        return {"query": query, "count": 0, "items": []}
    limit = max(1, min(limit, 50))
    base = settings.asset_center_base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
        token = await _login(client)
        try:
            resp = await client.get(
                f"{base}/api/catalog/products/search",
                params={"query": query, "limit": limit},
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"无法连接素材中心: {exc}") from exc
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=_upstream_detail(resp))
    return resp.json()


def _upstream_detail(resp: httpx.Response):
    """提取共享后端的错误detail；解析失败时退回原始文本，避免丢失诊断信息。"""
    try:
        body = resp.json()
        return body.get("detail", body) if isinstance(body, dict) else body
    except ValueError:
        return resp.text[:500]


@router.post("/clips")
async def deliver_clip(
    task_id: str = Form(...),
    clip_index: int = Form(..., ge=0),
    sku_code: str = Form(..., min_length=1, max_length=64),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """把真实 MP4 切片文件转发到 05 素材中心并登记 SKU 关联（幂等由共享后端保证）。

    元数据以本地任务/切片记录为权威：标题、起止时间、源视频名均取自数据库，
    浏览器只需提供 task_id + clip_index + sku_code + 文件本体。
    analysis_mode 如实标记当前是否处于离线 Mock（Stage 4 开关），
    共享后端据此在素材描述中显式标注，Mock 转录不会成为可信知识。
    """
    _require_credentials()
    try:
        task_uuid = UUID(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="task_id 不是合法的任务UUID") from exc

    task = await db.get(Task, task_uuid)
    if not task:
        raise HTTPException(status_code=404, detail="交付来源任务不存在")
    result = await db.execute(
        select(Clip).where(Clip.task_id == task_uuid, Clip.clip_index == clip_index)
    )
    clip = result.scalar_one_or_none()
    if not clip:
        raise HTTPException(status_code=404, detail=f"任务中不存在序号 {clip_index} 的切片")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="上传文件为空")
    if len(content) > MAX_CLIP_BYTES:
        raise HTTPException(status_code=413, detail="切片文件超过100MB上限")

    filename = file.filename or f"{clip_index:02d}_{clip.title}.mp4"
    form = {
        "task_id": str(task_uuid),
        "clip_index": str(clip_index),
        "sku_code": sku_code,
        "title": clip.title,
        "start_time": str(clip.start_time),
        "end_time": str(clip.end_time),
        "source_video": task.video_filename,
        "analysis_mode": "offline_mock" if settings.offline_mock else "real",
    }
    base = settings.asset_center_base_url.rstrip("/")
    async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
        token = await _login(client)
        try:
            resp = await client.post(
                f"{base}/api/asset-governance/clips",
                data=form,
                files={"file": (filename, content, "video/mp4")},
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"无法连接素材中心: {exc}") from exc
    if resp.status_code >= 400:
        # 透传上游状态码：409=同键不同文件冲突，404=SKU不存在，403=权限不足等。
        raise HTTPException(status_code=resp.status_code, detail=_upstream_detail(resp))
    return resp.json()
