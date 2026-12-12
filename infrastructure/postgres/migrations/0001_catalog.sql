-- 统一商品数据底座初始迁移。
-- PostgreSQL/pgvector 环境先启用扩展，再建立跨项目共享的商品、SKU、价格与库存表。
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS suppliers (
    id VARCHAR(36) PRIMARY KEY,
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id VARCHAR(36) PRIMARY KEY,
    product_code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    brand VARCHAR(120) NOT NULL DEFAULT '',
    category VARCHAR(120) NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    supplier_id VARCHAR(36) REFERENCES suppliers(id),
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skus (
    id VARCHAR(36) PRIMARY KEY,
    product_id VARCHAR(36) NOT NULL REFERENCES products(id),
    sku_code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    attributes_json TEXT NOT NULL DEFAULT '{}',
    barcode VARCHAR(64) NOT NULL DEFAULT '',
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS prices (
    id VARCHAR(36) PRIMARY KEY,
    sku_id VARCHAR(36) NOT NULL REFERENCES skus(id),
    channel VARCHAR(64) NOT NULL DEFAULT 'default',
    currency VARCHAR(3) NOT NULL DEFAULT 'CNY',
    amount NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    valid_from TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    valid_to TIMESTAMP,
    source VARCHAR(120) NOT NULL DEFAULT 'manual',
    CONSTRAINT uq_price_period UNIQUE (sku_id, channel, valid_from)
);

CREATE TABLE IF NOT EXISTS inventory (
    id VARCHAR(36) PRIMARY KEY,
    sku_id VARCHAR(36) NOT NULL REFERENCES skus(id),
    location_code VARCHAR(64) NOT NULL DEFAULT 'default',
    on_hand INTEGER NOT NULL DEFAULT 0 CHECK (on_hand >= 0),
    reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    version INTEGER NOT NULL DEFAULT 1,
    observed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_inventory_location UNIQUE (sku_id, location_code)
);

CREATE INDEX IF NOT EXISTS ix_skus_product_id ON skus(product_id);
CREATE INDEX IF NOT EXISTS ix_prices_sku_period ON prices(sku_id, valid_from, valid_to);
CREATE INDEX IF NOT EXISTS ix_inventory_sku ON inventory(sku_id);

