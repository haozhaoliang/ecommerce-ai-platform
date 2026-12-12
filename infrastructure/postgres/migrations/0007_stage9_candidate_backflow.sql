-- Stage 9：01候选知识回流的可选幂等键；复用0006中conversation_events.dedup_key的既有模式。
-- NULL不参与唯一约束；不改动已执行的历史迁移和既有业务记录。
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS dedup_key VARCHAR(100);
CREATE UNIQUE INDEX IF NOT EXISTS uq_knowledge_documents_dedup_key ON knowledge_documents(dedup_key);
