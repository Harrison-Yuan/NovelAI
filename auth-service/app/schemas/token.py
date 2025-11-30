from typing import Optional, Union
from datetime import datetime
from pydantic import BaseModel, Field

class Token(BaseModel):
    """访问令牌模式"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # 过期时间（秒）
    refresh_token: Optional[str] = None
    
class TokenPayload(BaseModel):
    """令牌载荷模式"""
    sub: Union[str, int] = Field(..., description="用户标识（邮箱或ID）")
    exp: Optional[datetime] = Field(None, description="过期时间")
    
class RefreshToken(BaseModel):
    """刷新令牌请求模式"""
    refresh_token: str

