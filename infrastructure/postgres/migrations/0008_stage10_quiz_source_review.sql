-- Stage 10A：06考核试卷来源追溯与人工复核治理。
-- 全部新增可空列，历史试卷 review_status=NULL 兼容放行，不改动历史迁移与既有数据。
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS review_status VARCHAR(20);
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS reviewed_by VARCHAR(100);
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMP;
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS product_code VARCHAR(64);
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS source_refs JSONB;
ALTER TABLE quizzes ADD COLUMN IF NOT EXISTS generation_mode VARCHAR(20);
CREATE INDEX IF NOT EXISTS idx_quizzes_review_status ON quizzes(review_status);
CREATE INDEX IF NOT EXISTS idx_quizzes_product_code ON quizzes(product_code);
