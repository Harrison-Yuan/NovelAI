"""
完整的鉴权交互流程说明

============================================
流程1: 用户登录获取Token
============================================

用户 -> 前端 -> Auth-Service

请求：
POST http://auth-service:8887/api/users/login
{
  "email": "user@example.com",
  "password": "password123"
}

响应：
{
  "success": true,
  "message": "登录成功",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "token_type": "bearer",
    "expires_in": 86400,
    "user": {
      "id": "abc123",  // 6位UUID
      "email": "user@example.com",
      "name": "User Name"
    }
  }
}

前端存储token到localStorage或cookie


============================================
流程2: 用户请求业务API（携带Token）
============================================

用户 -> 前端 -> 业务API

请求：
GET http://business-api:8000/api/works
Headers: {
  "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}


============================================
流程3: 业务API验证Token（自动完成）
============================================

业务API -> SDK -> Auth-Service

步骤3.1: SDK从请求Header提取Token
  - 从 Authorization header 提取: "Bearer <token>"
  - 提取token字符串

步骤3.2: SDK调用Auth-Service验证API
  请求：
  POST http://auth-service:8887/api/users/verify-token
  Headers: {
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
  }

步骤3.3: Auth-Service验证Token
  - 解析JWT token
  - 检查token签名（使用auth-service的SECRET_KEY）
  - 检查token是否过期
  - 检查token是否被撤销（查询Redis黑名单）
  - 查询用户是否存在（查询数据库）
  
  如果验证成功：
  响应：
  {
    "success": true,
    "message": "Token 有效",
    "data": {
      "id": "abc123",
      "email": "user@example.com",
      "name": "User Name",
      "is_active": true,
      "exp": 1234567890
    }
  }
  
  如果验证失败：
  响应：
  {
    "success": false,
    "message": "无效的 token",
    "code": 401
  }

步骤3.4: SDK解析响应
  - 如果成功：创建TokenUser对象返回
  - 如果失败：抛出HTTPException(401)

步骤3.5: FastAPI依赖注入
  - 如果验证成功：继续执行业务逻辑
  - 如果验证失败：自动返回401错误给客户端


============================================
流程4: 业务API执行业务逻辑
============================================

业务API收到验证后的用户信息：
  current_user = TokenUser(id="abc123", email="user@example.com", name="User Name")

业务逻辑：
  - 使用 current_user.id 查询用户数据
  - 确保数据隔离（只返回该用户的数据）
  - 返回业务数据

响应给客户端：
{
  "user_id": "abc123",
  "works": [...]
}


============================================
完整流程图（ASCII）
============================================

┌─────────┐
│  用户   │
└────┬────┘
     │ 1. 登录请求
     ▼
┌─────────────────┐
│   前端应用      │
└────┬────────────┘
     │ 2. POST /api/users/login
     ▼
┌─────────────────┐        3. 返回token
│  Auth-Service   │◄────────┘
│  (独立服务)     │
└─────────────────┘
     │
     │ 4. 存储token
     ▼
┌─────────────────┐
│   前端应用      │
└────┬────────────┘
     │ 5. 请求业务API (携带token)
     │    GET /api/works
     │    Authorization: Bearer <token>
     ▼
┌─────────────────┐
│   业务API       │
│  (小说平台)     │
└────┬────────────┘
     │ 6. SDK自动验证token
     │    get_current_user依赖函数
     ▼
┌─────────────────┐
│   Auth SDK       │
│  (auth_validator)│
└────┬────────────┘
     │ 7. 调用验证API
     │    POST /api/users/verify-token
     │    Authorization: Bearer <token>
     ▼
┌─────────────────┐        8. 返回用户信息
│  Auth-Service   │◄────────┘
│  (验证token)    │
└─────────────────┘
     │
     │ 9. 返回TokenUser对象
     ▼
┌─────────────────┐
│   业务API       │
│  (执行业务逻辑) │
└────┬────────────┘
     │ 10. 使用current_user.id查询数据
     │    返回业务数据
     ▼
┌─────────────────┐
│   前端应用      │
└─────────────────┘


============================================
关键点说明
============================================

1. Token的生成和验证都在Auth-Service
   - Auth-Service使用自己的SECRET_KEY签名token
   - 业务API不需要知道SECRET_KEY
   - 业务API通过API调用验证token

2. 业务API的验证是自动的
   - 使用SDK的get_current_user依赖函数
   - 自动从Header提取token
   - 自动调用auth-service验证
   - 自动处理错误（返回401）

3. 数据隔离
   - 业务API使用current_user.id查询数据
   - 确保只返回该用户的数据
   - 符合用户数据隔离规范

4. 错误处理
   - Token无效：返回401 Unauthorized
   - Token过期：返回401 Unauthorized
   - Token被撤销：返回401 Unauthorized
   - Auth-Service不可用：返回503 Service Unavailable

5. 性能考虑
   - 每次请求都会调用auth-service验证（可以缓存）
   - 验证API有速率限制（100次/分钟）
   - 建议在业务API层添加token验证结果缓存

