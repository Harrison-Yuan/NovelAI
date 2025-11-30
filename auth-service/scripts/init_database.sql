-- Backend-Server 数据库初始化 SQL 脚本
-- 用于创建独立的数据库和用户

-- 注意：此脚本需要以 PostgreSQL 超级用户（通常是 postgres）身份运行
-- 使用方法: psql -h localhost -U postgres -f init_database.sql

-- 配置变量（根据实际情况修改）
\set db_user 'ainovel_auth'
\set db_password 'ainovel_auth_password'
\set db_name 'ainovel_auth'

-- 创建用户（如果不存在）
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_user WHERE usename = :'db_user') THEN
        CREATE USER :db_user WITH PASSWORD :'db_password';
        RAISE NOTICE '用户 % 创建成功', :'db_user';
    ELSE
        RAISE NOTICE '用户 % 已存在', :'db_user';
    END IF;
END
$$;

-- 创建数据库（如果不存在）
SELECT 'CREATE DATABASE ' || :'db_name' || ' OWNER ' || :'db_user'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db_name')\gexec

-- 连接到新创建的数据库
\c :db_name

-- 授予权限
GRANT ALL PRIVILEGES ON DATABASE :db_name TO :db_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO :db_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO :db_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO :db_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO :db_user;

-- 显示结果
\echo '数据库初始化完成！'
\echo '用户: ' :db_user
\echo '数据库: ' :db_name

