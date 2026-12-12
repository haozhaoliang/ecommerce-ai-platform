"""写入可公开的合成商品数据，用于本地集成验证。

脚本只创建虚构商品、SKU、价格和库存，不读取课程数据库或私人聊天记录。
重复执行会按业务编码跳过已有记录，避免破坏现有环境。
"""

from decimal import Decimal

from app.models.catalog import Inventory, Price, Product, SKU
from app.models.database import get_engine, get_session_local


def main() -> None:
    """初始化表并写入三种商品及多个 SKU 的合成演示数据。"""

    from app.models.database import Base

    Base.metadata.create_all(bind=get_engine())
    db = get_session_local()()
    try:
        products = [
            ("DEMO-COFFEE-01", "山岚手冲咖啡礼盒", "食品饮料", "原创合成商品：不同烘焙度挂耳咖啡。"),
            ("DEMO-TEA-01", "云岭冷泡茶组合", "食品饮料", "原创合成商品：无糖冷泡茶包。"),
            ("DEMO-LAMP-01", "微光桌面氛围灯", "家居用品", "原创合成商品：三档色温桌面灯。"),
        ]
        product_rows = {}
        for product_code, name, category, description in products:
            product = db.query(Product).filter(Product.product_code == product_code).first()
            if not product:
                product = Product(
                    product_code=product_code,
                    name=name,
                    brand="合成示例品牌",
                    category=category,
                    description=description,
                )
                db.add(product)
                db.flush()
            product_rows[product_code] = product

        demo_rows = [
            ("DEMO-COFFEE-01", "DEMO-COFFEE-LIGHT", "浅烘焙 10 包", "89.00", 120, 8),
            ("DEMO-COFFEE-01", "DEMO-COFFEE-DARK", "深烘焙 10 包", "92.00", 80, 5),
            ("DEMO-TEA-01", "DEMO-TEA-PEACH", "蜜桃味 12 包", "49.00", 65, 10),
            ("DEMO-TEA-01", "DEMO-TEA-LEMON", "柠檬味 12 包", "49.00", 0, 0),
            ("DEMO-LAMP-01", "DEMO-LAMP-WARM", "暖光款", "129.00", 28, 3),
            ("DEMO-LAMP-01", "DEMO-LAMP-MULTI", "三色温款", "159.00", 16, 2),
        ]
        for product_code, code, name, amount, on_hand, reserved in demo_rows:
            sku = db.query(SKU).filter(SKU.sku_code == code).first()
            if sku:
                continue
            sku = SKU(product_id=product_rows[product_code].id, sku_code=code, name=name)
            db.add(sku)
            db.flush()
            db.add(Price(sku_id=sku.id, amount=Decimal(amount), source="synthetic-seed"))
            db.add(
                Inventory(
                    sku_id=sku.id,
                    location_code="demo-warehouse",
                    on_hand=on_hand,
                    reserved=reserved,
                )
            )
        db.commit()
        print("Synthetic catalog is ready.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
