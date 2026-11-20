"""
支付模块基础类
定义支付提供者接口和通用数据结构
"""
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, Optional, Union
from pydantic import BaseModel

class PaymentStatus(str, Enum):
    """支付状态枚举"""
    PENDING = "pending"    # 待支付
    SUCCESS = "success"    # 支付成功
    FAILED = "failed"      # 支付失败
    CANCELLED = "cancelled"  # 已取消
    REFUNDED = "refunded"   # 已退款

class PaymentResponse(BaseModel):
    """统一支付响应模型"""
    success: bool
    payment_url: Optional[str] = None  # 支付URL（如有）
    order_id: str  # 订单ID
    provider: str  # 支付提供者
    status: PaymentStatus = PaymentStatus.PENDING
    error_message: Optional[str] = None
    raw_response: Optional[Dict[str, Any]] = None  # 原始响应数据

class CallbackResponse(BaseModel):
    """支付回调响应模型"""
    success: bool
    order_id: str
    transaction_id: Optional[str] = None
    status: PaymentStatus
    amount: Optional[float] = None
    error_message: Optional[str] = None
    raw_data: Optional[Dict[str, Any]] = None

class PaymentProvider(ABC):
    """支付提供者抽象基类"""
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """获取支付提供者名称"""
        pass
    
    @abstractmethod
    async def create_payment(self, 
                      order_id: str, 
                      amount: float, 
                      description: str,
                      notify_url: str,
                      return_url: str,
                      **kwargs) -> PaymentResponse:
        """
        创建支付
        
        Args:
            order_id: 订单ID
            amount: 支付金额
            description: 订单描述
            notify_url: 支付通知URL
            return_url: 支付完成后跳转URL
            **kwargs: 其他特定支付方式所需参数
            
        Returns:
            PaymentResponse: 支付响应
        """
        pass
    
    @abstractmethod
    async def process_callback(self, data: Union[Dict[str, Any], str]) -> CallbackResponse:
        """
        处理支付回调
        
        Args:
            data: 回调数据，可能是字典或字符串
            
        Returns:
            CallbackResponse: 回调处理结果
        """
        pass
    
    @abstractmethod
    async def query_order(self, order_id: str, **kwargs) -> PaymentResponse:
        """
        查询订单状态
        
        Args:
            order_id: 订单ID
            **kwargs: 其他特定支付方式所需参数
            
        Returns:
            PaymentResponse: 支付响应
        """
        pass
    
    @abstractmethod
    async def refund(self, 
               order_id: str, 
               amount: Optional[float] = None, 
               reason: Optional[str] = None,
               **kwargs) -> PaymentResponse:
        """
        退款
        
        Args:
            order_id: 订单ID
            amount: 退款金额，默认为全额退款
            reason: 退款原因
            **kwargs: 其他特定支付方式所需参数
            
        Returns:
            PaymentResponse: 退款响应
        """
        pass