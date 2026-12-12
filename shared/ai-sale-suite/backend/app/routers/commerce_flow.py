"""商品资料审核、知识发布、向量检索与客服回流 API。"""

import re
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.catalog import Product, SKU
from app.models.chat import KnowledgeArticle
from app.models.commerce_flow import ConversationEvent, KnowledgeDocument
from app.models.database import get_db
from app.deps import require_any_permission, require_permission
from app.models.user import User
from app.services.rbac import record_audit
from app.services.commerce_embedding import embed_text
from app.services.commerce_reranker import rerank

router = APIRouter(prefix="/api/commerce-flow", tags=["commerce-flow"])


class DocumentImport(BaseModel):
    product_code: str = Field(min_length=1, max_length=64)
    sku_code: str | None = Field(default=None, max_length=64)
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=10, max_length=20000)
    source_type: str = Field(default="synthetic", max_length=64)
    source_ref: str = Field(default="", max_length=500)


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    reviewer: str = Field(min_length=1, max_length=100)
    cleaned_content: str | None = Field(default=None, min_length=10, max_length=20000)


class ConversationEventCreate(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    user_message: str
    assistant_reply: str
    tool_calls: list[dict] = Field(default_factory=list)
    knowledge_citations: list[dict] = Field(default_factory=list)
    handoff: bool = False
    unresolved: bool = False


def _clean_text(content: str) -> str:
    """做可审计的最小清洗：规范空白，不调用 LLM 改写原始事实。"""

    return re.sub(r"\s+", " ", content).strip()


def _requires_knowledge_body(document: KnowledgeDocument, content: str) -> bool:
    """从视频交付导入的元数据保留作来源，发布前需有人审定独立的知识正文。"""
    clip_prefix = "03直播切片交付 · 来源任务 "
    if not (document.source_ref.startswith("delivery:") and document.raw_content.startswith(clip_prefix)):
        return False
    cleaned = _clean_text(content)
    return len(cleaned) < 10 or cleaned.startswith(clip_prefix)


@router.post("/documents")
def import_document(payload: DocumentImport, db: Session = Depends(get_db),
                    actor: User = Depends(require_permission("commerce.import")),
                    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=100)):
    """导入商品资料到暂存区，默认 pending，不会被客服检索。

    Stage 9 幂等保护：可选 Idempotency-Key 命中既有记录时直接返回（created=False），
    复用 conversations/deliveries 的既有去重思路，不建设通用幂等框架；未提供键时保持原行为。
    01候选回流桥接以 cs01-candidate:{候选id} 为键，候选内容在01侧创建后不可变，
    因此同键必然同内容；并发同键由唯一约束兜底。
    """

    if idempotency_key:
        existing = db.query(KnowledgeDocument).filter(KnowledgeDocument.dedup_key == idempotency_key).first()
        if existing:
            return {"id": existing.id, "status": existing.status, "created": False}
    product = db.query(Product).filter(Product.product_code == payload.product_code).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product 不存在")
    sku = None
    if payload.sku_code:
        sku = db.query(SKU).filter(SKU.sku_code == payload.sku_code, SKU.product_id == product.id).first()
        if not sku:
            raise HTTPException(status_code=404, detail="SKU 不存在或不属于该 Product")
    document = KnowledgeDocument(
        product_id=product.id,
        sku_id=sku.id if sku else None,
        title=payload.title,
        raw_content=payload.content,
        cleaned_content=_clean_text(payload.content),
        source_type=payload.source_type,
        source_ref=payload.source_ref,
        dedup_key=idempotency_key,
    )
    db.add(document)
    try:
        db.flush()
        record_audit(db, actor.id, "commerce.import_document", "knowledge_document", document.id, detail=payload.source_ref)
        db.commit()
    except IntegrityError:
        # 并发同键导入：唯一约束兜底，回滚后返回既有记录，不产生重复暂存资料。
        db.rollback()
        existing = db.query(KnowledgeDocument).filter(KnowledgeDocument.dedup_key == idempotency_key).first()
        if not existing:
            raise HTTPException(status_code=409, detail="资料导入幂等冲突")
        return {"id": existing.id, "status": existing.status, "created": False}
    db.refresh(document)
    return {"id": document.id, "status": document.status, "sku_code": payload.sku_code, "created": True}


@router.get("/documents")
def list_documents(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|published|withdrawn)$"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_any_permission("knowledge.review", "commerce.import")),
):
    """04审核工作台数据源：列出暂存资料及其来源与SKU关联，只读无副作用。

    调用链：04前端 KnowledgeReviewView → 本接口 → knowledge_documents（join skus/products）。
    复核者（knowledge.review）与导入者（commerce.import）可见；审核/发布仍走既有
    review/publish 门禁，本接口不改变任何状态。source_ref 保留交付追溯链
    （delivery:{id}:task:{task}:v{version}），reviewed_by/reviewed_at 留痕可查。
    """

    query = db.query(KnowledgeDocument)
    if status:
        query = query.filter(KnowledgeDocument.status == status)
    documents = query.order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc()).limit(limit).all()
    sku_ids = {doc.sku_id for doc in documents if doc.sku_id}
    product_ids = {doc.product_id for doc in documents}
    skus = {row.id: row for row in db.query(SKU).filter(SKU.id.in_(sku_ids)).all()} if sku_ids else {}
    products = {row.id: row for row in db.query(Product).filter(Product.id.in_(product_ids)).all()} if product_ids else {}
    result = []
    for doc in documents:
        sku = skus.get(doc.sku_id)
        product = products.get(doc.product_id)
        result.append({
            "id": doc.id,
            "title": doc.title,
            "status": doc.status,
            "version": doc.version,
            "source_type": doc.source_type,
            "source_ref": doc.source_ref,
            "sku_code": sku.sku_code if sku else None,
            "product_code": product.product_code if product else None,
            "product_name": product.name if product else None,
            "cleaned_content": doc.cleaned_content,
            "requires_knowledge_body": _requires_knowledge_body(doc, doc.cleaned_content),
            "reviewed_by": doc.reviewed_by,
            "reviewed_at": doc.reviewed_at.isoformat() if doc.reviewed_at else None,
            "published_knowledge_id": doc.published_knowledge_id,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
        })
    return {"count": len(result), "documents": result}


@router.post("/documents/{document_id}/review")
def review_document(document_id: str, payload: ReviewRequest, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    """人工审核暂存资料；审核人和时间必须留痕。"""

    document = db.get(KnowledgeDocument, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="暂存资料不存在")
    if document.status == "published":
        raise HTTPException(status_code=409, detail="已发布知识请先撤回")
    reviewed_content = _clean_text(payload.cleaned_content) if payload.cleaned_content is not None else document.cleaned_content
    if payload.decision == "approved" and _requires_knowledge_body(document, reviewed_content):
        raise HTTPException(status_code=422, detail="请先填写经核对的商品知识正文。视频交付元数据仅用于来源追溯。")
    document.status = payload.decision
    document.reviewed_by = payload.reviewer
    document.reviewed_at = datetime.utcnow()
    if payload.cleaned_content:
        document.cleaned_content = _clean_text(payload.cleaned_content)
        document.version += 1
    record_audit(db, actor.id, "commerce.review_document", "knowledge_document", document.id, detail=payload.decision)
    db.commit()
    return {"id": document.id, "status": document.status, "version": document.version}


@router.post("/documents/{document_id}/publish")
def publish_document(document_id: str, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    """仅发布 approved 资料，并将向量写入 pgvector 字段。"""

    document = db.get(KnowledgeDocument, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="暂存资料不存在")
    if document.status != "approved":
        raise HTTPException(status_code=409, detail="未经人工审核的资料禁止发布")
    if _requires_knowledge_body(document, document.cleaned_content):
        raise HTTPException(status_code=422, detail="请先补充并审核商品知识正文。")
    embedding, embedding_model = embed_text(f"{document.title} {document.cleaned_content}")
    article = KnowledgeArticle(
        scene=document.title,
        scene_category="product_knowledge",
        customer_says=document.title,
        recommended_response=document.cleaned_content,
        key_points=[],
        embedding=embedding,
        source_type=document.source_type,
        confidence=1.0,
        is_verified=True,
        product_id=document.product_id,
        sku_id=document.sku_id,
        status="published",
        version=document.version,
        source_ref=document.source_ref,
        embedding_model=embedding_model,
        embedding_dim=len(embedding),
        real_embedding=embedding if embedding_model != "local-hash-ngram-1024-v1" else None,
        real_embedding_model=embedding_model if embedding_model != "local-hash-ngram-1024-v1" else "",
        real_embedding_dim=len(embedding) if embedding_model != "local-hash-ngram-1024-v1" else None,
        published_at=datetime.utcnow(),
    )
    db.add(article)
    db.flush()
    document.status = "published"
    document.published_knowledge_id = article.id
    record_audit(db, actor.id, "commerce.publish_document", "knowledge_document", document.id)
    db.commit()
    return {
        "document_id": document.id,
        "knowledge_id": article.id,
        "status": article.status,
        "embedding_model": article.embedding_model,
    }


@router.post("/documents/{document_id}/withdraw")
def withdraw_document(document_id: str, db: Session = Depends(get_db), actor: User = Depends(require_permission("knowledge.review"))):
    """撤回后立即取消可信标记，检索端只过滤 published + verified。"""

    document = db.get(KnowledgeDocument, document_id)
    if not document or not document.published_knowledge_id:
        raise HTTPException(status_code=404, detail="未找到已发布知识")
    article = db.get(KnowledgeArticle, document.published_knowledge_id)
    if article:
        article.status = "withdrawn"
        article.is_verified = False
        article.withdrawn_at = datetime.utcnow()
    document.status = "withdrawn"
    record_audit(db, actor.id, "commerce.withdraw_document", "knowledge_document", document.id)
    db.commit()
    return {"document_id": document.id, "status": "withdrawn"}


@router.get("/knowledge/snapshot")
def knowledge_snapshot(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("knowledge.public")),
):
    """01客服 Integrated 模式的权威知识快照：只读已人工审核发布的可信知识。

    调用链：01 Application.knowledge / Agent 证据复核 → 本接口 → knowledge_articles。
    契约（与01冻结 rag.build 逐字段对齐）：{"complete": True, "documents": [...]}，
    document 含 id/version/title/content/audience/status/verified/source，可选
    product_id 与 skus。只返回 status=published 且 is_verified=True 的记录，
    与 knowledge/search 的可信过滤完全一致；pending/rejected/withdrawn 一律排除，
    不绕过人工审核。documents 按 id 升序输出，保证01端 encode 比对确定性，
    避免无意义的索引重建。audience 固定 public：本发布链路只产生面向客户的
    商品知识，共享模型暂无 audience 字段，内部知识不经过此链路。
    本端点无任何数据库写入（不记审计、不提交）。
    """

    articles = (
        db.query(KnowledgeArticle)
        .filter(
            KnowledgeArticle.status == "published",
            KnowledgeArticle.is_verified.is_(True),
        )
        .order_by(KnowledgeArticle.id)
        .all()
    )
    sku_ids = {article.sku_id for article in articles if article.sku_id}
    sku_codes = {}
    if sku_ids:
        sku_codes = dict(db.query(SKU.id, SKU.sku_code).filter(SKU.id.in_(sku_ids)).all())
    documents = []
    for article in articles:
        content = article.recommended_response
        # 防御：空正文或超长正文不是可用知识，01端会拒绝整个快照；此处直接排除。
        if not isinstance(content, str) or not content.strip() or len(content) > 20000:
            continue
        document = {
            "id": str(article.id),
            "version": article.version or 1,
            "title": article.scene,
            "content": content,
            "audience": "public",
            "status": "published",
            "verified": True,
            "source": article.source_ref or f"{article.source_type or 'knowledge'}://{article.id}",
            "skus": [sku_codes[article.sku_id]] if article.sku_id in sku_codes else [],
        }
        if article.product_id:
            document["product_id"] = article.product_id
        documents.append(document)
    return {"complete": True, "count": len(documents), "documents": documents}


@router.get("/knowledge/search")
def search_knowledge(
    query: str = Query(min_length=1, max_length=1000),
    sku_code: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("knowledge.public")),
):
    """只检索已审核发布知识，并支持严格 SKU Metadata 过滤。"""

    vector, embedding_model = embed_text(query)
    use_real = embedding_model != "local-hash-ngram-1024-v1"
    vector_column = KnowledgeArticle.real_embedding if use_real else KnowledgeArticle.embedding
    distance = vector_column.cosine_distance(vector).label("distance")
    statement = db.query(KnowledgeArticle, distance).filter(
        KnowledgeArticle.is_verified.is_(True),
        KnowledgeArticle.status == "published",
        (KnowledgeArticle.real_embedding_model == embedding_model if use_real else KnowledgeArticle.embedding_model == embedding_model),
        (KnowledgeArticle.real_embedding_dim == len(vector) if use_real else KnowledgeArticle.embedding_dim == len(vector)),
    )
    if sku_code:
        sku = db.query(SKU).filter(SKU.sku_code == sku_code).first()
        if not sku:
            raise HTTPException(status_code=404, detail="SKU 不存在")
        statement = statement.filter(KnowledgeArticle.sku_id == sku.id)
    rows = statement.order_by(distance).limit(limit * 3 if use_real else limit).all()
    rerank_scores = {}
    if use_real and rows:
        candidates = [article.recommended_response or article.scene for article, _ in rows]
        ranked = rerank(query, candidates, model="qwen3.7-text-rerank")
        ordered = []
        for item in ranked:
            index = item.get("index")
            if isinstance(index, int) and 0 <= index < len(rows):
                ordered.append(rows[index])
                rerank_scores[rows[index][0].id] = item.get("relevance_score")
        rows = ordered[:limit]
    else:
        rows = rows[:limit]
    return {
        "query": query,
        "sku_code": sku_code,
        "embedding_model": embedding_model,
        "count": len(rows),
        "items": [
            {
                "knowledge_id": article.id,
                "title": article.scene,
                "content": article.recommended_response,
                "source_type": article.source_type,
                "source_ref": article.source_ref,
                "version": article.version,
                "distance": round(float(row_distance), 6),
                "rerank_score": rerank_scores.get(article.id),
            }
            for article, row_distance in rows
        ],
    }


@router.post("/conversations")
def record_conversation(
    payload: ConversationEventCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_permission("commerce.conversation.submit")),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=100),
):
    """客服对话只进待审核队列，不会自动发布为知识。

    Stage 1 幂等保护：可选 Idempotency-Key 请求头命中既有记录时直接返回，
    复用02交付收据的去重思路，不建设通用幂等框架；未提供键时保持原行为。
    """

    if idempotency_key:
        existing = db.query(ConversationEvent).filter(ConversationEvent.dedup_key == idempotency_key).first()
        if existing:
            return {"id": existing.id, "review_status": existing.review_status, "created": False}
    event = ConversationEvent(**payload.model_dump(), review_status="pending", dedup_key=idempotency_key)
    db.add(event)
    try:
        db.flush()
        record_audit(db, actor.id, "commerce.record_conversation", "conversation_event", event.id, detail=payload.session_id)
        db.commit()
    except IntegrityError:
        # 并发同键提交：唯一约束兜底，回滚后返回既有记录，不产生重复副作用。
        db.rollback()
        existing = db.query(ConversationEvent).filter(ConversationEvent.dedup_key == idempotency_key).first()
        if not existing:
            raise HTTPException(status_code=409, detail="对话回流幂等冲突")
        return {"id": existing.id, "review_status": existing.review_status, "created": False}
    db.refresh(event)
    return {"id": event.id, "review_status": event.review_status, "created": True}


@router.get("/conversations/pending")
def pending_conversations(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
                          _: User = Depends(require_permission("commerce.conversation.review"))):
    """供数据中台人工审核的回流列表。"""

    rows = (
        db.query(ConversationEvent)
        .filter(ConversationEvent.review_status == "pending")
        .order_by(ConversationEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "count": len(rows),
        "items": [
            {
                "id": row.id,
                "session_id": row.session_id,
                "user_message": row.user_message,
                "assistant_reply": row.assistant_reply,
                "tool_calls": row.tool_calls,
                "knowledge_citations": row.knowledge_citations,
                "handoff": row.handoff,
                "unresolved": row.unresolved,
                "review_status": row.review_status,
                "created_at": row.created_at,
            }
            for row in rows
        ],
    }
