-- PostgreSQL 初始化脚本
-- 此脚本在数据库首次创建时自动执行

-- 创建必要的扩展
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- 用于文本相似度搜索

-- 设置时区
SET timezone = 'UTC';

-- 输出日志
\echo 'Database initialized successfully!'
\echo 'Extensions created: uuid-ossp, pg_trgm'

