-- 保留历史匿名作答；新版本可记录销售人员姓名或工号，不修改历史迁移。
ALTER TABLE quiz_attempts ADD COLUMN IF NOT EXISTS salesperson VARCHAR(100) NOT NULL DEFAULT '';
