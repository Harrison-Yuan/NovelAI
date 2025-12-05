# ==================== 构建阶段 ====================
FROM python:3.12-slim AS builder

WORKDIR /app

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

# 安装构建依赖
RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 uv
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

# 设置 PATH 环境变量（uv 安装在 /root/.local/bin）
ENV PATH="/root/.local/bin:${PATH}"

# 复制依赖文件和 README（hatchling 需要）
COPY pyproject.toml uv.lock* README.md ./

# 安装依赖（缓存此层，只有依赖变化时才重新构建）
RUN uv sync --frozen --no-dev

# ==================== 运行阶段 ====================
FROM python:3.12-slim

WORKDIR /app

# 安装运行时依赖（curl 用于健康检查）
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 从构建阶段复制 uv 和虚拟环境
COPY --from=builder /root/.local/bin/uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv

# 复制应用代码（代码变更不会影响依赖层）
COPY app ./app
COPY pyproject.toml ./

# 创建非root用户并设置权限
RUN useradd --create-home --shell /bin/bash app \
    && chown -R app:app /app
USER app

# 设置环境变量
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app"

# 暴露端口
EXPOSE 8887

# 健康检查
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8887/health || exit 1

# 启动命令（直接使用虚拟环境中的 uvicorn）
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8887"]
