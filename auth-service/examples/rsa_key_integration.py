"""
RSA公钥/私钥方案接入示例
展示接入平台如何使用公钥验证token
"""

# ============================================
# 方案说明
# ============================================
"""
RS256方案的优势：
1. auth-service使用私钥签名token（私钥保密，只在auth-service）
2. 接入平台使用公钥验证token（公钥可以公开）
3. 无需共享密钥，更安全
4. 符合微服务架构原则

工作流程：
1. auth-service生成RSA密钥对（自动完成）
2. 接入平台从auth-service获取公钥（自动完成）
3. auth-service使用私钥签名token
4. 接入平台使用公钥验证token
"""

# ============================================
# 方式1：自动获取公钥（推荐，最简单）
# ============================================
"""
配置环境变量：
AINOVEL_AUTH_SERVICE_URL=http://auth-service:8887
AINOVEL_ALGORITHM=RS256

SDK会自动：
1. 从auth-service获取公钥
2. 使用公钥验证token
"""

from fastapi import FastAPI, Depends
from ainovel_auth_sdk.deps import get_current_user, TokenUser

app = FastAPI()

@app.get("/api/works")
async def get_works(
    current_user: TokenUser = Depends(get_current_user)  # 自动使用公钥验证
):
    """
    业务API - 自动使用公钥验证token
    
    内部流程：
    1. SDK从环境变量读取 AINOVEL_AUTH_SERVICE_URL
    2. SDK调用 GET /api/config/public-key 获取公钥
    3. SDK使用公钥验证token（RS256算法）
    4. 验证成功返回TokenUser对象
    """
    return {"user_id": current_user.id, "works": []}


# ============================================
# 方式2：手动配置公钥
# ============================================
"""
如果不想每次启动时获取公钥，可以手动配置：

配置环境变量：
AINOVEL_PUBLIC_KEY="-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA...
-----END PUBLIC KEY-----"
AINOVEL_ALGORITHM=RS256
"""

from ainovel_auth_sdk import AuthValidator

# 手动初始化，使用配置的公钥
auth_validator = AuthValidator(
    public_key=os.getenv("AINOVEL_PUBLIC_KEY"),
    algorithm="RS256",
    verify_mode="local"
)

@app.get("/api/chapters")
async def get_chapters(
    current_user: TokenUser = Depends(auth_validator.get_current_user)
):
    """使用手动配置的公钥验证"""
    return {"user_id": current_user.id, "chapters": []}


# ============================================
# 获取公钥的API调用示例
# ============================================
"""
接入平台可以手动获取公钥：

GET http://auth-service:8887/api/config/public-key

响应：
{
  "algorithm": "RS256",
  "public_key": "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA...\n-----END PUBLIC KEY-----\n"
}

然后保存到环境变量或配置文件中。
"""

# ============================================
# 完整接入流程
# ============================================
"""
1. auth-service配置（.env）：
   AINOVEL_ALGORITHM=RS256
   # 密钥会自动生成到 ~/.novelai/rsa_keys/

2. 接入平台配置（.env）：
   AINOVEL_AUTH_SERVICE_URL=http://auth-service:8887
   AINOVEL_ALGORITHM=RS256
   # SDK会自动获取公钥

3. 用户登录（前端）：
   POST http://auth-service:8887/api/users/login
   # 返回token（由auth-service使用私钥签名）

4. 业务API验证（自动）：
   GET http://business-api:8000/api/works
   Authorization: Bearer <token>
   # SDK自动使用公钥验证token

5. 验证成功：
   - 返回TokenUser对象
   - 业务逻辑继续执行

6. 验证失败：
   - 返回401错误
   - 前端提示重新登录
"""

