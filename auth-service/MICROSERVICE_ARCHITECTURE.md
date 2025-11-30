# AINovel 鉴权微服务架构设计

## 概述

本文档说明如何将 `auth-service` 设计为可独立部署的鉴权微服务，以及如何让其他功能服务无缝接入。

## 架构设计

### 核心原则

1. **独立部署**：鉴权服务可独立部署、扩展和维护
2. **统一认证**：所有服务使用相同的 JWT 密钥和验证逻辑
3. **轻量级验证**：其他服务无需查询数据库，直接从 token 解析用户信息
4. **易于接入**：提供 SDK、示例代码和完整文档
5. **配置统一**：统一的配置管理方案，确保密钥一致性

### 架构图

```
┌─────────────────────────────────────────────────────────┐
│                    Auth Service                         │
│  ┌──────────────────────────────────────────────────┐  │
│  │  - 用户注册/登录                                  │  │
│  │  - Token 生成/刷新                                │  │
│  │  - 用户管理                                       │  │
│  │  - 微信登录                                       │  │
│  └──────────────────────────────────────────────────┘  │
│                    Port: 8887                          │
└───────────────────────┬─────────────────────────────────┘
                        │
                        │ JWT Token (Bearer Token)
                        │
        ┌───────────────┼───────────────┬───────────────┐
        │               │               │               │
┌───────▼──────┐ ┌──────▼──────┐ ┌──────▼──────┐ ┌──────▼──────┐
│ Backend      │ │ Service A    │ │ Service B    │ │ Service C   │
│ Service      │ │              │ │              │ │              │
│              │ │              │ │              │ │              │
│ 使用 SDK     │ │ 使用 SDK     │ │ 使用 SDK     │ │ 使用 SDK     │
│ 验证 Token   │ │ 验证 Token   │ │ 验证 Token   │ │ 验证 Token   │
└──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘
        │               │               │               │
        └───────────────┴───────────────┴───────────────┘
                   共享配置（AINOVEL_SECRET_KEY）
```

## 实现方案

### 1. 统一的认证验证器（SDK）

**位置**: `auth-service/app/middlewares/auth_validator.py` 和 `auth-service/sdk/`

**功能**:
- 验证 JWT token
- 从 token 解析用户信息（无需查询数据库）
- 提供 FastAPI 依赖注入支持
- 支持可选认证（公开+登录用户）

**使用方式**:
```python
from app.middlewares.auth_validator import create_auth_validator_from_env

auth_validator = create_auth_validator_from_env()

@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user)
):
    return {"user_id": current_user.id}
```

### 2. 统一配置管理

**环境变量标准化**:
- `AINOVEL_SECRET_KEY` - JWT 密钥（所有服务必须一致）
- `AINOVEL_ALGORITHM` - JWT 算法（默认 HS256）
- `ENV` - 环境（development/production）

**配置方式**:
1. 环境变量（开发环境）
2. Docker Secrets（生产环境）
3. Kubernetes Secrets（Kubernetes 部署）
4. 配置中心（大规模部署）

详细说明请参考 [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md)。

### 3. 配置端点

**位置**: `auth-service/app/api/endpoints/config.py`

**端点**:
- `GET /api/config/config` - 获取鉴权服务配置信息
- `GET /api/config/health` - 健康检查

**用途**: 其他服务可以调用此端点获取配置信息（不包含敏感密钥）。

### 4. 接入文档和示例

**文档**:
- [INTEGRATION_GUIDE.md](./INTEGRATION_GUIDE.md) - 完整的接入指南
- [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md) - 配置管理方案
- [examples/](./examples/) - 示例代码

**示例**:
- `examples/fastapi_integration.py` - FastAPI 服务接入示例
- `examples/docker-compose.example.yml` - Docker Compose 配置示例

## 其他服务接入步骤

### 步骤 1: 安装依赖

```bash
# 方式一：使用 SDK（如果发布到 PyPI）
pip install ainovel-auth-sdk

# 方式二：直接使用（如果 SDK 在同一仓库）
# 无需安装，直接导入
```

### 步骤 2: 配置环境变量

创建 `.env` 文件：

```bash
# 必须配置：JWT 密钥（与 auth-service 保持一致）
AINOVEL_SECRET_KEY=your-secret-key-here

# 可选配置
AINOVEL_ALGORITHM=HS256
ENV=development
```

### 步骤 3: 在服务中使用

```python
from app.middlewares.auth_validator import create_auth_validator_from_env
from fastapi import FastAPI, Depends

app = FastAPI()

# 初始化认证验证器
auth_validator = create_auth_validator_from_env()

# 使用依赖注入
@app.get("/protected")
async def protected_route(
    current_user = Depends(auth_validator.get_current_user)
):
    return {"user_id": current_user.id, "email": current_user.email}
```

详细示例请参考 [INTEGRATION_GUIDE.md](./INTEGRATION_GUIDE.md)。

## 配置同步方案

### 方案一：共享配置文件（开发环境）

```bash
# shared-config/.env
AINOVEL_SECRET_KEY=shared-secret-key
AINOVEL_ALGORITHM=HS256

# 各服务通过符号链接引用
ln -s ../shared-config/.env .env
```

### 方案二：Docker Compose（推荐）

```yaml
# docker-compose.yml
services:
  auth-service:
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}
  
  backend-service:
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}  # 共享密钥
  
  service-a:
    environment:
      - AINOVEL_SECRET_KEY=${AINOVEL_SECRET_KEY}  # 共享密钥
```

### 方案三：Kubernetes Secrets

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
spec:
  template:
    spec:
      containers:
      - name: my-service
        envFrom:
        - secretRef:
            name: auth-config  # 引用共享密钥
```

详细说明请参考 [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md)。

## 优势

### 1. 解耦

- 鉴权逻辑与业务逻辑完全分离
- 各服务可以独立开发、部署和扩展
- 鉴权服务可以单独优化和升级

### 2. 可扩展性

- 新增服务只需配置环境变量即可接入
- 无需修改鉴权服务代码
- 支持水平扩展

### 3. 安全性

- 统一的密钥管理
- 轻量级验证（无需数据库查询）
- 支持密钥轮换

### 4. 易用性

- 提供 SDK 和示例代码
- 完整的文档和示例
- 统一的配置管理

## 注意事项

### 1. 密钥一致性

**重要**: 所有服务必须使用相同的 `AINOVEL_SECRET_KEY`，否则 token 验证会失败。

### 2. 用户 ID 格式

- Token 中的用户 ID 是 6 位 UUID 字符串（如 `"aB3xYz"`）
- 各服务需要确保 `user_id` 字段类型为 `str`

### 3. Token 过期

- 默认 access token 有效期：24 小时
- 默认 refresh token 有效期：7 天
- 各服务需要处理 token 过期情况

### 4. 错误处理

- 401 Unauthorized：token 无效或过期
- 403 Forbidden：用户无权访问资源
- 各服务需要统一错误处理逻辑

## 未来优化

### 1. SDK 发布

- 将 SDK 发布到 PyPI
- 提供版本管理
- 支持自动更新

### 2. 服务发现

- 集成 Consul/etcd 等服务发现
- 自动配置服务地址
- 支持负载均衡

### 3. 监控和审计

- 集成 Prometheus 监控
- 记录认证日志
- 审计认证事件

### 4. 多租户支持

- 支持多租户场景
- 租户级别的密钥管理
- 租户级别的用户隔离

## 相关文档

- [INTEGRATION_GUIDE.md](./INTEGRATION_GUIDE.md) - 完整的接入指南
- [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md) - 配置管理方案
- [README.md](./README.md) - 服务说明文档
- [examples/](./examples/) - 示例代码

## 总结

通过以上设计，`auth-service` 已经成为一个真正的微服务：

1. ✅ **独立部署**：可独立部署和扩展
2. ✅ **统一认证**：所有服务使用相同的验证逻辑
3. ✅ **易于接入**：提供 SDK、文档和示例
4. ✅ **配置统一**：统一的配置管理方案
5. ✅ **类型安全**：完整的类型定义

其他服务只需：
1. 配置环境变量 `AINOVEL_SECRET_KEY`
2. 导入 SDK
3. 使用依赖注入

即可无缝接入鉴权系统。

