#!/bin/bash

set -e

# ========================================
# AINovel Auth Service - Docker 构建脚本
# ========================================

# 阿里云容器镜像服务配置
ALIYUN_USERNAME="y769062159@qq.com"
ALIYUN_PASSWORD="ybq170.."
REGISTRY="registry.cn-hangzhou.aliyuncs.com"
NAMESPACE="harrison"
IMAGE_NAME="ainovel-auth-service"
TAG="${1:-latest}"  # 支持通过参数指定版本，默认 latest

# 项目信息
PROJECT_NAME="AINovel Auth Service"
PROJECT_VERSION=$(grep '^version' pyproject.toml | sed 's/version = "\(.*\)"/\1/')

# 清理函数
cleanup() {
    echo "=> 清理登录信息..."
    docker logout "$REGISTRY" >/dev/null 2>&1 || true
}
trap cleanup EXIT

# 颜色输出
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================="
echo -e "${BLUE}  $PROJECT_NAME - Docker 构建${NC}"
echo "========================================="
echo -e "项目版本: ${GREEN}v$PROJECT_VERSION${NC}"
echo -e "镜像标签: ${GREEN}$TAG${NC}"
echo -e "目标平台: ${GREEN}linux/amd64${NC}"
echo

# 1. 检查 Docker Buildx
echo "=> 1. 检查 Docker Buildx..."
if ! docker buildx version >/dev/null 2>&1; then
    echo -e "${YELLOW}⚠️  Docker Buildx 未安装，尝试创建 builder...${NC}"
    docker buildx create --use
fi

# 2. 登录阿里云
echo "=> 2. 登录阿里云容器镜像服务..."
echo "$ALIYUN_PASSWORD" | docker login -u "$ALIYUN_USERNAME" --password-stdin "$REGISTRY" || {
    echo -e "${YELLOW}❌ 登录失败${NC}"
    exit 1
}
echo -e "${GREEN}✓ 登录成功${NC}"

# 3. 构建镜像
echo "=> 3. 构建 Docker 镜像..."
echo -e "   Dockerfile: ${BLUE}docker/Dockerfile${NC}"
echo -e "   镜像名称: ${BLUE}$REGISTRY/$NAMESPACE/$IMAGE_NAME:$TAG${NC}"
echo

docker buildx build \
    --platform linux/amd64 \
    --file docker/Dockerfile \
    --tag $REGISTRY/$NAMESPACE/$IMAGE_NAME:$TAG \
    --tag $REGISTRY/$NAMESPACE/$IMAGE_NAME:v$PROJECT_VERSION \
    --push \
    . || {
    echo -e "${YELLOW}❌ 构建失败${NC}"
    exit 1
}

echo
echo -e "${GREEN}=========================================${NC}"
echo -e "${GREEN}✅ 构建完成！${NC}"
echo -e "${GREEN}=========================================${NC}"
echo
echo -e "📦 镜像信息:"
echo -e "   - ${BLUE}$REGISTRY/$NAMESPACE/$IMAGE_NAME:$TAG${NC}"
echo -e "   - ${BLUE}$REGISTRY/$NAMESPACE/$IMAGE_NAME:v$PROJECT_VERSION${NC}"
echo
echo -e "📝 部署说明:"
echo -e "   1. 更新 ${BLUE}docker/docker-compose.prod.yml${NC}"
echo -e "   2. 将 backend 服务的 build 配置替换为:"
echo -e "      ${GREEN}image: $REGISTRY/$NAMESPACE/$IMAGE_NAME:$TAG${NC}"
echo
echo -e "🚀 快速部署命令:"
echo -e "   ${BLUE}cd docker${NC}"
echo -e "   ${BLUE}docker-compose -f docker-compose.prod.yml --env-file ../.env up -d${NC}"
echo
echo -e "📚 更多信息请查看: ${BLUE}部署说明.md${NC}"
echo
