#!/bin/bash

# 一键部署脚本 - NovelAI 完整项目
# 使用方法: ./deploy-all.sh [版本号]
# 示例: ./deploy-all.sh v1.0.0

set -e  # 遇到错误立即退出

# 配置信息
REGISTRY="registry.cn-hangzhou.aliyuncs.com"
NAMESPACE="harrison"
BACKEND_REPO="novelai"
FRONTEND_REPO="novelai-frontend"
USERNAME="y769062159@qq.com"
# 阿里云镜像仓库密码 - 请在此处配置您的密码
REGISTRY_PASSWORD="ybq170.."  # 请填入您的阿里云镜像仓库密码

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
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

print_header() {
    echo -e "${PURPLE}[DEPLOY]${NC} $1"
}

# 显示横幅
show_banner() {
    echo -e "${PURPLE}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                    NovelAI 一键部署工具                      ║"
    echo "║                                                              ║"
    echo "║  🚀 自动构建和部署前后端 Docker 镜像到阿里云镜像仓库          ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# 检查参数
if [ $# -eq 0 ]; then
    show_banner
    print_error "请提供版本号"
    echo "使用方法: $0 [版本号]"
    echo "示例: $0 v1.0.0"
    exit 1
fi

VERSION=$1

show_banner
print_header "开始部署 NovelAI 完整项目"
print_info "版本: ${VERSION}"
print_info "目标仓库: ${REGISTRY}/${NAMESPACE}/"
echo

# 检查Docker是否运行
print_info "检查 Docker 环境..."
if ! docker info > /dev/null 2>&1; then
    print_error "Docker 未运行，请启动 Docker 后重试"
    exit 1
fi
print_success "Docker 环境正常"

# 检查必要文件
print_info "检查项目文件..."
if [ ! -f "backend/Dockerfile" ]; then
    print_error "backend/Dockerfile 不存在"
    exit 1
fi

if [ ! -f "frontend/Dockerfile" ]; then
    print_error "frontend/Dockerfile 不存在"
    exit 1
fi

if [ ! -f "frontend/pnpm-lock.yaml" ]; then
    print_error "frontend/pnpm-lock.yaml 不存在，请先在前端目录运行 pnpm install"
    exit 1
fi
print_success "项目文件检查完成"

# 登录阿里云镜像仓库
print_header "登录阿里云镜像仓库"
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
echo

# 部署后端
print_header "开始部署后端服务"
BACKEND_IMAGE="${REGISTRY}/${NAMESPACE}/novelai:${VERSION}"
BACKEND_LATEST="${REGISTRY}/${NAMESPACE}/novelai:latest"

print_info "构建后端镜像..."
cd backend
if docker build -t "novelai:${VERSION}" -t "novelai:latest" .; then
    print_success "后端镜像构建成功"
else
    print_error "后端镜像构建失败"
    exit 1
fi

print_info "标记后端镜像..."
docker tag "novelai:${VERSION}" "${BACKEND_IMAGE}"
docker tag "novelai:latest" "${BACKEND_LATEST}"

print_info "推送后端镜像..."
if docker push "${BACKEND_IMAGE}" && docker push "${BACKEND_LATEST}"; then
    print_success "后端镜像推送成功"
else
    print_error "后端镜像推送失败"
    exit 1
fi
cd ..
echo

# 部署前端
print_header "开始部署前端服务"
FRONTEND_IMAGE="${REGISTRY}/${NAMESPACE}/novelai-frontend:${VERSION}"
FRONTEND_LATEST="${REGISTRY}/${NAMESPACE}/novelai-frontend:latest"

print_info "构建前端镜像..."
cd frontend
if docker build -t "novelai-frontend:${VERSION}" -t "novelai-frontend:latest" .; then
    print_success "前端镜像构建成功"
else
    print_error "前端镜像构建失败"
    exit 1
fi

print_info "标记前端镜像..."
docker tag "novelai-frontend:${VERSION}" "${FRONTEND_IMAGE}"
docker tag "novelai-frontend:latest" "${FRONTEND_LATEST}"

print_info "推送前端镜像..."
if docker push "${FRONTEND_IMAGE}" && docker push "${FRONTEND_LATEST}"; then
    print_success "前端镜像推送成功"
else
    print_error "前端镜像推送失败"
    exit 1
fi
cd ..
echo

# 清理本地镜像（可选）
read -p "是否清理本地构建的镜像? (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "清理本地镜像..."
    docker rmi "novelai:${VERSION}" "novelai:latest" "${BACKEND_IMAGE}" "${BACKEND_LATEST}" 2>/dev/null || true
    docker rmi "novelai-frontend:${VERSION}" "novelai-frontend:latest" "${FRONTEND_IMAGE}" "${FRONTEND_LATEST}" 2>/dev/null || true
    print_success "本地镜像清理完成"
fi
echo

# 部署完成
print_header "🎉 部署完成！"
echo
print_success "后端镜像: ${BACKEND_IMAGE}"
print_success "前端镜像: ${FRONTEND_IMAGE}"
echo
print_info "在服务器上运行的命令:"
echo
echo "# 启动后端服务"
echo "docker run -d --name novelai-backend -p 8000:8000 ${BACKEND_IMAGE}"
echo
echo "# 启动前端服务"
echo "docker run -d --name novelai-frontend -p 80:80 ${FRONTEND_IMAGE}"
echo
echo "# 或者使用 docker-compose"
echo "docker-compose up -d"
echo
print_info "访问地址:"
echo "前端: http://your-server-ip"
echo "后端: http://your-server-ip:8000"
echo
print_warning "请确保服务器防火墙已开放相应端口！"