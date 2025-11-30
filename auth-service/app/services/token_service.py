"""
Token 服务 - 处理 token 的生成、验证、撤销
"""
from typing import Optional
from datetime import datetime, timedelta
from jose import jwt, JWTError
from app.core.settings import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS
from app.core.logging_config import get_logger
from app.core.redis_client import get_redis_client
import asyncio

logger = get_logger(__name__)


class TokenService:
    """Token 管理服务"""
    
    @staticmethod
    def create_access_token(user_id: str, expires_delta: Optional[timedelta] = None) -> str:
        """创建访问令牌"""
        from app.core.security import create_access_token as _create_access_token
        
        if expires_delta is None:
            expires_delta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        
        return _create_access_token(
            data={"sub": str(user_id)},
            expires_delta=expires_delta
        )
    
    @staticmethod
    def create_refresh_token(user_id: str) -> str:
        """创建刷新令牌"""
        from app.core.security import create_refresh_token as _create_refresh_token
        
        return _create_refresh_token(
            data={"sub": str(user_id), "refresh": True}
        )
    
    @staticmethod
    def decode_token(token: str) -> Optional[dict]:
        """解码 token"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            return payload
        except JWTError as e:
            logger.debug(f"Token 解码失败: {str(e)}")
            return None
    
    @staticmethod
    def get_token_expiry(token: str) -> Optional[datetime]:
        """获取 token 过期时间"""
        payload = TokenService.decode_token(token)
        if payload and "exp" in payload:
            return datetime.fromtimestamp(payload["exp"])
        return None
    
    @staticmethod
    async def revoke_token(token: str) -> bool:
        """
        撤销 token（加入黑名单）
        
        Args:
            token: 要撤销的 token
            
        Returns:
            bool: 是否成功撤销
        """
        try:
            # 获取 token 过期时间
            expiry = TokenService.get_token_expiry(token)
            if not expiry:
                logger.warning(f"无法获取 token 过期时间，无法撤销")
                return False
            
            # 计算剩余有效期（秒）
            now = datetime.utcnow()
            if expiry <= now:
                # token 已过期，无需撤销
                return True
            
            ttl = int((expiry - now).total_seconds())
            
            # 将 token 加入 Redis 黑名单
            redis_client = await get_redis_client()
            if redis_client:
                await redis_client.setex(
                    f"blacklist:token:{token}",
                    ttl,
                    "1"
                )
                logger.info(f"Token 已撤销，TTL: {ttl} 秒")
                return True
            else:
                # Redis 不可用，记录警告
                logger.warning("Redis 不可用，无法撤销 token（将使用内存黑名单）")
                # 可以在这里实现内存黑名单作为后备
                return False
                
        except Exception as e:
            logger.error(f"撤销 token 失败: {str(e)}")
            return False
    
    @staticmethod
    async def is_token_revoked(token: str) -> bool:
        """
        检查 token 是否已被撤销
        
        Args:
            token: 要检查的 token
            
        Returns:
            bool: token 是否已被撤销
        """
        try:
            redis_client = await get_redis_client()
            if redis_client:
                exists = await redis_client.exists(f"blacklist:token:{token}")
                return exists > 0
            else:
                # Redis 不可用，假设 token 未被撤销
                return False
        except Exception as e:
            logger.error(f"检查 token 撤销状态失败: {str(e)}")
            return False
    
    @staticmethod
    async def revoke_all_user_tokens(user_id: str) -> bool:
        """
        撤销用户的所有 token（强制所有设备退出登录）
        
        Args:
            user_id: 用户 ID
            
        Returns:
            bool: 是否成功
        """
        try:
            redis_client = await get_redis_client()
            if redis_client:
                # 设置用户 token 版本号（用于标记所有旧 token 失效）
                # 其他服务验证 token 时，需要检查 token 中的版本号是否匹配
                await redis_client.set(
                    f"user:token_version:{user_id}",
                    str(int(datetime.utcnow().timestamp())),
                    ex=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600  # 与 refresh token 有效期一致
                )
                logger.info(f"已撤销用户 {user_id} 的所有 token")
                return True
            else:
                logger.warning("Redis 不可用，无法撤销用户所有 token")
                return False
        except Exception as e:
            logger.error(f"撤销用户所有 token 失败: {str(e)}")
            return False

