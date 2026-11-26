# 使用官方Python运行时作为父镜像
FROM python:3.12-slim

# 设置工作目录
WORKDIR /app

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

# 安装系统依赖和 uv
RUN apt-get update && apt-get install -y \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

# 复制依赖声明（锁文件必须一起复制，否则下面的 --locked 无从校验）
COPY pyproject.toml .
COPY uv.lock .
COPY .python-version .

# 同步依赖（只安装依赖，不构建项目本身）
# `--locked`：锁与 pyproject 不一致时**直接构建失败**，而不是悄悄重新解析出一份
# 谁也没见过的依赖树（pyproject 里 37/39 条是 `>=` 开区间，只有锁文件能决定镜像内容）。
# llama-cpp-python 使用官方预编译 CPU wheel，避免源码编译（需要 CMake/g++）
ENV UV_EXTRA_INDEX_URL="https://abetlen.github.io/llama-cpp-python/whl/cpu"
RUN uv sync --locked --no-install-project

# 复制应用代码
COPY . .

# 应用包导入路径（uv run --no-sync 直接以 /app 为 PYTHONPATH）
ENV PYTHONPATH=/app

# 创建非root用户（固定 UID/GID 1000，与宿主机日志目录 chown 对应）
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash app \
    && mkdir -p /app/logs \
    && chown -R app:app /app
USER app

# 暴露端口（项目约定后端端口 18888，与 app/core/settings.py 的 SERVER_PORT 一致）
EXPOSE 18888

# 健康检查
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:18888/health || exit 1

# 启动命令（--no-sync：依赖已在镜像中安装，跳过启动时的同步/构建）
CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "18888"]