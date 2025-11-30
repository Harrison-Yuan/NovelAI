#!/bin/bash

# Backend-Server 数据库初始化脚本
# 用于创建独立的数据库和用户

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Backend-Server 数据库初始化${NC}"
echo -e "${GREEN}========================================${NC}"

# 从环境变量读取配置，如果没有则使用默认值
POSTGRES_HOST=${POSTGRES_HOST:-localhost}
POSTGRES_PORT=${POSTGRES_PORT:-5432}
POSTGRES_ADMIN_USER=${POSTGRES_ADMIN_USER:-postgres}
POSTGRES_ADMIN_PASSWORD=${POSTGRES_ADMIN_PASSWORD:-}
POSTGRES_USER=${POSTGRES_USER:-ainovel_auth}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-ainovel_auth_password}
POSTGRES_DB=${POSTGRES_DB:-ainovel_auth}

echo -e "${YELLOW}配置信息:${NC}"
echo "  数据库主机: $POSTGRES_HOST"
echo "  数据库端口: $POSTGRES_PORT"
echo "  管理员用户: $POSTGRES_ADMIN_USER"
echo "  新用户: $POSTGRES_USER"
echo "  新数据库: $POSTGRES_DB"
echo ""

# 检查是否提供了管理员密码
if [ -z "$POSTGRES_ADMIN_PASSWORD" ]; then
    echo -e "${YELLOW}提示: 未设置 POSTGRES_ADMIN_PASSWORD，将尝试使用 .pgpass 或交互式输入${NC}"
    PGPASSWORD_OPTION=""
else
    export PGPASSWORD="$POSTGRES_ADMIN_PASSWORD"
    PGPASSWORD_OPTION=""
fi

# 构建连接字符串
PSQL_CMD="psql -h $POSTGRES_HOST -p $POSTGRES_PORT -U $POSTGRES_ADMIN_USER"

# 测试连接
echo -e "${YELLOW}测试数据库连接...${NC}"
if $PSQL_CMD -d postgres -c "SELECT 1;" > /dev/null 2>&1; then
    echo -e "${GREEN}✓ 数据库连接成功${NC}"
else
    echo -e "${RED}✗ 数据库连接失败${NC}"
    echo "请检查："
    echo "  1. PostgreSQL 服务是否运行"
    echo "  2. 主机地址和端口是否正确"
    echo "  3. 管理员用户和密码是否正确"
    exit 1
fi

# 创建用户（如果不存在）
echo -e "${YELLOW}创建数据库用户...${NC}"
$PSQL_CMD -d postgres <<EOF
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_user WHERE usename = '$POSTGRES_USER') THEN
        CREATE USER $POSTGRES_USER WITH PASSWORD '$POSTGRES_PASSWORD';
        RAISE NOTICE '用户 $POSTGRES_USER 创建成功';
    ELSE
        RAISE NOTICE '用户 $POSTGRES_USER 已存在';
    END IF;
END
\$\$;
EOF

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ 用户 $POSTGRES_USER 已就绪${NC}"
else
    echo -e "${RED}✗ 创建用户失败${NC}"
    exit 1
fi

# 创建数据库（如果不存在）
echo -e "${YELLOW}创建数据库...${NC}"
$PSQL_CMD -d postgres <<EOF
SELECT 'CREATE DATABASE $POSTGRES_DB OWNER $POSTGRES_USER'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$POSTGRES_DB')\gexec
EOF

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ 数据库 $POSTGRES_DB 已就绪${NC}"
else
    echo -e "${RED}✗ 创建数据库失败${NC}"
    exit 1
fi

# 授予权限
echo -e "${YELLOW}授予数据库权限...${NC}"
$PSQL_CMD -d $POSTGRES_DB <<EOF
GRANT ALL PRIVILEGES ON DATABASE $POSTGRES_DB TO $POSTGRES_USER;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO $POSTGRES_USER;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO $POSTGRES_USER;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO $POSTGRES_USER;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO $POSTGRES_USER;
EOF

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ 权限授予成功${NC}"
else
    echo -e "${RED}✗ 授予权限失败${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}数据库初始化完成！${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "数据库信息："
echo "  用户: $POSTGRES_USER"
echo "  数据库: $POSTGRES_DB"
echo "  连接字符串: postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@$POSTGRES_HOST:$POSTGRES_PORT/$POSTGRES_DB"
echo ""
echo "下一步："
echo "  1. 确保 .env 文件中的数据库配置正确"
echo "  2. 运行应用，表结构会自动创建"
echo "  3. 或运行: python -c 'from app.db.session import init_db; init_db()'"
echo ""

