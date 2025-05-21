"""
统一支付服务
使用统一支付模块提供支付服务
"""
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, Optional, List, Union

from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app import models
from app.payment import PaymentFactory, PaymentStatus, PaymentResponse
from app.schemas import payment as payment_schemas

logger = logging.getLogger(__name__)

class UnifiedPaymentService:
    """统一支付服务"""
    
    def __init__(self, db: Session):
        """
        初始化统一支付服务
        
        Args:
            db: 数据库会话
        """
        self.db = db
    
    def _generate_order_id(self) -> str:
        """生成唯一订单ID"""
        return f"AINovel_{uuid.uuid4().hex[:16]}_{int(datetime.now().timestamp())}"
    
    def _calculate_subscription_end_date(self, billing_cycle: payment_schemas.BillingCycle) -> datetime:
        """根据计费周期计算订阅结束日期"""
        now = datetime.now()
        if billing_cycle == payment_schemas.BillingCycle.YEARLY:
            return now.replace(year=now.year + 1)
        return now.replace(month=now.month + 1)  # 默认按月
    
    def _get_plan_amount(self, plan: payment_schemas.SubscriptionPlan, 
                         billing_cycle: payment_schemas.BillingCycle) -> float:
        """获取计划价格"""
        from app.core.settings import PLAN_PRICES
        
        if plan == payment_schemas.SubscriptionPlan.FREE:
            return 0
        
        plan_key = plan.value
        cycle_key = billing_cycle.value
        
        return PLAN_PRICES.get(plan_key, {}).get(cycle_key, 0)
    
    async def create_payment(self, 
                       user_id: int, 
                       payment_data: payment_schemas.PaymentCreate) -> Dict[str, Any]:
        """
        创建支付
        
        Args:
            user_id: 用户ID
            payment_data: 支付数据
            
        Returns:
            Dict[str, Any]: 支付响应
        """
        # 计算金额
        amount = payment_data.amount
        if amount == 0:
            amount = self._get_plan_amount(payment_data.plan, payment_data.billing_cycle)
        
        # 生成订单ID
        order_id = self._generate_order_id()
        
        # 创建支付记录
        payment = models.Payment(
            user_id=user_id,
            payment_method=models.PaymentMethod(payment_data.payment_method.value),
            amount=amount,
            order_id=order_id,
            status=models.PaymentStatus.PENDING
        )
        
        self.db.add(payment)
        self.db.commit()
        self.db.refresh(payment)
        
        # 获取对应的支付提供者
        provider_name = payment_data.payment_method.value
        provider = PaymentFactory.get_provider(provider_name)
        
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的支付方式: {provider_name}"
            )
        
        # 创建支付
        payment_response = await provider.create_payment(
            order_id=order_id,
            amount=amount,
            description=f"AINovel {payment_data.plan.value} 订阅",
            notify_url="",  # 使用默认配置的回调URL
            return_url=payment_data.return_url,
            **payment_data.dict(exclude={"payment_method", "amount", "return_url", "billing_cycle", "plan"})
        )
        
        if not payment_response.success:
            # 支付创建失败，更新状态
            payment.status = models.PaymentStatus.FAILED
            self.db.commit()
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"创建支付失败: {payment_response.error_message}"
            )
        
        # 创建订阅（支付成功后激活）
        subscription_end_date = self._calculate_subscription_end_date(payment_data.billing_cycle)
        subscription = models.Subscription(
            user_id=user_id,
            plan=models.SubscriptionPlan(payment_data.plan.value),
            billing_cycle=models.BillingCycle(payment_data.billing_cycle.value),
            is_active=False,  # 支付成功后激活
            end_date=subscription_end_date
        )
        
        self.db.add(subscription)
        self.db.commit()
        
        # 返回支付响应
        return {
            "id": payment.id,
            "payment_method": payment_data.payment_method,
            "amount": payment.amount,
            "order_id": payment.order_id,
            "status": payment_schemas.PaymentStatus(payment.status.value),
            "created_at": payment.created_at,
            "payment_url": payment_response.payment_url
        }
    
    async def handle_payment_callback(self, 
                                provider_name: str, 
                                data: Union[Dict[str, Any], str]) -> bool:
        """
        处理支付回调
        
        Args:
            provider_name: 支付提供者名称
            data: 回调数据
            
        Returns:
            bool: 处理是否成功
        """
        # 获取支付提供者
        provider = PaymentFactory.get_provider(provider_name)
        if not provider:
            logger.error(f"不支持的支付方式: {provider_name}")
            return False
        
        # 处理回调
        callback_response = await provider.process_callback(data)
        
        if not callback_response.success:
            logger.error(f"处理支付回调失败: {callback_response.error_message}")
            return False
        
        # 查找支付记录
        payment = self.db.query(models.Payment).filter(
            models.Payment.order_id == callback_response.order_id
        ).first()
        
        if not payment:
            logger.error(f"找不到订单: {callback_response.order_id}")
            return False
        
        # 更新支付状态
        if callback_response.status == PaymentStatus.SUCCESS:
            payment.status = models.PaymentStatus.SUCCESS
            payment.transaction_id = callback_response.transaction_id
            
            # 记录回调数据
            payment.callback_data = callback_response.raw_data
            
            # 激活订阅
            self._activate_subscription(payment.user_id)
        
        elif callback_response.status == PaymentStatus.CANCELLED:
            payment.status = models.PaymentStatus.CANCELLED
            payment.callback_data = callback_response.raw_data
        
        self.db.commit()
        return True
    
    async def query_payment_status(self, order_id: str) -> Optional[payment_schemas.PaymentStatusResponse]:
        """
        查询支付状态
        
        Args:
            order_id: 订单ID
            
        Returns:
            Optional[payment_schemas.PaymentStatusResponse]: 支付状态
        """
        # 查找支付记录
        payment = self.db.query(models.Payment).filter(
            models.Payment.order_id == order_id
        ).first()
        
        if not payment:
            return None
        
        # 如果支付状态为待支付，查询最新状态
        if payment.status == models.PaymentStatus.PENDING:
            # 获取支付提供者
            provider = PaymentFactory.get_provider(payment.payment_method.value)
            
            if provider:
                # 查询支付状态
                payment_response = await provider.query_order(order_id)
                
                if payment_response.success:
                    # 更新支付状态
                    updated_status = payment_response.status
                    
                    if updated_status != PaymentStatus(payment.status.value):
                        payment.status = models.PaymentStatus(updated_status.value)
                        self.db.commit()
                        
                        # 如果支付成功，激活订阅
                        if updated_status == PaymentStatus.SUCCESS:
                            self._activate_subscription(payment.user_id)
        
        # 返回状态
        return payment_schemas.PaymentStatusResponse(
            order_id=payment.order_id,
            status=payment_schemas.PaymentStatus(payment.status.value),
            transaction_id=payment.transaction_id
        )
    
    def _activate_subscription(self, user_id: int) -> None:
        """
        激活用户订阅
        
        Args:
            user_id: 用户ID
        """
        # 找到最新的未激活订阅
        subscription = (
            self.db.query(models.Subscription)
            .filter(
                models.Subscription.user_id == user_id,
                models.Subscription.is_active == False
            )
            .order_by(models.Subscription.created_at.desc())
            .first()
        )
        
        if subscription:
            # 停用现有激活的订阅
            active_subscriptions = (
                self.db.query(models.Subscription)
                .filter(
                    models.Subscription.user_id == user_id,
                    models.Subscription.is_active == True
                )
                .all()
            )
            
            for active_sub in active_subscriptions:
                active_sub.is_active = False
            
            # 激活新订阅
            subscription.is_active = True
            self.db.commit()
    
    def get_active_subscription(self, user_id: int) -> Optional[payment_schemas.SubscriptionResponse]:
        """
        获取用户活跃订阅
        
        Args:
            user_id: 用户ID
            
        Returns:
            Optional[payment_schemas.SubscriptionResponse]: 订阅信息
        """
        # 查找活跃订阅
        subscription = self.db.query(models.Subscription).filter(
            models.Subscription.user_id == user_id,
            models.Subscription.is_active == True
        ).first()
        
        if not subscription:
            return None
        
        # 返回订阅信息
        return payment_schemas.SubscriptionResponse(
            id=subscription.id,
            user_id=subscription.user_id,
            plan=payment_schemas.SubscriptionPlan(subscription.plan.value),
            billing_cycle=payment_schemas.BillingCycle(subscription.billing_cycle.value),
            start_date=subscription.start_date,
            end_date=subscription.end_date,
            is_active=subscription.is_active,
            auto_renew=subscription.auto_renew,
            created_at=subscription.created_at,
            updated_at=subscription.updated_at
        )
    
    def get_subscription_plans(self) -> List[Dict[str, Any]]:
        """
        获取所有可用的订阅计划
        
        Returns:
            List[Dict[str, Any]]: 订阅计划列表
        """
        from app.core.settings import PLAN_PRICES
        
        # 构建订阅计划列表
        return [
            {
                "id": "free",
                "name": "免费版",
                "description": "基础功能，适合体验使用",
                "features": ["基础创作功能", "每日有限AI生成", "基础大纲管理"],
                "prices": PLAN_PRICES.get("free", {"monthly": 0, "yearly": 0}),
                "popular": False
            },
            {
                "id": "pro",
                "name": "专业版",
                "description": "全功能访问，适合个人创作者",
                "features": ["全部创作功能", "高级AI辅助", "无限大纲与角色", "优先客户支持"],
                "prices": PLAN_PRICES.get("pro", {"monthly": 39.99, "yearly": 399.99}),
                "popular": True
            },
            {
                "id": "enterprise",
                "name": "企业版",
                "description": "团队协作，适合专业工作室",
                "features": ["全部专业版功能", "多用户协作", "批量导出", "专属客户经理", "API访问"],
                "prices": PLAN_PRICES.get("enterprise", {"monthly": 99.99, "yearly": 999.99}),
                "popular": False
            }
        ]