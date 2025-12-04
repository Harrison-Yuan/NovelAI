# AINovel 用户鉴权微服务 (Auth Service)

独立的用户认证微服务，负责所有用户相关的认证和授权功能。

## 特性

- ✅ 使用 6 位 UUID 作为用户 ID（使用 nanoid 生成）
- ✅ 完全独立的数据库（`ainovel_auth`）
- ✅ 与业务服务（backend）完全分离
- ✅ 自动启动 PostgreSQL Docker 容器
- ✅ JWT Token 认证
- ✅ 邮箱验证码注册/登录
- ✅ 微信扫码登录

## 目录结构

```
auth-service/
├── app/
│   ├── api/
│   │   ├── endpoints/
│   │   │   └── users.py          # 用户相关API（登录、注册、微信登录）
│   │   ├── deps.py                # API依赖（数据库、认证等）
│   │   └── router.py              # API路由配置
│   ├── core/                      # 核心配置
│   │   ├── settings.py            # 应用配置
│   │   ├── security.py            # 安全相关（JWT、密码哈希）
│   │   ├── logging_config.py     # 日志配置
│   │   └── exceptions.py          # 异常处理
│   ├── db/                        # 数据库
│   │   ├── session.py             # 数据库会话
│   │   └── query_filters.py       # 查询过滤器
│   ├── models/                    # 数据模型
│   │   └── __init__.py            # User模型（6位UUID ID）
│   ├── services/                  # 业务服务
│   │   ├── wechat_login_service.py    # 微信登录服务
│   │   ├── verification_service.py    # 验证码服务
│   │   └── email_service.py          # 邮件服务
│   ├── middlewares/               # 中间件
│   │   ├── security_middleware.py     # 安全中间件
│   │   └── response_formatter.py     # 响应格式化
│   ├── schemas/                   # 数据模式
│   │   └── token.py               # Token模式
│   ├── utils/                     # 工具函数
│   │   └── auth.py                # 认证工具
│   └── main.py                    # 应用入口
├── docker/                        # Docker配置
│   ├── Dockerfile
│   ├── docker-compose.dev.yml     # 开发环境（仅数据库）
│   └── docker-compose.prod.yml    # 生产环境（数据库+应用）
├── scripts/                       # 脚本
│   ├── init_database.sh           # 数据库初始化脚本
│   ├── init_database.sql          # SQL 初始化脚本
│   └── init_db.py                 # Python 初始化脚本
├── pyproject.toml                 # 项目配置和依赖
├── env.example                    # 环境变量配置示例
├── start.sh                       # 启动脚本（自动启动数据库）
└── README.md                      # 本文件
```

## 快速开始

### 1. 安装依赖

```bash
# 使用 uv（推荐）
uv sync

# 或使用 pip
pip install -r requirements.txt
```

### 2. 初始化数据库

**重要：** 在首次运行服务之前，必须先创建数据库和用户。

#### 使用启动脚本（推荐，自动处理）

```bash
./start.sh
```

启动脚本会自动：
- ✅ 检查并启动 PostgreSQL Docker 容器
- ✅ 等待数据库就绪
- ✅ 创建表结构
- ✅ 启动应用服务

#### 手动初始化

```bash
# 设置环境变量
export POSTGRES_ADMIN_USER=postgres
export POSTGRES_ADMIN_PASSWORD=your_postgres_password
export POSTGRES_PASSWORD=your_secure_password

# 运行初始化脚本
bash scripts/init_database.sh
```

详细说明请参考 [INIT_DATABASE.md](./INIT_DATABASE.md)。

### 3. 配置环境变量

复制环境变量示例文件：

```bash
cp env.example .env
```

编辑 `.env` 文件，配置必要的环境变量。详细说明请查看 `env.example` 文件中的注释。

**重要配置项：**
- 数据库配置（PostgreSQL）- **使用独立的数据库 `ainovel_auth`**
- 安全配置（SECRET_KEY）- **auth-service 使用自己的 SECRET_KEY，无需与其他服务共享**
- 邮件服务配置（SMTP）
- 微信登录配置（可选）

**关于 SECRET_KEY 的说明：**
auth-service 作为独立服务，使用自己的 SECRET_KEY 来签名 JWT token。其他服务可以通过两种方式验证 token：
1. **API 验证模式（推荐）**：通过调用 `/api/users/verify-token` 端点验证，无需共享 SECRET_KEY
2. **本地验证模式**：使用相同的 SECRET_KEY 进行本地验证（需要共享密钥，不推荐）

推荐使用 API 验证模式，这样每个服务可以独立管理自己的密钥，更符合微服务架构原则。

**注意：** `auth-service` 使用完全独立的数据库，与 `backend` 业务服务分离。默认数据库名称为 `ainovel_auth`。详细说明请参考 [DATABASE_INDEPENDENCE.md](./DATABASE_INDEPENDENCE.md)。

### 4. 运行服务

#### 使用启动脚本（推荐）

启动脚本会自动处理所有步骤：

```bash
./start.sh
```

#### 手动启动

```bash
# 开发模式
uvicorn app.main:app --reload --host 0.0.0.0 --port 8887

# 生产模式
uvicorn app.main:app --host 0.0.0.0 --port 8887
```

**注意**: 手动启动前需要确保 PostgreSQL Docker 容器已运行。

### 5. 使用 Docker 部署

#### 仅启动数据库（开发环境）

如果应用在本地运行，只需要启动数据库：

```bash
cd docker
docker-compose -f docker-compose.dev.yml up -d postgres
```

#### 完整 Docker 部署（生产环境）

```bash
# 配置环境变量
cp env.example .env.prod
# 编辑 .env.prod 文件，填写实际配置值
# 注意：Docker部署时，AINOVEL_POSTGRES_SERVER 应设置为 postgres（容器名）

# 启动所有服务（数据库 + 应用）
cd docker
docker-compose -f docker-compose.prod.yml --env-file ../.env.prod up -d
```

## 用户 ID 格式

### 6 位 UUID

- **格式**: 6 位字符（URL 安全字符集）
- **生成方式**: 使用 `nanoid` 库生成
- **字符集**: `0123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz`
- **示例**: `"aB3xYz"`, `"K9mP2q"`, `"7nQ2wR"`

### Token 中的用户 ID

Token 的 `sub` 字段包含 6 位 UUID 字符串：

```json
{
  "sub": "aB3xYz",
  "exp": 1234567890
}
```

## API 端点

### 用户认证

- `POST /api/users/register` - 用户注册
- `POST /api/users/login` - 用户登录
- `POST /api/users/logout` - 用户登出
- `GET /api/users/me` - 获取当前用户信息

### 邮箱验证

- `POST /api/users/verify-email` - 发送邮箱验证码
- `POST /api/users/forgot-password` - 忘记密码（发送重置验证码）
- `POST /api/users/reset-password` - 重置密码

### 微信登录

- `POST /api/users/wechat/qrcode` - 创建微信登录二维码
- `GET /api/users/wechat/status/{session_id}` - 获取微信登录状态
- `GET /api/users/wechat/callback` - 微信登录回调

## 微服务架构

### 设计目标

`auth-service` 设计为独立的鉴权微服务，可以被多个功能服务接入使用：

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

- ✅ **独立部署**：可独立部署和扩展
- ✅ **统一认证**：所有服务使用相同的 JWT 密钥验证 token
- ✅ **轻量级验证**：无需查询数据库，直接从 token 解析用户信息
- ✅ **易于接入**：提供 SDK 和统一配置方案
- ✅ **类型安全**：完整的 Python 类型定义

### 其他服务接入

其他服务可以通过以下方式接入：

1. **使用 SDK**（推荐）
   ```python
   from ainovel_auth_sdk import create_auth_validator_from_env
   
   auth_validator = create_auth_validator_from_env()
   
   @app.get("/protected")
   async def protected_route(
       current_user = Depends(auth_validator.get_current_user)
   ):
       return {"user_id": current_user.id}
   ```

2. **配置环境变量**

   **方式1：API 验证模式（推荐，无需共享 SECRET_KEY）**
   ```bash
   AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
   AINOVEL_VERIFY_MODE=api
   ```

   **方式2：本地验证模式（需要共享 SECRET_KEY）**
   ```bash
   AINOVEL_SECRET_KEY=your-secret-key  # 必须与 auth-service 一致
   AINOVEL_ALGORITHM=HS256
   AINOVEL_VERIFY_MODE=local
   ```

详细接入指南请参考：
- [INTEGRATION_GUIDE.md](./INTEGRATION_GUIDE.md) - 完整的接入指南
- [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md) - 配置管理方案
- [examples/](./examples/) - 接入示例代码

## 与 Backend 服务的集成

### Token 验证方式

auth-service 作为独立服务，使用自己的 `SECRET_KEY` 来签名 JWT token。其他服务可以通过两种方式验证 token：

#### 方式1：API 验证模式（推荐）

**优点：**
- 无需共享 SECRET_KEY，每个服务独立管理密钥
- 更符合微服务架构原则
- 更安全，密钥泄露影响范围小

**配置：**
```env
# backend/.env
AINOVEL_AUTH_SERVICE_URL=http://localhost:8887
AINOVEL_VERIFY_MODE=api
```

**使用：**
```python
from ainovel_auth_sdk import create_auth_validator_from_env

# 自动使用 API 验证模式
auth_validator = create_auth_validator_from_env()
```

#### 方式2：本地验证模式（不推荐）

**缺点：**
- 需要共享 SECRET_KEY，所有服务必须使用相同的密钥
- 密钥泄露影响所有服务
- 不符合微服务独立部署原则

**配置：**
```env
# auth-service/.env
AINOVEL_SECRET_KEY=your-secret-key

# backend/.env
AINOVEL_SECRET_KEY=your-secret-key  # 必须与 auth-service 相同
AINOVEL_VERIFY_MODE=local
```

**注意：** 推荐使用 API 验证模式，这样 auth-service 可以独立管理自己的密钥，其他服务通过 API 调用来验证 token，无需共享密钥。

### 用户 ID 类型

- **Auth-Service**: 用户 ID 是 `String(6)` - 6 位 UUID
- **Backend**: Token 验证后，`TokenUser.id` 是 `String(6)` - 6 位 UUID
- **其他服务**: 使用 SDK 后，`TokenUser.id` 也是 `String(6)` - 6 位 UUID

**注意**: Backend 的业务数据模型（Work, Chapter 等）的 `user_id` 外键仍然是 `Integer` 类型。如果需要完全迁移，请参考 [../backend/USER_ID_MIGRATION_TO_UUID.md](../backend/USER_ID_MIGRATION_TO_UUID.md)。

## API 端点

### 用户认证

- `POST /api/users/register` - 用户注册
- `POST /api/users/login` - 用户登录
- `POST /api/users/logout` - 用户登出
- `GET /api/users/me` - 获取当前用户信息

### 邮箱验证

- `POST /api/users/verify-email` - 发送邮箱验证码
- `POST /api/users/forgot-password` - 忘记密码（发送重置验证码）
- `POST /api/users/reset-password` - 重置密码

### 微信登录

- `POST /api/users/wechat/qrcode` - 创建微信登录二维码
- `GET /api/users/wechat/status/{session_id}` - 获取微信登录状态
- `GET /api/users/wechat/callback` - 微信登录回调

### 配置和健康检查

- `GET /api/config/config` - 获取鉴权服务配置信息（供其他服务使用）
- `GET /api/config/health` - 健康检查
- `GET /health` - 应用健康检查

## 部署说明

详细部署说明请参考：
- [INIT_DATABASE.md](./INIT_DATABASE.md) - 数据库初始化指南
- [DATABASE_INDEPENDENCE.md](./DATABASE_INDEPENDENCE.md) - 数据库独立性说明
- [DOCKER_AUTO_START.md](./DOCKER_AUTO_START.md) - Docker 自动启动说明
- [INTEGRATION_GUIDE.md](./INTEGRATION_GUIDE.md) - 其他服务接入指南
- [CONFIG_MANAGEMENT.md](./CONFIG_MANAGEMENT.md) - 配置管理方案
- [../backend/微信登录生产环境部署指南.md](../backend/微信登录生产环境部署指南.md)

## 注意事项

1. **独立的数据库**: 使用完全独立的数据库 `ainovel_auth`
2. **Token 验证方式**: 推荐使用 API 验证模式，无需共享 SECRET_KEY
3. **用户 ID 格式**: 使用 6 位 UUID 字符串，不是整数
4. **Docker 自动启动**: 启动脚本会自动启动 PostgreSQL 容器

## 与完整后端的区别

| 功能 | 完整后端 | 鉴权微服务 |
|------|---------|-----------|
| 用户登录/注册 | ✅ | ✅ |
| 微信登录 | ✅ | ✅ |
| 作品管理 | ✅ | ❌ |
| 角色管理 | ✅ | ❌ |
| 章节管理 | ✅ | ❌ |
| 搜索功能 | ✅ | ❌ |
| AI功能 | ✅ | ❌ |

## 许可证

MIT
