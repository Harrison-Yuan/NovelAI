# AINovel 鉴权服务接入指南

本文档说明如何将其他服务接入 AINovel 鉴权系统。

## 目录

1. [架构概述](#架构概述)
2. [快速开始](#快速开始)
3. [配置说明](#配置说明)
4. [接入方式](#接入方式)
5. [最佳实践](#最佳实践)
6. [故障排查](#故障排查)

## 架构概述

```
┌─────────────────┐
│  Auth Service   │  ← 独立的鉴权微服务
│  (Port: 8887)   │      - 用户注册/登录
└────────┬────────┘      - Token 生成/刷新
         │               - 用户管理
         │ JWT Token
         │
    ┌────┴────┬──────────────┬─────────────┐
    │         │              │             │
┌───▼───┐ ┌──▼───┐    ┌──────▼────┐  ┌────▼────┐
│Backend│ │Service│    │  Service  │  │ Service │
│Service│ │   A   │    │     B     │  │    C    │
└───────┘ └──────┘    └───────────┘  └─────────┘
    │         │              │             │
    └─────────┴──────────────┴─────────────┘
             统一使用 AuthValidator 验证 Token
```

### 核心特性

- ✅ **独立部署**：鉴权服务可独立部署和扩展
- ✅ **统一认证**：所有服务使用相同的 JWT 密钥验证 token
- ✅ **轻量级验证**：无需查询数据库，直接从 token 解析用户信息
- ✅ **易于接入**：提供 SDK 和统一配置方案
- ✅ **类型安全**：完整的 TypeScript/Python 类型定义

## 快速开始

### 1. 安装依赖

```bash
# Python 服务
pip install python-jose[cryptography] python-dotenv

# 或使用 SDK（如果发布到 PyPI）
pip install ainovel-auth-sdk
```

### 2. 配置环境变量

创建 `.env` 文件：

**方式1：API 验证模式（推荐，无需共享 SECRET_KEY）**

```bash
# 必须配置：auth-service 的 URL
AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
AINOVEL_VERIFY_MODE=api

# 可选配置
ENV=development  # 或 production
AINOVEL_API_V1_STR=/api
```

**方式2：本地验证模式（需要共享 SECRET_KEY）**

```bash
# 必须配置：JWT 密钥（与 auth-service 保持一致）
AINOVEL_SECRET_KEY=your-secret-key-here
AINOVEL_VERIFY_MODE=local

# 可选配置
AINOVEL_ALGORITHM=HS256
ENV=development  # 或 production
AINOVEL_API_V1_STR=/api
```

**推荐使用方式1（API 验证模式）**，这样无需共享 SECRET_KEY，更符合微服务架构原则。

### 3. 在服务中使用

#### 方式一：使用 SDK（推荐）

```python
from ainovel_auth_sdk import create_auth_validator_from_env
from fastapi import FastAPI, Depends

app = FastAPI()

# 初始化认证验证器
auth_validator = create_auth_validator_from_env()

# 使用依赖注入
@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user):
    return {"user_id": current_user.id, "email": current_user.email}
```

#### 方式二：手动初始化

**API 验证模式（推荐）：**
```python
from ainovel_auth_sdk import AuthValidator
from fastapi import FastAPI, Depends
import os

app = FastAPI()

# 手动初始化（API 验证模式）
auth_validator = AuthValidator(
    auth_service_url=os.getenv("AINOVEL_AUTH_SERVICE_URL", "http://localhost:8887"),
    verify_mode="api",
    enable_dev_token=(os.getenv("ENV") == "development")
)

@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user)
):
    return {"user_id": current_user.id}
```

**本地验证模式（不推荐）：**
```python
from ainovel_auth_sdk import AuthValidator
from fastapi import FastAPI, Depends
import os

app = FastAPI()

# 手动初始化（本地验证模式，需要共享 SECRET_KEY）
auth_validator = AuthValidator(
    secret_key=os.getenv("AINOVEL_SECRET_KEY"),
    algorithm=os.getenv("AINOVEL_ALGORITHM", "HS256"),
    verify_mode="local",
    enable_dev_token=(os.getenv("ENV") == "development")
)

@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user)
):
    return {"user_id": current_user.id}
```

## 配置说明

### 必需配置

**API 验证模式（推荐）：**

| 环境变量 | 说明 | 示例 |
|---------|------|------|
| `AINOVEL_AUTH_SERVICE_URL` | auth-service 的 URL | `http://localhost:8887` |
| `AINOVEL_VERIFY_MODE` | 验证模式 | `api` |

**本地验证模式（不推荐）：**

| 环境变量 | 说明 | 示例 |
|---------|------|------|
| `AINOVEL_SECRET_KEY` | JWT 密钥（必须与 auth-service 一致） | `your-secret-key-here` |
| `AINOVEL_VERIFY_MODE` | 验证模式 | `local` |

### 可选配置

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| `AINOVEL_ALGORITHM` | JWT 算法 | `HS256` |
| `ENV` | 环境（development/production） | `production` |
| `AINOVEL_API_V1_STR` | API 前缀（用于 Swagger UI） | `/api` |

### 配置管理建议

#### 1. 使用配置中心（生产环境）

```python
# 从配置中心获取
import consul  # 或其他配置中心客户端

config = consul.get_config("auth-service")
secret_key = config.get("AINOVEL_SECRET_KEY")
```

#### 2. 使用环境变量（推荐）

```bash
# .env 文件（开发环境）
AINOVEL_SECRET_KEY=dev-secret-key

# 生产环境使用 Kubernetes Secret 或 Docker secrets
```

#### 3. 使用配置文件（不推荐，安全性较低）

```python
# config.yaml（不推荐用于密钥）
# 仅用于非敏感配置
```

## 接入方式

### FastAPI 服务接入

#### 完整示例

```python
from fastapi import FastAPI, Depends, HTTPException
from ainovel_auth_sdk import create_auth_validator_from_env, TokenUser

app = FastAPI(title="My Service")

# 初始化认证验证器
auth_validator = create_auth_validator_from_env()

# 需要认证的路由
@app.get("/api/user/profile")
async def get_profile(
    current_user: TokenUser = Depends(auth_validator.get_current_user)
):
    """获取用户资料（需要登录）"""
    return {
        "user_id": current_user.id,
        "email": current_user.email,
        "name": current_user.name
    }

# 可选认证的路由
@app.get("/api/public/content")
async def get_public_content(
    current_user: TokenUser | None = Depends(auth_validator.get_optional_current_user)
):
    """获取公开内容（登录用户可看到更多）"""
    if current_user:
        return {"content": "premium content", "user_id": current_user.id}
    return {"content": "free content"}

# 仅获取用户ID
@app.get("/api/user/{user_id}/resources")
async def get_user_resources(
    user_id: str = Depends(auth_validator.get_current_user_id)
):
    """获取用户资源"""
    # user_id 已从 token 中提取
    return {"user_id": user_id, "resources": []}
```

### Flask 服务接入

```python
from flask import Flask, request, jsonify
from functools import wraps
from ainovel_auth_sdk import AuthValidator
import os

app = Flask(__name__)

# 初始化认证验证器
auth_validator = AuthValidator(
    secret_key=os.getenv("AINOVEL_SECRET_KEY"),
    algorithm=os.getenv("AINOVEL_ALGORITHM", "HS256")
)

def require_auth(f):
    """认证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token:
            return jsonify({"error": "缺少认证 token"}), 401
        
        try:
            current_user = auth_validator.verify_token(token)
            request.current_user = current_user
            return f(*args, **kwargs)
        except HTTPException as e:
            return jsonify({"error": e.detail}), e.status_code
    
    return decorated_function

@app.route("/api/protected")
@require_auth
def protected_route():
    return jsonify({
        "user_id": request.current_user.id,
        "email": request.current_user.email
    })
```

### Django 服务接入

```python
# middleware.py
from django.http import JsonResponse
from ainovel_auth_sdk import AuthValidator
import os

auth_validator = AuthValidator(
    secret_key=os.getenv("AINOVEL_SECRET_KEY"),
    algorithm=os.getenv("AINOVEL_ALGORITHM", "HS256")
)

class AuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # 处理请求
        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
            try:
                request.current_user = auth_validator.verify_token(token)
            except:
                request.current_user = None
        else:
            request.current_user = None
        
        response = self.get_response(request)
        return response

# views.py
from django.views.decorators.http import require_http_methods
from django.http import JsonResponse

@require_http_methods(["GET"])
def protected_view(request):
    if not hasattr(request, "current_user") or not request.current_user:
        return JsonResponse({"error": "未认证"}, status=401)
    
    return JsonResponse({
        "user_id": request.current_user.id,
        "email": request.current_user.email
    })
```

## 最佳实践

### 1. 统一配置管理

创建共享配置文件：

```bash
# shared-config/.env.example
AINOVEL_SECRET_KEY=your-secret-key
AINOVEL_ALGORITHM=HS256
AINOVEL_AUTH_SERVICE_URL=http://auth-service:8887
```

所有服务引用此配置。

### 2. 使用 Docker Compose 统一管理

```yaml
# docker-compose.yml
version: '3.8'

services:
  auth-service:
    image: ainovel/auth-service:latest
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}
      - AINOVEL_ALGORITHM=${AINOVEL_ALGORITHM}
    ports:
      - "8887:8887"
  
  backend-service:
    image: ainovel/backend:latest
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}  # 共享密钥
      - AINOVEL_ALGORITHM=${AINOVEL_ALGORITHM}
    depends_on:
      - auth-service
  
  service-a:
    image: myapp/service-a:latest
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}  # 共享密钥
      - AINOVEL_ALGORITHM=${AINOVEL_ALGORITHM}
    depends_on:
      - auth-service
```

### 3. Kubernetes 配置

```yaml
# k8s/secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: auth-config
type: Opaque
stringData:
  AINOVEL_SECRET_KEY: your-secret-key
  AINOVEL_ALGORITHM: HS256

---
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-service
spec:
  template:
    spec:
      containers:
      - name: my-service
        envFrom:
        - secretRef:
            name: auth-config  # 引用共享密钥
```

### 4. 健康检查和监控

```python
# 在服务中添加健康检查端点
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "auth_service": "connected"  # 可选：检查 auth-service 连接
    }
```

### 5. 错误处理

```python
from fastapi import HTTPException, status
from fastapi.responses import JSONResponse

@app.exception_handler(HTTPException)
async def auth_exception_handler(request, exc: HTTPException):
    if exc.status_code == 401:
        return JSONResponse(
            status_code=401,
            content={
                "error": "认证失败",
                "message": "请检查 token 是否有效",
                "code": "AUTH_FAILED"
            }
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )
```

## 故障排查

### 问题 1: Token 验证失败

**症状**：`401 Unauthorized` 或 `Signature verification failed`

**原因**：
- `AINOVEL_SECRET_KEY` 与 auth-service 不一致
- Token 已过期
- Token 格式错误

**解决**：
1. 检查环境变量 `AINOVEL_SECRET_KEY` 是否与 auth-service 一致
2. 检查 token 是否过期（默认 24 小时）
3. 确认 token 格式：`Bearer <token>`

### 问题 2: 用户ID格式错误

**症状**：`用户ID长度不正确`

**原因**：Token 中的用户ID不是 6 位 UUID

**解决**：
1. 确认使用最新版本的 auth-service（使用 6 位 UUID）
2. 检查 token 是否来自正确的 auth-service

### 问题 3: 环境变量未加载

**症状**：`AINOVEL_SECRET_KEY 环境变量未设置`

**解决**：
1. 确认 `.env` 文件存在且格式正确
2. 确认在应用启动前加载了环境变量
3. 使用 `python-dotenv` 的 `load_dotenv()`

### 问题 4: 跨服务通信问题

**症状**：无法连接到 auth-service

**解决**：
1. 检查网络连接和防火墙设置
2. 确认 auth-service 地址和端口正确
3. 使用服务发现（如 Consul、Kubernetes DNS）

## 安全建议

1. **密钥管理**：
   - 生产环境使用密钥管理服务（如 AWS Secrets Manager、HashiCorp Vault）
   - 定期轮换密钥
   - 不同环境使用不同密钥

2. **Token 传输**：
   - 始终使用 HTTPS
   - 不要在 URL 参数中传递 token
   - 使用 `HttpOnly` cookie（如果适用）

3. **监控和审计**：
   - 记录所有认证失败事件
   - 监控异常认证模式
   - 定期审查访问日志

## 支持

如有问题，请：
1. 查看 [auth-service README](../README.md)
2. 提交 Issue
3. 联系开发团队

