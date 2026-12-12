-- 新增交付收据，不改动已执行的历史迁移和业务记录。
CREATE TABLE IF NOT EXISTS generated_deliveries (
    id VARCHAR(64) PRIMARY KEY,
    payload_digest VARCHAR(64) NOT NULL,
    task_id VARCHAR(100) NOT NULL,
    product_id VARCHAR(36) NOT NULL REFERENCES products(id),
    sku_id VARCHAR(36) NOT NULL REFERENCES skus(id),
    version INTEGER NOT NULL CHECK (version > 0),
    content TEXT NOT NULL,
    asset_ids JSONB NOT NULL DEFAULT '[]',
    document_id VARCHAR(36) REFERENCES knowledge_documents(id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
