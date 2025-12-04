"""
RSA密钥对管理
auth-service使用私钥签名token，接入平台使用公钥验证token
"""
import os
from pathlib import Path
from typing import Tuple, Optional
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.backends import default_backend
from app.core.logging_config import get_logger

logger = get_logger(__name__)

def generate_rsa_key_pair() -> Tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    """
    生成RSA密钥对
    
    Returns:
        (私钥, 公钥)
    """
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend()
    )
    public_key = private_key.public_key()
    return private_key, public_key

def save_private_key(private_key: rsa.RSAPrivateKey, file_path: str) -> None:
    """
    保存私钥到文件
    
    Args:
        private_key: RSA私钥
        file_path: 保存路径
    """
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    
    # 确保目录存在
    Path(file_path).parent.mkdir(parents=True, exist_ok=True)
    
    # 保存文件，设置权限（仅所有者可读）
    with open(file_path, 'wb') as f:
        f.write(pem)
    os.chmod(file_path, 0o600)  # 仅所有者可读写

def save_public_key(public_key: rsa.RSAPublicKey, file_path: str) -> None:
    """
    保存公钥到文件
    
    Args:
        public_key: RSA公钥
        file_path: 保存路径
    """
    pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    
    # 确保目录存在
    Path(file_path).parent.mkdir(parents=True, exist_ok=True)
    
    with open(file_path, 'wb') as f:
        f.write(pem)
    os.chmod(file_path, 0o644)  # 所有人可读

def load_private_key(file_path: str) -> Optional[rsa.RSAPrivateKey]:
    """
    从文件加载私钥
    
    Args:
        file_path: 私钥文件路径
        
    Returns:
        RSA私钥，如果文件不存在返回None
    """
    if not os.path.exists(file_path):
        return None
    
    try:
        with open(file_path, 'rb') as f:
            private_key = serialization.load_pem_private_key(
                f.read(),
                password=None,
                backend=default_backend()
            )
        return private_key
    except Exception as e:
        logger.error(f"加载私钥失败: {str(e)}")
        return None

def load_public_key(file_path: str) -> Optional[rsa.RSAPublicKey]:
    """
    从文件加载公钥
    
    Args:
        file_path: 公钥文件路径
        
    Returns:
        RSA公钥，如果文件不存在返回None
    """
    if not os.path.exists(file_path):
        return None
    
    try:
        with open(file_path, 'rb') as f:
            public_key = serialization.load_pem_public_key(
                f.read(),
                backend=default_backend()
            )
        return public_key
    except Exception as e:
        logger.error(f"加载公钥失败: {str(e)}")
        return None

def get_public_key_pem(public_key: rsa.RSAPublicKey) -> str:
    """
    获取公钥的PEM格式字符串
    
    Args:
        public_key: RSA公钥
        
    Returns:
        PEM格式的公钥字符串
    """
    pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return pem.decode('utf-8')

def get_private_key_pem(private_key: rsa.RSAPrivateKey) -> str:
    """
    获取私钥的PEM格式字符串
    
    Args:
        private_key: RSA私钥
        
    Returns:
        PEM格式的私钥字符串
    """
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    return pem.decode('utf-8')

def get_or_create_key_pair(
    private_key_path: str,
    public_key_path: Optional[str] = None
) -> Tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    """
    获取或创建密钥对
    
    如果密钥文件不存在，自动生成新的密钥对
    
    Args:
        private_key_path: 私钥文件路径
        public_key_path: 公钥文件路径（可选，如果不提供则不保存公钥文件）
        
    Returns:
        (私钥, 公钥)
    """
    # 尝试加载私钥
    private_key = load_private_key(private_key_path)
    
    if private_key is None:
        # 密钥不存在，生成新的密钥对
        logger.info("密钥文件不存在，生成新的RSA密钥对...")
        private_key, public_key = generate_rsa_key_pair()
        
        # 保存私钥
        save_private_key(private_key, private_key_path)
        logger.info(f"私钥已保存到: {private_key_path}")
        
        # 保存公钥（如果提供了路径）
        if public_key_path:
            save_public_key(public_key, public_key_path)
            logger.info(f"公钥已保存到: {public_key_path}")
    else:
        # 私钥存在，获取对应的公钥
        public_key = private_key.public_key()
        
        # 如果提供了公钥路径但文件不存在，保存公钥
        if public_key_path and not os.path.exists(public_key_path):
            save_public_key(public_key, public_key_path)
            logger.info(f"公钥已保存到: {public_key_path}")
    
    return private_key, public_key

