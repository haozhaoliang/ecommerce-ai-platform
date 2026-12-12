-- 第三阶段增量迁移：为已存在的知识表增加真实 Embedding 隔离列。
-- 使用 IF NOT EXISTS，兼容已执行 0002 的旧数据库与全新数据库升级。
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding vector(1024);
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding_model VARCHAR(120) NOT NULL DEFAULT '';
ALTER TABLE knowledge_articles ADD COLUMN IF NOT EXISTS real_embedding_dim INTEGER;

CREATE INDEX IF NOT EXISTS ix_knowledge_articles_real_embedding_hnsw
    ON knowledge_articles USING hnsw (real_embedding vector_cosine_ops);
