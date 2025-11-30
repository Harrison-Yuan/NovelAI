"""
AINovel Auth Service SDK
用于其他服务快速接入鉴权系统
"""
from .auth_validator import AuthValidator, TokenUser, create_auth_validator_from_env

__all__ = [
    "AuthValidator",
    "TokenUser",
    "create_auth_validator_from_env",
]

__version__ = "0.1.0"

