"""首个电商业务闭环的审核、素材与对话回流模型。

这些表是原课程数据中台模型的电商适配层：不替换 RawChat、Material 或
KnowledgeArticle，而是为它们补充 SKU 关联、人工审核和跨项目追溯信息。
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


def new_id() -> str:
    """使用应用层 UUID，便于未来对象存储和独立服务共享业务键。"""

    return str(uuid.uuid4())


class KnowledgeDocument(Base):
    """商品资料暂存区；只有 approved 记录才允许发布为可检索知识。"""

    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    sku_id: Mapped[str | None] = mapped_column(ForeignKey("skus.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240))
    raw_content: Mapped[str] = mapped_column(Text)
    cleaned_content: Mapped[str] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(64), default="synthetic")
    source_ref: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    published_knowledge_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Stage 9：01候选回流可选幂等键；同一 Idempotency-Key 重复导入返回既有记录，NULL 不参与唯一约束。
    dedup_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MediaAsset(Base):
    """素材业务元数据；文件本体仍由本地目录或 S3/TOS 对象存储承载。"""

    __tablename__ = "media_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sku_id: Mapped[str] = mapped_column(ForeignKey("skus.id"), index=True)
    asset_type: Mapped[str] = mapped_column(String(32), index=True)
    uri: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSONB, default=list)
    source: Mapped[str] = mapped_column(String(100), default="synthetic-seed")
    review_status: Mapped[str] = mapped_column(String(32), default="approved", index=True)
    publish_status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ConversationEvent(Base):
    """客服每轮对话的回流快照，保留工具轨迹和知识引用供人工审核。"""

    __tablename__ = "conversation_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(100), index=True)
    user_message: Mapped[str] = mapped_column(Text)
    assistant_reply: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)
    knowledge_citations: Mapped[list] = mapped_column(JSONB, default=list)
    handoff: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    unresolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    review_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    # Stage 1：跨应用回流可选幂等键；同一 Idempotency-Key 重复提交返回既有记录，NULL 不参与唯一约束。
    dedup_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class GeneratedDelivery(Base):
    """跨应用交付收据：主键防止重复副作用，摘要防止同一版本被静默覆盖。

    02文本交付：id=sha256(task_id,sku_id,version)，payload_digest=规范化payload摘要；
    Stage 5 03视频切片交付：id=sha256("live-clip",task_id,clip_index,sku_code)，
    payload_digest=切片文件SHA-256（同键不同文件内容返回409），version=clip_index+1，
    content=切片事实元数据（来源任务/时间范围/文件指纹），不含Mock转录文本。
    """

    __tablename__ = "generated_deliveries"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload_digest: Mapped[str] = mapped_column(String(64))
    task_id: Mapped[str] = mapped_column(String(100))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    sku_id: Mapped[str] = mapped_column(ForeignKey("skus.id"))
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    asset_ids: Mapped[list] = mapped_column(JSONB, default=list)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("knowledge_documents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
