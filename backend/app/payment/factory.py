"""
支付工厂类
用于创建和管理不同的支付提供者实例
"""
from typing import Dict, Type, Optional
from functools import lru_cache
from app.payment.base import PaymentProvider
from app.payment.providers.alipay import AlipayProvider
from app.payment.providers.wechatpay import WeChatPayProvider
from app.payment.providers.stripe_provider import StripeProvider
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class PaymentFactory:
    """支付工厂类，用于创建和获取支付提供者实例"""
    
    _providers: Dict[str, Type[PaymentProvider]] = {}
    
    @classmethod
    def register_provider(cls, provider_name: str, provider_class: Type[PaymentProvider]) -> None:
        """
        注册支付提供者
        
        Args:
            provider_name: 提供者名称
            provider_class: 提供者类
        """
        cls._providers[provider_name] = provider_class
    
    @classmethod
    def get_provider(cls, provider_name: str) -> Optional[PaymentProvider]:
        """
        获取指定支付提供者的实例
        
        Args:
            provider_name: 提供者名称
            
        Returns:
            Optional[PaymentProvider]: 支付提供者实例，如不存在则返回None
        """
        if provider_name not in cls._providers:
            return None
        
        provider_class = cls._providers[provider_name]
        return get_cached_provider(provider_name, provider_class)
    
    @classmethod
    def list_providers(cls) -> Dict[str, Type[PaymentProvider]]:
        """
        列出所有已注册的支付提供者
        
        Returns:
            Dict[str, Type[PaymentProvider]]: 提供者名称到类的映射
        """
        return cls._providers.copy()
    
    @classmethod
    def get_alipay_provider(cls) -> AlipayProvider:
        """
        获取支付宝提供者实例
        
        Returns:
            AlipayProvider: 支付宝提供者实例
        """
        return cls.get_provider("alipay")
    
    @classmethod
    def get_wechatpay_provider(cls) -> WeChatPayProvider:
        """
        获取微信支付提供者实例
        
        Returns:
            WeChatPayProvider: 微信支付提供者实例
        """
        return cls.get_provider("wechatpay")

@lru_cache(maxsize=16)
def get_cached_provider(provider_name: str, provider_class: Type[PaymentProvider]) -> PaymentProvider:
    """
    获取缓存的支付提供者实例（使用 LRU 缓存避免重复初始化）
    
    Args:
        provider_name: 提供者名称
        provider_class: 提供者类
        
    Returns:
        PaymentProvider: 支付提供者实例
    """
    logger.info(f"初始化支付提供者: {provider_name}")
    # ✅ Provider 不再需要传递 settings 参数，它们会从全局配置加载
    return provider_class()

# 注册内置支付提供者
PaymentFactory.register_provider("alipay", AlipayProvider)
PaymentFactory.register_provider("wechatpay", WeChatPayProvider)
PaymentFactory.register_provider("stripe", StripeProvider)