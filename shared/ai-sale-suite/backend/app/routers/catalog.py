"""统一商品与 SKU 业务接口。

这些接口是客服、运营和素材模块访问价格、库存与商品事实的唯一初始入口。
接口直接读取业务表，不经过 RAG，避免模型使用过期价格或库存。
"""

import json
import re
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.catalog import Inventory, Price, Product, SKU
from app.models.database import get_db
from app.models.user import User
from app.deps import require_permission
from app.services.rbac import record_audit

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


class ProductCreate(BaseModel):
    product_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    brand: str = Field(default="", max_length=120)
    category: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=5000)


class SKUCreate(BaseModel):
    product_id: str
    sku_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    attributes: dict[str, str] = Field(default_factory=dict)


class PriceUpsert(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="CNY", min_length=3, max_length=3)
    channel: str = Field(default="default", min_length=1, max_length=64)
    source: str = Field(default="manual", max_length=120)


class InventoryUpsert(BaseModel):
    on_hand: int = Field(ge=0)
    reserved: int = Field(default=0, ge=0)
    location_code: str = Field(default="default", min_length=1, max_length=64)


def find_sku(db: Session, identifier: str) -> SKU:
    """同时支持内部 UUID 与业务 sku_code，便于各旧项目渐进接入。"""

    sku = db.query(SKU).filter(or_(SKU.id == identifier, SKU.sku_code == identifier)).first()
    if not sku:
        raise HTTPException(status_code=404, detail="SKU 不存在")
    return sku


@router.post("/products")
def create_product(payload: ProductCreate, db: Session = Depends(get_db),
                   actor: User = Depends(require_permission("catalog.write"))):
    """创建商品主体；重复业务编码返回冲突，不静默覆盖。"""

    if db.query(Product).filter(Product.product_code == payload.product_code).first():
        raise HTTPException(status_code=409, detail="product_code 已存在")
    product = Product(**payload.model_dump())
    db.add(product)
    db.flush()
    record_audit(db, actor.id, "catalog.create_product", "product", product.id, detail=payload.product_code)
    db.commit()
    db.refresh(product)
    return {"id": product.id, **payload.model_dump(), "version": product.version}


def _search_terms(text: str) -> set[str]:
    """与01冻结版 rag.tokenize 相同的分词：小写英数词 + 单个汉字 + 汉字双字组合。

    保持同一语义，使 Integrated 模式的商品召回排序与01合成目录一致，
    避免两套分词导致同一查询在两种模式下结果差异过大。
    """

    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())
    chinese = "".join(re.findall(r"[\u4e00-\u9fff]", text))
    return set(words + [chinese[i:i + 2] for i in range(len(chinese) - 1)])


@router.get("/products/search")
def search_products(
    query: str = Query(min_length=1, max_length=1000),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("catalog.read")),
):
    """01客服 Integrated 模式的商品发现入口：只读真实业务库，不含价格库存。

    调用链：01 IntegratedCommerce.search → 本接口 → products/skus 业务表。
    契约（与01冻结 Adapter 逐字段对齐）：返回 {"items": [...]}，每个 item 含
    product_id/sku/name/category/description/attributes；价格与库存必须走
    effective-price/availability 实时接口，禁止写入搜索结果或静态知识。
    排序：查询分词与商品文本分词的交集大小降序，sku_code 升序决胜，保证确定性。
    规模边界：当前平台商品为课程/合成量级，采用全量 active 目录打分；
    本端点无任何数据库写入（不记审计、不提交），空结果返回 items=[]。
    """

    terms = _search_terms(query)
    if not terms:
        return {"query": query, "count": 0, "items": []}
    rows = (
        db.query(SKU, Product)
        .join(Product, SKU.product_id == Product.id)
        .filter(SKU.status == "active", Product.status == "active")
        .all()
    )
    ranked = []
    for sku, product in rows:
        try:
            attributes = json.loads(sku.attributes_json or "{}")
        except ValueError:
            attributes = {}
        text = " ".join([
            sku.name, product.name, product.category, product.description,
            product.brand, sku.sku_code,
            " ".join(f"{k} {v}" for k, v in attributes.items()),
        ])
        score = len(terms & _search_terms(text))
        if score:
            ranked.append((score, sku.sku_code, {
                "product_id": product.id,
                "sku": sku.sku_code,
                "name": sku.name,
                "category": product.category,
                "description": product.description,
                "attributes": attributes,
            }))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    items = [item for _, _, item in ranked[:limit]]
    return {"query": query, "count": len(items), "items": items}


@router.post("/skus")
def create_sku(payload: SKUCreate, db: Session = Depends(get_db),
               actor: User = Depends(require_permission("catalog.write"))):
    """创建 SKU，并验证所属 Product 已存在。"""

    if not db.get(Product, payload.product_id):
        raise HTTPException(status_code=404, detail="Product 不存在")
    if db.query(SKU).filter(SKU.sku_code == payload.sku_code).first():
        raise HTTPException(status_code=409, detail="sku_code 已存在")
    sku = SKU(
        product_id=payload.product_id,
        sku_code=payload.sku_code,
        name=payload.name,
        attributes_json=json.dumps(payload.attributes, ensure_ascii=False, sort_keys=True),
    )
    db.add(sku)
    db.flush()
    record_audit(db, actor.id, "catalog.create_sku", "sku", sku.id, detail=payload.sku_code)
    db.commit()
    db.refresh(sku)
    return {"id": sku.id, **payload.model_dump()}


@router.get("/skus/{identifier}")
def get_sku(identifier: str, db: Session = Depends(get_db),
            _: User = Depends(require_permission("catalog.read"))):
    """返回客服回答所需的稳定商品事实，不包含价格和库存快照。"""

    sku = find_sku(db, identifier)
    return {
        "id": sku.id,
        "sku_code": sku.sku_code,
        "name": sku.name,
        "status": sku.status,
        "attributes": json.loads(sku.attributes_json or "{}"),
        "product": {
            "id": sku.product.id,
            "product_code": sku.product.product_code,
            "name": sku.product.name,
            "brand": sku.product.brand,
            "category": sku.product.category,
            "description": sku.product.description,
        },
    }


@router.put("/skus/{identifier}/price")
def set_price(identifier: str, payload: PriceUpsert, db: Session = Depends(get_db),
              actor: User = Depends(require_permission("catalog.write"))):
    """关闭同渠道旧价格并创建新时态记录。"""

    sku = find_sku(db, identifier)
    now = datetime.utcnow()
    current = (
        db.query(Price)
        .filter(Price.sku_id == sku.id, Price.channel == payload.channel, Price.valid_to.is_(None))
        .all()
    )
    for row in current:
        row.valid_to = now
    price = Price(sku_id=sku.id, valid_from=now, **payload.model_dump())
    db.add(price)
    record_audit(db, actor.id, "catalog.set_price", "sku", sku.id, detail=f"{payload.channel}:{payload.amount}")
    db.commit()
    return {"sku_id": sku.id, "sku_code": sku.sku_code, **payload.model_dump(), "valid_from": now}


@router.get("/skus/{identifier}/effective-price")
def get_effective_price(
    identifier: str,
    channel: str = Query(default="default", max_length=64),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("catalog.read")),
):
    """查询当前有效价格；没有价格时明确返回 404，禁止模型猜测。"""

    sku = find_sku(db, identifier)
    now = datetime.utcnow()
    price = (
        db.query(Price)
        .filter(
            Price.sku_id == sku.id,
            Price.channel == channel,
            Price.valid_from <= now,
            or_(Price.valid_to.is_(None), Price.valid_to > now),
        )
        .order_by(Price.valid_from.desc())
        .first()
    )
    if not price:
        raise HTTPException(status_code=404, detail="当前价格未配置")
    return {
        "sku_id": sku.id,
        "sku_code": sku.sku_code,
        "amount": str(price.amount),
        "currency": price.currency,
        "channel": price.channel,
        "source": price.source,
        "observed_at": now,
    }


@router.put("/skus/{identifier}/inventory")
def set_inventory(identifier: str, payload: InventoryUpsert, db: Session = Depends(get_db),
                  actor: User = Depends(require_permission("catalog.write"))):
    """以乐观版本号更新某仓库库存快照。"""

    sku = find_sku(db, identifier)
    row = (
        db.query(Inventory)
        .filter(Inventory.sku_id == sku.id, Inventory.location_code == payload.location_code)
        .first()
    )
    if row:
        row.on_hand = payload.on_hand
        row.reserved = payload.reserved
        row.version += 1
        row.observed_at = datetime.utcnow()
    else:
        row = Inventory(sku_id=sku.id, **payload.model_dump())
        db.add(row)
    record_audit(db, actor.id, "catalog.set_inventory", "sku", sku.id, detail=f"{payload.location_code}:{payload.on_hand}")
    db.commit()
    db.refresh(row)
    return {
        "sku_id": sku.id,
        "sku_code": sku.sku_code,
        "location_code": row.location_code,
        "on_hand": row.on_hand,
        "reserved": row.reserved,
        "available": row.available,
        "version": row.version,
        "observed_at": row.observed_at,
    }


@router.get("/skus/{identifier}/availability")
def get_availability(identifier: str, db: Session = Depends(get_db),
                     _: User = Depends(require_permission("catalog.read"))):
    """聚合 SKU 各仓库可售库存，并保留仓库级证据。"""

    sku = find_sku(db, identifier)
    rows = db.query(Inventory).filter(Inventory.sku_id == sku.id).all()
    return {
        "sku_id": sku.id,
        "sku_code": sku.sku_code,
        "available": sum(row.available for row in rows),
        "locations": [
            {
                "location_code": row.location_code,
                "available": row.available,
                "observed_at": row.observed_at,
                "version": row.version,
            }
            for row in rows
        ],
    }

