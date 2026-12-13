-- 新建容器库先启用向量扩展。旧库的 ALTER 迁移在应用基表存在后独立执行。
CREATE EXTENSION IF NOT EXISTS vector;
