-- Stage 1 统一身份与权限贯通：仅新增可空列与索引，不改动历史迁移和既有业务记录。
-- quiz_attempts.owner_user_id：作答归属用户，历史匿名记录保持NULL（仅复核权限可见）。
ALTER TABLE quiz_attempts ADD COLUMN IF NOT EXISTS owner_user_id INTEGER REFERENCES users(id);
CREATE INDEX IF NOT EXISTS ix_quiz_attempts_owner_user_id ON quiz_attempts(owner_user_id);
-- conversation_events.dedup_key：客服回流可选幂等键，NULL不参与唯一约束。
ALTER TABLE conversation_events ADD COLUMN IF NOT EXISTS dedup_key VARCHAR(100);
CREATE UNIQUE INDEX IF NOT EXISTS uq_conversation_events_dedup_key ON conversation_events(dedup_key);
