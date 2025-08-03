#!/bin/bash

# 前端部署脚本 - NovelAI 前端服务
# 使用方法: ./deploy-frontend.sh [版本号]
# 示例: ./deploy-frontend.sh v1.0.0

set -e  # 遇到错误立即退出

# 配置信息
REGISTRY="registry.cn-hangzhou.aliyuncs.com"
NAMESPACE="harrison"
REPO_NAME="novelai-frontend"
USERNAME="y769062159@qq.com"
# 阿里云镜像仓库密码 - 请在此处配置您的密码
REGISTRY_PASSWORD="ybq170.."  # 请填入您的阿里云镜像仓库密码

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 打印带颜色的消息
print_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查参数
if [ $# -eq 0 ]; then
    print_error "请提供版本号"
    echo "使用方法: $0 [版本号]"
    echo "示例: $0 v1.0.0"
    exit 1
fi

VERSION=$1
IMAGE_NAME="${REGISTRY}/${NAMESPACE}/${REPO_NAME}:${VERSION}"
LATEST_IMAGE="${REGISTRY}/${NAMESPACE}/${REPO_NAME}:latest"

print_info "开始部署 NovelAI 前端服务"
print_info "版本: ${VERSION}"
print_info "镜像: ${IMAGE_NAME}"

# 检查Docker是否运行
if ! docker info > /dev/null 2>&1; then
    print_error "Docker 未运行，请启动 Docker 后重试"
    exit 1
fi

# 进入前端目录
cd "$(dirname "$0")/frontend"

print_info "当前工作目录: $(pwd)"

# 检查Dockerfile是否存在
if [ ! -f "Dockerfile" ]; then
    print_error "Dockerfile 不存在"
    exit 1
fi

# 检查pnpm-lock.yaml是否存在
if [ ! -f "pnpm-lock.yaml" ]; then
    print_error "pnpm-lock.yaml 不存在，请先运行 pnpm install"
    exit 1
fi

# 构建Docker镜像
print_info "开始构建 Docker 镜像..."
if docker build -t "${REPO_NAME}:${VERSION}" -t "${REPO_NAME}:latest" .; then
    print_success "Docker 镜像构建成功"
else
    print_error "Docker 镜像构建失败"
    exit 1
fi

# 标记镜像
print_info "标记镜像..."
docker tag "${REPO_NAME}:${VERSION}" "${IMAGE_NAME}"
docker tag "${REPO_NAME}:latest" "${LATEST_IMAGE}"
print_success "镜像标记完成"

# 登录阿里云镜像仓库
print_info "登录阿里云镜像仓库..."
if [ -z "${REGISTRY_PASSWORD}" ]; then
    print_error "请在脚本中配置 REGISTRY_PASSWORD 变量"
    print_info "请编辑脚本文件，在 REGISTRY_PASSWORD=\"\" 处填入您的阿里云镜像仓库密码"
    exit 1
fi

if echo "${REGISTRY_PASSWORD}" | docker login --username="${USERNAME}" --password-stdin "${REGISTRY}"; then
    print_success "登录成功"
else
    print_error "登录失败，请检查用户名和密码"
    exit 1
fi

# 推送镜像
print_info "推送镜像到阿里云镜像仓库..."
if docker push "${IMAGE_NAME}"; then
    print_success "版本镜像 ${VERSION} 推送成功"
else
    print_error "版本镜像推送失败"
    exit 1
fi

if docker push "${LATEST_IMAGE}"; then
    print_success "最新镜像推送成功"
else
    print_error "最新镜像推送失败"
    exit 1
fi

# 清理本地镜像（可选）
read -p "是否清理本地构建的镜像? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "清理本地镜像..."
    docker rmi "${REPO_NAME}:${VERSION}" "${REPO_NAME}:latest" "${IMAGE_NAME}" "${LATEST_IMAGE}" 2>/dev/null || true
    print_success "本地镜像清理完成"
fi

print_success "前端部署完成！"
print_info "镜像地址: ${IMAGE_NAME}"
print_info "最新镜像: ${LATEST_IMAGE}"

echo
print_info "在服务器上运行容器的命令:"
echo "docker run -d --name novelai-frontend -p 80:80 ${IMAGE_NAME}"
echo
print_info "或者使用最新版本:"
echo "docker run -d --name novelai-frontend -p 80:80 ${LATEST_IMAGE}"