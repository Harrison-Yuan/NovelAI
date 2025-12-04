"""
Token验证机制详解 - 业务API如何知道token是对的还是错的

核心问题：业务API如何验证token？
答案：通过调用auth-service的验证API，auth-service会告诉你token是否有效
"""

# ============================================
# 场景：用户请求业务API
# ============================================

"""
用户请求：
GET http://business-api:8000/api/works
Headers: {
  "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
"""

# ============================================
# 业务API代码（简化版）
# ============================================

from fastapi import FastAPI, Depends, HTTPException, Request
from ainovel_auth_sdk.deps import get_current_user, TokenUser

app = FastAPI()

@app.get("/api/works")
async def get_works(
    request: Request,  # 包含请求信息
    current_user: TokenUser = Depends(get_current_user)  # 自动验证
):
    """
    当这个函数被调用时，发生了什么？
    
    1. FastAPI看到Depends(get_current_user)，会先执行get_current_user
    2. get_current_user会：
       a. 从request.headers中提取token
       b. 调用auth-service验证token
       c. 如果token有效，返回TokenUser对象
       d. 如果token无效，抛出HTTPException(401)
    3. 如果验证成功，继续执行get_works函数
    4. 如果验证失败，FastAPI自动返回401错误给客户端
    """
    # 如果执行到这里，说明token已经验证成功
    # current_user.id 就是验证后的用户ID
    return {"user_id": current_user.id, "works": []}


# ============================================
# get_current_user内部实现（简化版）
# ============================================

async def get_current_user_impl(request: Request) -> TokenUser:
    """
    这是get_current_user的简化实现，展示验证过程
    """
    import httpx
    
    # 步骤1: 从请求Header提取token
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="缺少认证token")
    
    token = authorization.replace("Bearer ", "").strip()
    
    # 步骤2: 调用auth-service验证token
    auth_service_url = "http://auth-service:8887"  # 从环境变量读取
    verify_url = f"{auth_service_url}/api/users/verify-token"
    
    try:
        # 发送验证请求
        response = httpx.post(
            verify_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=5.0
        )
        
        # 步骤3: 解析响应
        if response.status_code == 200:
            data = response.json()
            
            # token有效
            if data.get("success") and data.get("data"):
                user_data = data["data"]
                return TokenUser(
                    id=user_data["id"],
                    email=user_data.get("email"),
                    name=user_data.get("name")
                )
        
        # token无效
        raise HTTPException(status_code=401, detail="Token无效或已过期")
        
    except httpx.RequestError:
        # auth-service不可用
        raise HTTPException(status_code=503, detail="认证服务暂时不可用")


# ============================================
# auth-service验证token的过程（简化版）
# ============================================

def auth_service_verify_token(token: str):
    """
    auth-service的verify-token端点内部逻辑（简化版）
    """
    from jose import jwt
    from app.core.settings import SECRET_KEY, ALGORITHM
    
    try:
        # 步骤1: 解析JWT token
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        # 如果SECRET_KEY不匹配，这里会抛出异常
        
        # 步骤2: 检查token是否过期
        import time
        exp = payload.get("exp")
        if exp and exp < time.time():
            return {"success": False, "message": "Token已过期", "code": 401}
        
        # 步骤3: 检查token是否被撤销（查询Redis黑名单）
        # if token in redis_blacklist:
        #     return {"success": False, "message": "Token已被撤销", "code": 401}
        
        # 步骤4: 查询用户是否存在
        user_id = payload.get("sub")  # 6位UUID
        # user = db.query(User).filter(User.id == user_id).first()
        # if not user:
        #     return {"success": False, "message": "用户不存在", "code": 401}
        
        # 步骤5: 返回用户信息
        return {
            "success": True,
            "message": "Token有效",
            "data": {
                "id": user_id,
                "email": "user@example.com",
                "name": "User Name"
            }
        }
        
    except jwt.ExpiredSignatureError:
        return {"success": False, "message": "Token已过期", "code": 401}
    except jwt.InvalidTokenError:
        return {"success": False, "message": "Token无效", "code": 401}


# ============================================
# 关键点总结
# ============================================

"""
1. Token的验证在auth-service完成
   - auth-service使用自己的SECRET_KEY验证token
   - 如果SECRET_KEY不匹配，验证会失败
   - 业务API不需要知道SECRET_KEY

2. 业务API通过API调用验证token
   - 业务API调用auth-service的verify-token API
   - auth-service返回验证结果
   - 业务API根据结果决定是否继续处理请求

3. 验证失败的情况
   - Token格式错误：jwt.InvalidTokenError
   - Token已过期：jwt.ExpiredSignatureError
   - Token被撤销：Redis黑名单检查
   - 用户不存在：数据库查询失败
   - SECRET_KEY不匹配：jwt解码失败

4. 验证成功的标志
   - auth-service返回success=true
   - 返回用户信息（id, email, name等）
   - 业务API收到TokenUser对象

5. 安全性
   - Token由auth-service签名，只有auth-service能验证
   - 业务API无法伪造token（不知道SECRET_KEY）
   - Token验证是实时的（每次请求都验证）
   - 支持token撤销（Redis黑名单）
"""

