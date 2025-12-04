"""
完整的Auth服务与业务平台交互流程

展示从用户登录到业务API验证的完整过程
"""

# ============================================
# 场景：用户访问小说平台
# ============================================

"""
用户操作流程：
1. 打开小说平台前端
2. 输入邮箱密码登录
3. 浏览自己的作品列表
4. 创建新作品
"""

# ============================================
# 步骤1: 用户登录（前端 → Auth-Service）
# ============================================

"""
前端代码（JavaScript/TypeScript）：

async function login(email, password) {
  const response = await fetch('http://auth-service:8887/api/users/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  
  const data = await response.json();
  
  if (data.success) {
    // 保存token
    localStorage.setItem('token', data.data.access_token);
    localStorage.setItem('user', JSON.stringify(data.data.user));
    return data.data;
  } else {
    throw new Error(data.message);
  }
}

Auth-Service处理：
1. 验证邮箱密码
2. 查询用户信息
3. 使用RSA私钥签名JWT token（RS256算法）
4. 返回token和用户信息

Token内容（JWT Payload）：
{
  "sub": "abc123",  // 用户ID（6位UUID）
  "exp": 1234567890,  // 过期时间
  "iat": 1234567890   // 签发时间
}

Token格式：
eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhYmMxMjMiLCJleHAiOjEyMzQ1Njc4OTB9.signature
  ↑ Header (算法: RS256)    ↑ Payload (用户信息)    ↑ Signature (私钥签名)
"""

# ============================================
# 步骤2: 业务API请求（前端 → 业务API）
# ============================================

"""
前端代码：

async function getWorks() {
  const token = localStorage.getItem('token');
  
  const response = await fetch('http://business-api:8000/api/works', {
    headers: {
      'Authorization': `Bearer ${token}`  // 携带token
    }
  });
  
  if (response.status === 401) {
    // Token无效，跳转登录
    window.location.href = '/login';
    return;
  }
  
  return await response.json();
}
"""

# ============================================
# 步骤3: 业务API验证Token（业务API → SDK → Auth-Service）
# ============================================

"""
业务API代码（Python/FastAPI）：

from fastapi import FastAPI, Depends
from ainovel_auth_sdk.deps import get_current_user, TokenUser

app = FastAPI()

@app.get("/api/works")
async def get_works(
    current_user: TokenUser = Depends(get_current_user)  # 自动验证
):
    # 如果执行到这里，说明token已经验证成功
    works = get_user_works(current_user.id)
    return {"works": works}
"""

"""
SDK内部流程（get_current_user依赖函数）：

1. 提取Token
   - 从请求Header: Authorization: Bearer <token>
   - 提取token字符串

2. 获取公钥（首次或缓存失效时）
   - 调用: GET http://auth-service:8887/api/config/public-key
   - 获取PEM格式的公钥
   - 缓存公钥（避免每次请求都获取）

3. 验证Token（本地验证，使用公钥）
   - 解析JWT token
   - 使用公钥验证签名（RS256算法）
   - 检查token是否过期
   - 提取用户信息（sub字段 = 用户ID）

4. 返回结果
   - 验证成功：返回TokenUser对象
   - 验证失败：抛出HTTPException(401)

验证过程（伪代码）：
  try:
    # 使用公钥验证签名
    payload = jwt.decode(
      token,
      public_key,  # 从auth-service获取的公钥
      algorithms=["RS256"]
    )
    
    # 检查过期时间
    if payload["exp"] < current_time:
      raise HTTPException(401, "Token已过期")
    
    # 提取用户ID
    user_id = payload["sub"]
    
    # 返回用户信息
    return TokenUser(id=user_id, ...)
    
  except jwt.InvalidTokenError:
    raise HTTPException(401, "Token无效")
"""

# ============================================
# 步骤4: 执行业务逻辑
# ============================================

"""
业务API收到验证后的用户信息：
  current_user = TokenUser(
    id="abc123",           # 6位UUID
    email="user@example.com",
    name="User Name"
  )

执行业务逻辑：
  # 使用用户ID查询数据（确保数据隔离）
  works = db.query(Work).filter(Work.user_id == current_user.id).all()
  
  return {
    "user_id": current_user.id,
    "works": [{"id": w.id, "title": w.title} for w in works]
  }
"""

# ============================================
# 完整流程图
# ============================================

"""
┌─────────┐
│  用户   │
└────┬────┘
     │ 1. 登录请求
     ▼
┌─────────────────┐
│   前端应用      │
└────┬────────────┘
     │ 2. POST /api/users/login
     │    {email, password}
     ▼
┌─────────────────┐        3. 返回token（RS256签名）
│  Auth-Service   │◄────────┘
│  (使用私钥签名) │
└─────────────────┘
     │
     │ 4. 存储token
     ▼
┌─────────────────┐
│   前端应用      │
└────┬────────────┘
     │ 5. 请求业务API
     │    GET /api/works
     │    Authorization: Bearer <token>
     ▼
┌─────────────────┐
│   业务API       │
│  (小说平台)     │
└────┬────────────┘
     │ 6. SDK自动验证
     │    get_current_user依赖
     ▼
┌─────────────────┐
│   Auth SDK      │
│  (自动处理)     │
└────┬────────────┘
     │ 7. 获取公钥（首次）
     │    GET /api/config/public-key
     ▼
┌─────────────────┐        8. 返回公钥
│  Auth-Service   │◄────────┘
│  (提供公钥)     │
└─────────────────┘
     │
     │ 9. 使用公钥验证token（本地）
     ▼
┌─────────────────┐
│   Auth SDK      │
│  (验证成功)     │
└────┬────────────┘
     │ 10. 返回TokenUser对象
     ▼
┌─────────────────┐
│   业务API       │
│  (执行业务逻辑) │
└────┬────────────┘
     │ 11. 查询用户数据
     │     使用current_user.id
     ▼
┌─────────────────┐
│   前端应用      │
│  (显示数据)     │
└─────────────────┘
"""

# ============================================
# 关键点说明
# ============================================

"""
1. Token验证是自动的
   - 业务API只需使用 Depends(get_current_user)
   - SDK自动处理所有验证逻辑
   - 无需手动编写验证代码

2. 公钥验证是本地进行的
   - 首次获取公钥后，后续验证都在本地
   - 性能好，无需每次请求都调用auth-service
   - 符合业界最佳实践

3. 安全性
   - 私钥只在auth-service（保密）
   - 公钥可以公开（用于验证）
   - Token签名无法伪造（需要私钥）
   - 支持token撤销（Redis黑名单）

4. 数据隔离
   - 业务API使用current_user.id查询数据
   - 确保只返回该用户的数据
   - 符合用户数据隔离规范

5. 错误处理
   - Token无效：自动返回401
   - Token过期：自动返回401
   - Auth-Service不可用：返回503（可降级处理）
"""

# ============================================
# 与业界标准对比
# ============================================

"""
Auth0 / AWS Cognito / Keycloak 方案：
1. 提供JWKS端点（公钥集合）
2. 业务服务定期获取公钥
3. 使用公钥本地验证token

我们的方案：
1. ✅ 提供公钥端点（/api/config/public-key）
2. ✅ SDK自动获取公钥（启动时或首次使用）
3. ✅ 使用公钥本地验证token（RS256）
4. ✅ 支持token撤销（Redis黑名单）
5. ✅ 支持token刷新

✅ 完全符合业界最佳实践
✅ 实现更简单易用
✅ 性能相同（本地验证）
"""





