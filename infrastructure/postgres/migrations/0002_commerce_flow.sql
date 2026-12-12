-- 首个真实闭环：商品资料审核、素材 SKU 关联、知识发布和对话回流。
-- 迁移可重复执行，不删除课程原有表或字段。

CREATE TABLE IF NOT EXISTS promotions (
    id VARCHAR(36) PRIMARY KEY,
    code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    rule_json TEXT NOT NULL DEFAULT '{}',
    starts_at TIMESTAMP NOT NULL,
    ends_at TIMESTAMP NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id VARCHAR(36) PRIMARY KEY,
    product_id VARCHAR(36) NOT NULL REFERENCES products(id),
    sku_id VARCHAR(36) REFERENCES skus(id),
    title VARCHAR(240) NOT NULL,
    raw_content TEXT NOT NULL,
    cleaned_content TEXT NOT NULL,
    source_type VARCHAR(64) NOT NULL DEFAULT 'synthetic',
    source_ref VARCHAR(500) NOT NULL DEFAULT '',
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    version INTEGER NOT NULL DEFAULT 1,
    reviewed_by VARCHAR(100),
    reviewed_at TIMESTAMP,
    published_knowledge_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS media_assets (
    id VARCHAR(36) PRIMARY KEY,
    sku_id VARCHAR(36) NOT NULL REFERENCES skus(id),
    asset_type VARCHAR(32) NOT NULL,
    uri VARCHAR(500) NOT NULL,
    title VARCHAR(240) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    source VARCHAR(100) NOT NULL DEFAULT 'synthetic-seed',
    review_status VARCHAR(32) NOT NULL DEFAULT 'approved',
    publish_status VARCHAR(32) NOT NULL DEFAULT 'draft',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS conversation_events (
    id VARCHAR(36) PRIMARY KEY,
    session_id VARCHAR(100) NOT NULL,
    user_message TEXT NOT NULL,
    assistant_reply TEXT NOT NULL,
    tool_calls JSONB NOT NULL DEFAULT '[]'::jsonb,
    knowledge_citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    handoff BOOLEAN NOT NULL DEFAULT FALSE,
    unresolved BOOLEAN NOT NULL DEFAULT FALSE,
    review_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS product_id VARCHAR(36) REFERENCES products(id);
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS sku_id VARCHAR(36) REFERENCES skus(id);
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS status VARCHAR(32) NOT NULL DEFAULT 'draft';
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS source_ref VARCHAR(500) NOT NULL DEFAULT '';
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS embedding_model VARCHAR(120) NOT NULL DEFAULT '';
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS embedding_dim INTEGER;
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding vector(1024);
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding_model VARCHAR(120) NOT NULL DEFAULT '';
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding_dim INTEGER;
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS published_at TIMESTAMP;
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS withdrawn_at TIMESTAMP;

CREATE INDEX IF NOT EXISTS ix_knowledge_documents_status ON knowledge_documents(status);
CREATE INDEX IF NOT EXISTS ix_knowledge_documents_sku ON knowledge_documents(sku_id);
CREATE INDEX IF NOT EXISTS ix_media_assets_sku ON media_assets(sku_id);
CREATE INDEX IF NOT EXISTS ix_conversation_events_review ON conversation_events(review_status, created_at);
CREATE INDEX IF NOT EXISTS ix_knowledge_articles_publish ON knowledge_articles(status, is_verified, sku_id);
CREATE INDEX IF NOT EXISTS ix_knowledge_articles_embedding_hnsw
    ON knowledge_articles USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS ix_knowledge_articles_real_embedding_hnsw
    ON knowledge_articles USING hnsw (real_embedding vector_cosine_ops);
