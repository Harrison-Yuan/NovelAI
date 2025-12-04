"""
业务API接入Auth Service完整示例
展示用户登录 -> 获取token -> 业务API验证token的完整流程
"""
from fastapi import FastAPI, Depends, HTTPException
from ainovel_auth_sdk.deps import get_current_user, TokenUser

app = FastAPI(title="小说平台业务API")

# ============================================
# 第一步：用户登录（前端调用auth-service）
# ============================================
"""
前端代码示例（JavaScript/TypeScript）：

// 1. 用户登录
const loginResponse = await fetch('http://auth-service:8887/api/users/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    email: 'user@example.com',
    password: 'password123'
  })
});

const { data } = await loginResponse.json();
const token = data.access_token;  // 获取token

// 2. 存储token（localStorage或cookie）
localStorage.setItem('token', token);

// 3. 后续所有请求都携带token
const apiResponse = await fetch('http://business-api:8000/api/works', {
  headers: {
    'Authorization': `Bearer ${token}`  // 携带token
  }
});
"""

# ============================================
# 第二步：业务API验证token（自动完成）
# ============================================
@app.get("/api/works")
async def get_works(
    current_user: TokenUser = Depends(get_current_user)  # 自动验证token
):
    """
    获取用户的作品列表
    
    流程说明：
    1. 客户端请求时携带: Authorization: Bearer <token>
    2. get_current_user 依赖函数自动：
       - 从Header提取token
       - 调用auth-service的 /api/users/verify-token 验证token
       - 如果token有效，返回TokenUser对象
       - 如果token无效，抛出401错误
    3. 业务逻辑使用 current_user.id 获取用户数据
    """
    # current_user.id 是6位UUID字符串，来自auth-service验证后的用户信息
    user_id = current_user.id
    
    # 业务逻辑：根据user_id查询用户的作品
    works = get_user_works_from_db(user_id)
    
    return {
        "user_id": user_id,
        "works": works
    }

@app.post("/api/works")
async def create_work(
    work_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建新作品 - 需要登录"""
    user_id = current_user.id
    
    # 创建作品，自动关联到当前用户
    new_work = create_work_in_db(user_id, work_data)
    
    return {"success": True, "work": new_work}

@app.get("/api/public/stats")
async def get_public_stats(
    current_user: TokenUser = Depends(get_optional_current_user)  # 可选登录
):
    """
    获取公开统计信息 - 登录和未登录用户都可以访问
    
    如果用户已登录，可以显示个性化数据
    如果用户未登录，显示通用数据
    """
    if current_user:
        # 已登录用户：显示个性化统计
        return {
            "authenticated": True,
            "user_id": current_user.id,
            "stats": get_personalized_stats(current_user.id)
        }
    else:
        # 未登录用户：显示通用统计
        return {
            "authenticated": False,
            "stats": get_public_stats()
        }

# ============================================
# 内部实现说明（SDK自动处理）
# ============================================
"""
SDK内部流程（get_current_user依赖函数）：

1. 从请求Header提取token:
   Authorization: Bearer <token>

2. 调用auth-service验证API:
   POST http://auth-service:8887/api/users/verify-token
   Headers: Authorization: Bearer <token>

3. auth-service验证token:
   - 检查token格式
   - 检查token是否过期
   - 检查token是否被撤销（Redis黑名单）
   - 查询用户是否存在
   - 返回用户信息

4. SDK解析响应:
   - 如果成功：返回TokenUser对象
   - 如果失败：抛出HTTPException(401)

5. FastAPI依赖注入:
   - 如果验证成功：继续执行业务逻辑
   - 如果验证失败：自动返回401错误给客户端
"""

# ============================================
# 辅助函数（示例）
# ============================================
def get_user_works_from_db(user_id: str):
    """从数据库获取用户作品"""
    # 实际实现：查询数据库
    return []

def create_work_in_db(user_id: str, work_data: dict):
    """在数据库中创建作品"""
    # 实际实现：插入数据库
    return {"id": "work123", "user_id": user_id, **work_data}

def get_personalized_stats(user_id: str):
    """获取个性化统计"""
    return {"total_works": 10, "user_id": user_id}

def get_public_stats():
    """获取公开统计"""
    return {"total_users": 1000, "total_works": 5000}

