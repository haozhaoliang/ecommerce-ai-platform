"""统一商品数据模型。

所属项目：04 数据中台、05 素材中心、06 销售考核共享后端。
上游由管理端或合成数据脚本维护，下游供客服、运营、素材与考核模块只读查询。
价格和库存采用独立时态记录，避免把易变化事实写入 RAG 知识文本。
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


def new_id() -> str:
    """生成不依赖数据库方言的 UUID 字符串主键。"""

    return str(uuid.uuid4())


class Supplier(Base):
    """商品供应商主数据，不保存私人联系人或结算凭据。"""

    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Product(Base):
    """商品主体；一个 Product 可以包含多个可销售 SKU。"""

    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str] = mapped_column(String(120), default="")
    category: Mapped[str] = mapped_column(String(120), default="", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    skus: Mapped[list["SKU"]] = relationship(back_populates="product")


class SKU(Base):
    """可销售的具体规格，是平台跨项目关联的标准业务键。"""

    __tablename__ = "skus"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    sku_code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    attributes_json: Mapped[str] = mapped_column(Text, default="{}")
    barcode: Mapped[str] = mapped_column(String(64), default="", index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    product: Mapped[Product] = relationship(back_populates="skus")


class Price(Base):
    """SKU 渠道价格记录；有效期用于回答某一时刻的真实售价。"""

    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("sku_id", "channel", "valid_from", name="uq_price_period"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sku_id: Mapped[str] = mapped_column(ForeignKey("skus.id"), index=True)
    channel: Mapped[str] = mapped_column(String(64), default="default", index=True)
    currency: Mapped[str] = mapped_column(String(3), default="CNY")
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    valid_from: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(120), default="manual")


class Inventory(Base):
    """SKU 库存快照；available 由现存量减去预留量计算。"""

    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("sku_id", "location_code", name="uq_inventory_location"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sku_id: Mapped[str] = mapped_column(ForeignKey("skus.id"), index=True)
    location_code: Mapped[str] = mapped_column(String(64), default="default", index=True)
    on_hand: Mapped[int] = mapped_column(Integer, default=0)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    observed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    @property
    def available(self) -> int:
        """返回可售库存，防止异常数据产生负数。"""

        return max(self.on_hand - self.reserved, 0)


class Promotion(Base):
    """促销活动基础记录；具体规则后续通过 SKU 关联表扩展。"""

    __tablename__ = "promotions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    rule_json: Mapped[str] = mapped_column(Text, default="{}")
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

