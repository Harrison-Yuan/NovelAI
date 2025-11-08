"""
支付 Repository
负责支付相关的数据库操作
"""
from typing import Optional, List
from decimal import Decimal
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app import models
from app.payment.base import PaymentStatus
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class PaymentRepository:
    """支付数据访问层"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_payment(
        self,
        user_id: int,
        order_id: str,
        amount: Decimal,
        payment_method: str,
        status: str = "PENDING"
    ) -> models.Payment:
        """
        创建支付订单
        
        Args:
            user_id: 用户ID
            order_id: 订单ID
            amount: 支付金额
            payment_method: 支付方式
            status: 支付状态
            
        Returns:
            Payment: 支付订单对象
        """
        payment = models.Payment(
            user_id=user_id,
            order_id=order_id,
            amount=amount,
            payment_method=models.PaymentMethod(payment_method),
            status=models.PaymentStatus(status)
        )
        self.db.add(payment)
        self.db.flush()  # 获取 ID 但不提交
        return payment
    
    def find_by_order_id(self, order_id: str) -> Optional[models.Payment]:
        """
        根据订单ID查询支付记录
        
        Args:
            order_id: 订单ID
            
        Returns:
            Optional[Payment]: 支付记录，不存在返回 None
        """
        return self.db.query(models.Payment).filter(
            models.Payment.order_id == order_id
        ).first()
    
    def find_by_user_id(
        self,
        user_id: int,
        status: Optional[str] = None,
        limit: int = 10
    ) -> List[models.Payment]:
        """
        查询用户的支付记录
        
        Args:
            user_id: 用户ID
            status: 支付状态过滤（可选）
            limit: 返回数量限制
            
        Returns:
            List[Payment]: 支付记录列表
        """
        query = self.db.query(models.Payment).filter(
            models.Payment.user_id == user_id
        )
        
        if status:
            query = query.filter(models.Payment.status == models.PaymentStatus(status))
        
        return query.order_by(models.Payment.created_at.desc()).limit(limit).all()
    
    def find_by_idempotency_key(
        self,
        user_id: int,
        idempotency_key: str
    ) -> Optional[models.Payment]:
        """
        根据幂等键查询订单
        
        Args:
            user_id: 用户ID
            idempotency_key: 幂等键
            
        Returns:
            Optional[Payment]: 支付记录
        """
        return self.db.query(models.Payment).filter(
            and_(
                models.Payment.user_id == user_id,
                models.Payment.order_id.like(f"%{idempotency_key}%")
            )
        ).first()
    
    def update_payment_status(
        self,
        order_id: str,
        status: str,
        transaction_id: Optional[str] = None,
        callback_data: Optional[dict] = None
    ) -> bool:
        """
        更新支付状态
        
        Args:
            order_id: 订单ID
            status: 新状态
            transaction_id: 第三方交易ID
            callback_data: 回调数据
            
        Returns:
            bool: 是否更新成功
        """
        payment = self.find_by_order_id(order_id)
        if not payment:
            return False
        
        payment.status = models.PaymentStatus(status)
        
        if transaction_id:
            payment.transaction_id = transaction_id
        
        if callback_data:
            payment.callback_data = callback_data
        
        if status == "SUCCESS":
            payment.paid_at = datetime.utcnow()
        
        self.db.flush()
        return True
    
    def create_subscription(
        self,
        user_id: int,
        plan: str,
        billing_cycle: str,
        end_date: datetime,
        is_active: bool = False
    ) -> models.Subscription:
        """
        创建订阅
        
        Args:
            user_id: 用户ID
            plan: 订阅计划
            billing_cycle: 计费周期
            end_date: 结束日期
            is_active: 是否激活
            
        Returns:
            Subscription: 订阅对象
        """
        subscription = models.Subscription(
            user_id=user_id,
            plan=models.SubscriptionPlan(plan),
            billing_cycle=models.BillingCycle(billing_cycle),
            end_date=end_date,
            is_active=is_active
        )
        self.db.add(subscription)
        self.db.flush()
        return subscription
    
    def find_active_subscription(self, user_id: int) -> Optional[models.Subscription]:
        """
        查询用户的活跃订阅
        
        Args:
            user_id: 用户ID
            
        Returns:
            Optional[Subscription]: 活跃订阅
        """
        return self.db.query(models.Subscription).filter(
            and_(
                models.Subscription.user_id == user_id,
                models.Subscription.is_active == True
            )
        ).first()
    
    def find_latest_inactive_subscription(self, user_id: int) -> Optional[models.Subscription]:
        """
        查询用户最新的未激活订阅
        
        Args:
            user_id: 用户ID
            
        Returns:
            Optional[Subscription]: 最新的未激活订阅
        """
        return self.db.query(models.Subscription).filter(
            and_(
                models.Subscription.user_id == user_id,
                models.Subscription.is_active == False
            )
        ).order_by(models.Subscription.created_at.desc()).first()
    
    def deactivate_user_subscriptions(self, user_id: int) -> int:
        """
        停用用户的所有订阅
        
        Args:
            user_id: 用户ID
            
        Returns:
            int: 停用的订阅数量
        """
        count = self.db.query(models.Subscription).filter(
            and_(
                models.Subscription.user_id == user_id,
                models.Subscription.is_active == True
            )
        ).update({"is_active": False})
        
        self.db.flush()
        return count
    
    def activate_subscription(self, subscription_id: int) -> bool:
        """
        激活订阅
        
        Args:
            subscription_id: 订阅ID
            
        Returns:
            bool: 是否激活成功
        """
        subscription = self.db.query(models.Subscription).get(subscription_id)
        if not subscription:
            return False
        
        # 先停用该用户的其他订阅
        self.deactivate_user_subscriptions(subscription.user_id)
        
        # 激活当前订阅
        subscription.is_active = True
        self.db.flush()
        return True

