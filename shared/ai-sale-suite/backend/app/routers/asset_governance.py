"""原素材管理的 SKU 与审核适配：接收已上传素材，不自动信任生成内容。"""

import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.models.database import get_db
from app.models.catalog import Product, SKU
from app.models.chat import Material
from app.models.commerce_flow import MediaAsset
from app.models.commerce_flow import GeneratedDelivery, KnowledgeDocument
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError
from app.deps import require_permission
from app.models.user import User
from app.services.rbac import record_audit
import hashlib
import json
from app.services.tos_service import upload_object, delete_object, check_tos_configured

router = APIRouter(prefix="/api/asset-governance", tags=["asset-governance"])


class GeneratedSubmission(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    product_id: str = Field(min_length=36, max_length=36)
    sku_id: str = Field(min_length=36, max_length=36)
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=10, max_length=20000)
    image_urls: list[str] = Field(default_factory=list, max_length=10)


@router.post("/generated")
def receive_generated(payload: GeneratedSubmission, db: Session = Depends(get_db),
                      actor: User = Depends(require_permission("asset.deliver"))):
    """同一任务/SKU/版本只交付一次；文本与图片引用和收据在一个事务提交。

    不抓取远程URL，避免SSRF；图片为原生成服务对象引用，不宣称已归档副本。
    """
    sku = db.get(SKU, payload.sku_id)
    if not sku or sku.product_id != payload.product_id:
        raise HTTPException(422, "SKU与Product关联不匹配")
    if any(not url.startswith(("https://", "http://", "/")) or len(url) > 500 for url in payload.image_urls):
        raise HTTPException(422, "素材引用必须是HTTP或相对路径，且不超过500字符")
    key = hashlib.sha256(json.dumps([payload.task_id, payload.sku_id, payload.version]).encode()).hexdigest()
    digest = hashlib.sha256(json.dumps(payload.model_dump(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    existing = db.get(GeneratedDelivery, key)
    if existing:
        if existing.payload_digest != digest:
            raise HTTPException(409, "同一交付版本内容冲突，请使用新版本")
        return existing  # 幂等命中：同一任务/SKU/版本重复交付无副作用
    delivery = GeneratedDelivery(id=key, payload_digest=digest, task_id=payload.task_id,
                                 product_id=payload.product_id, sku_id=payload.sku_id,
                                 version=payload.version, content=payload.content, asset_ids=[])
    db.add(delivery)
    try:
        # 先占用唯一交付键；并发失败必须回滚整个事务，不能留下孤儿素材。
        db.flush()
        refs = [("text", f"/api/asset-governance/generated/{key}/content")]
        refs += [("image", url) for url in payload.image_urls]
        assets = [MediaAsset(sku_id=payload.sku_id, asset_type=kind, uri=uri,
                             title=payload.title, description=payload.content, source=f"delivery:{key}",
                             review_status="pending", publish_status="draft") for kind, uri in refs]
        db.add_all(assets)
        db.flush()
        delivery.asset_ids = [asset.id for asset in assets]
        record_audit(db, actor.id, "asset.receive_generated", "generated_delivery", key,
                     detail=f"task:{payload.task_id}:v{payload.version}")
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(GeneratedDelivery, key)
        if not existing or existing.payload_digest != digest:
            raise HTTPException(409, "交付冲突")
        return existing
    db.refresh(delivery)
    return delivery


@router.get("/generated")
def list_generated(db: Session = Depends(get_db),
                   _: User = Depends(require_permission("asset.read"))):
    deliveries = db.query(GeneratedDelivery).order_by(GeneratedDelivery.created_at.desc()).limit(100).all()
    # Stage 3：补充人类可读的商品/SKU编码，05治理面板不再只显示UUID；只读join，无写入。
    sku_ids = {item.sku_id for item in deliveries}
    product_ids = {item.product_id for item in deliveries}
    skus = {row.id: row for row in db.query(SKU).filter(SKU.id.in_(sku_ids)).all()} if sku_ids else {}
    products = {row.id: row for row in db.query(Product).filter(Product.id.in_(product_ids)).all()} if product_ids else {}
    entries = []
    for item in deliveries:
        sku = skus.get(item.sku_id)
        product = products.get(item.product_id)
        entries.append({
            "delivery": item,
            "assets": db.query(MediaAsset).filter(MediaAsset.id.in_(item.asset_ids)).all(),
            "sku_code": sku.sku_code if sku else None,
            "product_code": product.product_code if product else None,
            "product_name": product.name if product else None,
        })
    return entries


@router.get("/generated/{delivery_id}/content", response_class=PlainTextResponse)
def generated_content(delivery_id: str, db: Session = Depends(get_db),
                      _: User = Depends(require_permission("asset.read"))):
    delivery = db.get(GeneratedDelivery, delivery_id)
    if not delivery:
        raise HTTPException(404, "交付不存在")
    return delivery.content


@router.post("/generated/{delivery_id}/submit-knowledge")
def submit_generated_knowledge(delivery_id: str, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    """素材审批不等于知识审批：只创建04待审资料，不调用Embedding或发布接口。"""
    delivery = db.query(GeneratedDelivery).filter_by(id=delivery_id).with_for_update().first()
    if not delivery:
        raise HTTPException(404, "交付不存在")
    if delivery.document_id:
        return {"document_id": delivery.document_id, "created": False}
    assets = db.query(MediaAsset).filter(MediaAsset.id.in_(delivery.asset_ids)).all()
    if len(assets) != len(delivery.asset_ids) or any(asset.review_status != "approved" for asset in assets):
        raise HTTPException(409, "全部素材审核通过后才可提交知识待审")
    document = KnowledgeDocument(product_id=delivery.product_id, sku_id=delivery.sku_id,
        title=assets[0].title, raw_content=delivery.content, cleaned_content=delivery.content,
        source_type="content-agent", source_ref=f"delivery:{delivery.id}:task:{delivery.task_id}:v{delivery.version}",
        version=delivery.version, status="pending")
    db.add(document)
    db.flush()
    delivery.document_id = document.id
    record_audit(db, actor.id, "asset.submit_knowledge", "generated_delivery", delivery_id, detail=document.id)
    db.commit()
    return {"document_id": document.id, "status": "pending", "created": True}


class AssetRegistration(BaseModel):
    material_id: int = Field(gt=0)
    sku_code: str = Field(min_length=1, max_length=64)
    source: str = Field(default="manual", min_length=1, max_length=100)


class AssetReview(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


@router.post("/assets")
def register_asset(payload: AssetRegistration, db: Session = Depends(get_db),
                   actor: User = Depends(require_permission("asset.register"))):
    """02 可上传生成结果后传 material_id 和 source=content-agent:thread_id。

    接收边界只登记来源，不代表已完成02自动推送，也不会直接发布知识。
    """
    material = db.get(Material, payload.material_id)
    sku = db.query(SKU).filter(SKU.sku_code == payload.sku_code).first()
    if not material or material.file_type == "folder" or not material.oss_key:
        raise HTTPException(404, "已上传素材不存在")
    if not sku:
        raise HTTPException(404, "SKU 不存在")
    uri = f"/api/materials/{material.id}/preview"
    existing = db.query(MediaAsset).filter(MediaAsset.uri == uri, MediaAsset.sku_id == sku.id).first()
    if existing:
        return existing
    asset = MediaAsset(sku_id=sku.id, asset_type=material.file_type.split('/')[0],
                       uri=uri, title=material.title or material.filename,
                       description=material.description or "", tags=material.tags or [],
                       source=payload.source, review_status="pending", publish_status="draft")
    db.add(asset)
    db.flush()
    record_audit(db, actor.id, "asset.register", "media_asset", asset.id, detail=payload.source)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/assets")
def list_assets(sku_code: str, db: Session = Depends(get_db),
                _: User = Depends(require_permission("asset.read"))):
    sku = db.query(SKU).filter(SKU.sku_code == sku_code).first()
    if not sku:
        raise HTTPException(404, "SKU 不存在")
    return db.query(MediaAsset).filter(MediaAsset.sku_id == sku.id).all()


@router.post("/assets/{asset_id}/review")
def review_asset(asset_id: str, payload: AssetReview, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    asset = db.get(MediaAsset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    if asset.publish_status == "published":
        raise HTTPException(409, "请先撤回已发布素材")
    asset.review_status = payload.decision
    record_audit(db, actor.id, "asset.review", "media_asset", asset_id, detail=payload.decision)
    db.commit()
    return {"id": asset.id, "review_status": asset.review_status}


@router.post("/assets/{asset_id}/publish")
def publish_asset(asset_id: str, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    asset = db.get(MediaAsset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    if asset.review_status != "approved":
        raise HTTPException(409, "未经审核的素材禁止发布")
    asset.publish_status = "published"
    record_audit(db, actor.id, "asset.publish", "media_asset", asset_id)
    db.commit()
    return {"id": asset.id, "publish_status": asset.publish_status}


@router.post("/assets/{asset_id}/withdraw")
def withdraw_asset(asset_id: str, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    asset = db.get(MediaAsset, asset_id)
    if not asset:
        raise HTTPException(404, "素材不存在")
    asset.publish_status = "withdrawn"
    record_audit(db, actor.id, "asset.withdraw", "media_asset", asset_id)
    db.commit()
    return {"id": asset.id, "publish_status": asset.publish_status}

# ── Stage 5：03 直播切片视频交付 ──────────────────────────────────────────────
# 单个切片文件上限 100MB；切片为短视频，超限属于异常请求而非正常业务。
MAX_CLIP_BYTES = 100 * 1024 * 1024


def _clip_response(db: Session, delivery: GeneratedDelivery, created: bool) -> dict:
    """把交付收据展开为 03/05 可读的结果：素材文件、SKU/商品编码与治理状态。"""
    assets = db.query(MediaAsset).filter(MediaAsset.id.in_(delivery.asset_ids)).all()
    asset = assets[0] if assets else None
    material_id = None
    if asset and asset.uri.startswith("/api/materials/"):
        parts = asset.uri.split("/")
        if len(parts) > 3 and parts[3].isdigit():
            material_id = int(parts[3])
    sku = db.get(SKU, delivery.sku_id)
    product = db.get(Product, delivery.product_id)
    return {
        "delivery_id": delivery.id,
        "task_id": delivery.task_id,
        "clip_index": delivery.version - 1,
        "version": delivery.version,
        "product_id": delivery.product_id,
        "product_code": product.product_code if product else None,
        "product_name": product.name if product else None,
        "sku_id": delivery.sku_id,
        "sku_code": sku.sku_code if sku else None,
        "material_id": material_id,
        "asset_id": asset.id if asset else None,
        "file_sha256": delivery.payload_digest,
        "review_status": asset.review_status if asset else None,
        "publish_status": asset.publish_status if asset else None,
        "created": created,
    }


@router.post("/clips")
async def receive_clip(
    file: UploadFile = File(...),
    task_id: str = Form(..., min_length=1, max_length=100),
    clip_index: int = Form(..., ge=0),
    sku_code: str = Form(..., min_length=1, max_length=64),
    title: str = Form("", max_length=240),
    start_time: float = Form(0.0, ge=0),
    end_time: float = Form(0.0, ge=0),
    source_video: str = Form("", max_length=200),
    analysis_mode: str = Form("real", max_length=32),
    db: Session = Depends(get_db),
    actor: User = Depends(require_permission("materials.write")),
    _register_actor: User = Depends(require_permission("asset.register")),
):
    """接收 03 直播切片的真实 MP4 文件并登记 SKU 关联（Stage 5）。

    调用链：03前端 FFmpeg.wasm 切片 → 03后端交付代理（svc-liveclip03 服务身份）
    → 本接口 → 对象存储写文件 + materials/media_assets/generated_deliveries 单事务。
    幂等：同任务/同切片序号/同SKU 重复交付返回原收据；同键不同文件内容返回409。
    治理：视频资产初始 pending/draft，必须人工批准后才能发布；本接口不创建知识文档，
    Mock 转录文本不进入交付内容，切片元数据如需成为知识仍走既有 05→04 人工审核链路。
    异常边界：SKU 不存在404；非MP4/空文件/超限422/413；存储未配置503；
    文件写入失败不留素材记录，数据库写入失败回滚并删除已写文件，避免孤儿对象。
    """
    sku = db.query(SKU).filter(SKU.sku_code == sku_code).first()
    if not sku:
        raise HTTPException(404, "SKU 不存在")
    product = db.get(Product, sku.product_id)
    if not product:
        raise HTTPException(422, "SKU 未关联有效商品")
    if end_time and end_time < start_time:
        raise HTTPException(422, "切片结束时间早于开始时间")
    if not check_tos_configured():
        raise HTTPException(503, "素材存储未配置，无法接收切片文件")

    content = await file.read()
    if not content:
        raise HTTPException(422, "上传文件为空")
    if len(content) > MAX_CLIP_BYTES:
        raise HTTPException(413, "切片文件超过100MB上限")
    # MP4 容器魔数校验：不信任客户端 MIME 声明，确认传输的是真实视频容器字节。
    if content[4:8] != b"ftyp":
        raise HTTPException(422, "文件内容不是有效MP4容器")
    declared = (file.content_type or "").split(";")[0].strip().lower()
    if declared not in ("video/mp4", "application/octet-stream", ""):
        raise HTTPException(422, "仅支持 video/mp4 切片上传")

    # 原始文件名仅作展示元数据；存储键由服务端生成，杜绝路径穿越与不安全文件名。
    original = os.path.basename((file.filename or "clip.mp4").replace("\\", "/"))
    original = "".join(ch for ch in original if ch.isprintable() and ch not in '/\\:*?"<>|').strip()[:200] or "clip.mp4"
    file_sha256 = hashlib.sha256(content).hexdigest()
    key = hashlib.sha256(json.dumps(["live-clip", task_id, clip_index, sku_code]).encode()).hexdigest()
    existing = db.get(GeneratedDelivery, key)
    if existing:
        if existing.payload_digest != file_sha256:
            raise HTTPException(409, "同一切片文件内容冲突，请检查任务或切片序号")
        return _clip_response(db, existing, created=False)

    clip_title = (title or original.rsplit(".", 1)[0])[:240]
    mode_label = "离线Mock分析（非真实ASR/LLM）" if analysis_mode == "offline_mock" else "真实模型分析"
    description = (
        f"03直播切片交付 · 来源任务 {task_id} · 切片序号 {clip_index} · "
        f"时间范围 {start_time:.2f}s–{end_time:.2f}s · 源视频 {source_video or original} · "
        f"文件SHA-256 {file_sha256} · 大小 {len(content)} 字节 · {mode_label}"
    )
    stored_name = f"{uuid.uuid4().hex}.mp4"
    object_key = f"materials/course/{stored_name}"
    # 先写文件再单事务登记；任何失败都清理，保证不出现半成品素材或孤儿文件。
    try:
        upload_object(object_key=object_key, data=content, content_type="video/mp4")
    except Exception as exc:
        raise HTTPException(500, f"切片文件写入失败: {exc}")
    try:
        material = Material(
            filename=original, stored_name=stored_name, file_size=len(content),
            file_type="video/mp4", category="course", title=clip_title,
            description=description, tags=["live-clip", f"task:{task_id}"],
            uploaded_by=actor.username, download_count=0, oss_key=object_key,
        )
        db.add(material)
        db.flush()
        asset = MediaAsset(
            sku_id=sku.id, asset_type="video", uri=f"/api/materials/{material.id}/preview",
            title=clip_title, description=description,
            tags=["live-clip", f"task:{task_id}", f"clip:{clip_index}"]
                 + (["offline-mock"] if analysis_mode == "offline_mock" else []),
            source=f"live-clip:{key[:50]}", review_status="pending", publish_status="draft",
        )
        db.add(asset)
        db.flush()
        delivery = GeneratedDelivery(
            id=key, payload_digest=file_sha256, task_id=task_id,
            product_id=sku.product_id, sku_id=sku.id, version=clip_index + 1,
            content=description, asset_ids=[asset.id],
        )
        db.add(delivery)
        db.flush()
        record_audit(db, actor.id, "asset.receive_clip", "generated_delivery", key,
                     detail=f"task:{task_id}:clip{clip_index}")
        db.commit()
    except IntegrityError:
        db.rollback()
        delete_object(object_key)
        existing = db.get(GeneratedDelivery, key)
        if existing and existing.payload_digest == file_sha256:
            return _clip_response(db, existing, created=False)
        raise HTTPException(409, "交付冲突")
    except Exception:
        db.rollback()
        delete_object(object_key)
        raise
    db.refresh(delivery)
    return _clip_response(db, delivery, created=True)
