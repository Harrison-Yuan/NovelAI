"""
Stripe 支付提供者实现
支持国际支付，包括信用卡、Apple Pay、Google Pay 等
"""
import stripe
from typing import Dict, Any, Optional
from decimal import Decimal

from app.payment.base import PaymentProvider, PaymentResponse, CallbackResponse, PaymentStatus
from app.core.settings import AppSettings, settings
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class StripeProvider(PaymentProvider):
    """Stripe 支付提供者"""
    
    def __init__(self, app_settings: AppSettings = None):
        """
        初始化 Stripe 支付提供者
        
        Args:
            app_settings: 应用配置（可选，默认从全局配置加载）
        """
        self.settings = app_settings
        self._validate_config()
        self._setup_client()
    
    def _validate_config(self) -> None:
        """验证 Stripe 配置"""
        missing = []
        
        stripe_secret_key = settings.get("STRIPE_SECRET_KEY")
        stripe_webhook_secret = settings.get("STRIPE_WEBHOOK_SECRET")
        stripe_publishable_key = settings.get("STRIPE_PUBLISHABLE_KEY")
        
        if not stripe_secret_key:
            missing.append("STRIPE_SECRET_KEY")
        if not stripe_webhook_secret:
            missing.append("STRIPE_WEBHOOK_SECRET")
        if not stripe_publishable_key:
            missing.append("STRIPE_PUBLISHABLE_KEY")
        
        if missing:
            logger.warning(f"Stripe 配置缺失: {', '.join(missing)}")
        else:
            logger.info("Stripe 配置验证通过")
    
    def _setup_client(self):
        """初始化 Stripe 客户端"""
        try:
            stripe.api_key = settings.get("STRIPE_SECRET_KEY")
            self.webhook_secret = settings.get("STRIPE_WEBHOOK_SECRET")
            self.publishable_key = settings.get("STRIPE_PUBLISHABLE_KEY")
            
            if stripe.api_key:
                logger.info("Stripe 客户端初始化成功")
            else:
                logger.warning("Stripe API Key 未配置")
                
        except Exception as e:
            logger.exception(f"初始化 Stripe 客户端失败: {e}")
    
    @property
    def provider_name(self) -> str:
        return "stripe"
    
    async def create_payment(
        self,
        order_id: str,
        amount: float,
        description: str,
        notify_url: str = None,
        return_url: str = None,
        **kwargs
    ) -> PaymentResponse:
        """
        创建 Stripe 支付
        
        Args:
            order_id: 订单ID
            amount: 支付金额
            description: 订单描述
            notify_url: 支付通知URL（Stripe 使用 Webhook）
            return_url: 支付完成后跳转URL
            **kwargs: 其他参数
                currency: 货币代码，默认 "usd"
                customer_email: 客户邮箱
                payment_method_types: 支付方式列表，默认 ["card"]
                
        Returns:
            PaymentResponse: 支付响应
        """
        logger.info(f"开始创建 Stripe 支付订单: order_id={order_id}, amount={amount}")
        
        if not stripe.api_key:
            logger.error("Stripe 客户端未初始化")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="Stripe 客户端未初始化"
            )
        
        try:
            currency = kwargs.get("currency", "usd").lower()
            customer_email = kwargs.get("customer_email")
            
            # 创建 PaymentIntent
            intent_params = {
                "amount": int(amount * 100),  # Stripe 使用最小货币单位（美分）
                "currency": currency,
                "description": description,
                "metadata": {
                    "order_id": order_id,
                },
                "automatic_payment_methods": {
                    "enabled": True,
                },
            }
            
            # 如果提供了返回URL，添加 receipt_email
            if customer_email:
                intent_params["receipt_email"] = customer_email
            
            # 如果提供了返回URL，可以创建 Checkout Session
            if return_url:
                session = stripe.checkout.Session.create(
                    payment_method_types=kwargs.get("payment_method_types", ["card"]),
                    line_items=[
                        {
                            "price_data": {
                                "currency": currency,
                                "product_data": {
                                    "name": description,
                                },
                                "unit_amount": int(amount * 100),
                            },
                            "quantity": 1,
                        },
                    ],
                    mode="payment",
                    success_url=return_url + "?session_id={CHECKOUT_SESSION_ID}",
                    cancel_url=return_url + "?canceled=true",
                    metadata={"order_id": order_id},
                    customer_email=customer_email,
                )
                
                logger.info(f"Stripe Checkout Session 创建成功: {session.id}")
                
                return PaymentResponse(
                    success=True,
                    order_id=order_id,
                    provider=self.provider_name,
                    transaction_id=session.id,
                    payment_url=session.url,
                    status=PaymentStatus.PENDING,
                    extra_data={
                        "session_id": session.id,
                        "publishable_key": self.publishable_key,
                    }
                )
            else:
                # 创建 PaymentIntent（需要前端集成）
                intent = stripe.PaymentIntent.create(**intent_params)
                
                logger.info(f"Stripe PaymentIntent 创建成功: {intent.id}")
                
                return PaymentResponse(
                    success=True,
                    order_id=order_id,
                    provider=self.provider_name,
                    transaction_id=intent.id,
                    client_secret=intent.client_secret,  # 前端需要
                    status=PaymentStatus.PENDING,
                    extra_data={
                        "payment_intent_id": intent.id,
                        "client_secret": intent.client_secret,
                        "publishable_key": self.publishable_key,
                    }
                )
                
        except stripe.error.CardError as e:
            # 卡被拒绝
            logger.error(f"Stripe 卡支付失败: {e.user_message}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=e.user_message
            )
        except stripe.error.StripeError as e:
            logger.exception(f"Stripe 支付失败: {e}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=str(e)
            )
        except Exception as e:
            logger.exception(f"创建 Stripe 支付失败: {e}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"支付创建失败: {str(e)}"
            )
    
    async def query_payment(self, order_id: str, transaction_id: str = None) -> PaymentResponse:
        """
        查询 Stripe 支付状态
        
        Args:
            order_id: 订单ID
            transaction_id: Stripe PaymentIntent ID 或 Session ID
            
        Returns:
            PaymentResponse: 支付响应
        """
        logger.info(f"查询 Stripe 支付状态: order_id={order_id}, transaction_id={transaction_id}")
        
        if not stripe.api_key:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="Stripe 客户端未初始化"
            )
        
        try:
            # 判断是 PaymentIntent 还是 Checkout Session
            if transaction_id.startswith("cs_"):
                # Checkout Session
                session = stripe.checkout.Session.retrieve(transaction_id)
                payment_status = session.payment_status
                
                if payment_status == "paid":
                    status = PaymentStatus.SUCCESS
                elif payment_status == "unpaid":
                    status = PaymentStatus.PENDING
                else:
                    status = PaymentStatus.FAILED
                
                return PaymentResponse(
                    success=True,
                    order_id=order_id,
                    provider=self.provider_name,
                    transaction_id=transaction_id,
                    status=status,
                    paid_amount=session.amount_total / 100 if session.amount_total else 0,
                )
            else:
                # PaymentIntent
                intent = stripe.PaymentIntent.retrieve(transaction_id)
                
                if intent.status == "succeeded":
                    status = PaymentStatus.SUCCESS
                elif intent.status in ["requires_payment_method", "requires_confirmation", "requires_action"]:
                    status = PaymentStatus.PENDING
                elif intent.status == "canceled":
                    status = PaymentStatus.CANCELLED
                else:
                    status = PaymentStatus.FAILED
                
                return PaymentResponse(
                    success=True,
                    order_id=order_id,
                    provider=self.provider_name,
                    transaction_id=transaction_id,
                    status=status,
                    paid_amount=intent.amount / 100 if intent.amount else 0,
                )
                
        except stripe.error.StripeError as e:
            logger.exception(f"查询 Stripe 支付失败: {e}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=str(e)
            )
    
    async def refund_payment(
        self,
        order_id: str,
        transaction_id: str,
        amount: float = None,
        reason: str = None
    ) -> PaymentResponse:
        """
        Stripe 退款
        
        Args:
            order_id: 订单ID
            transaction_id: Stripe PaymentIntent ID
            amount: 退款金额（None 表示全额退款）
            reason: 退款原因
            
        Returns:
            PaymentResponse: 退款响应
        """
        logger.info(f"开始 Stripe 退款: order_id={order_id}, amount={amount}")
        
        if not stripe.api_key:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="Stripe 客户端未初始化"
            )
        
        try:
            refund_params = {
                "payment_intent": transaction_id,
                "metadata": {"order_id": order_id}
            }
            
            if amount:
                refund_params["amount"] = int(amount * 100)
            
            if reason:
                refund_params["reason"] = reason
            
            refund = stripe.Refund.create(**refund_params)
            
            logger.info(f"Stripe 退款成功: {refund.id}")
            
            return PaymentResponse(
                success=True,
                order_id=order_id,
                provider=self.provider_name,
                transaction_id=refund.id,
                status=PaymentStatus.REFUNDED,
                paid_amount=refund.amount / 100 if refund.amount else 0,
            )
            
        except stripe.error.StripeError as e:
            logger.exception(f"Stripe 退款失败: {e}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=str(e)
            )
    
    async def verify_callback(self, payload: bytes, signature: str) -> CallbackResponse:
        """
        验证 Stripe Webhook 回调
        
        Args:
            payload: 请求体（原始字节）
            signature: Stripe-Signature 头
            
        Returns:
            CallbackResponse: 回调响应
        """
        logger.info("验证 Stripe Webhook 回调")
        
        try:
            # 验证 Webhook 签名
            event = stripe.Webhook.construct_event(
                payload, signature, self.webhook_secret
            )
            
            logger.info(f"Webhook 事件类型: {event['type']}")
            
            # 提取订单信息
            if event['type'] == 'payment_intent.succeeded':
                intent = event['data']['object']
                order_id = intent.get('metadata', {}).get('order_id')
                
                return CallbackResponse(
                    success=True,
                    order_id=order_id,
                    transaction_id=intent['id'],
                    paid_amount=intent['amount'] / 100,
                    status=PaymentStatus.SUCCESS,
                    raw_data=event
                )
            
            elif event['type'] == 'checkout.session.completed':
                session = event['data']['object']
                order_id = session.get('metadata', {}).get('order_id')
                
                return CallbackResponse(
                    success=True,
                    order_id=order_id,
                    transaction_id=session['id'],
                    paid_amount=session.get('amount_total', 0) / 100,
                    status=PaymentStatus.SUCCESS,
                    raw_data=event
                )
            
            else:
                # 其他事件类型
                logger.info(f"未处理的事件类型: {event['type']}")
                return CallbackResponse(
                    success=True,
                    order_id=None,
                    transaction_id=None,
                    status=PaymentStatus.PENDING,
                    raw_data=event
                )
                
        except ValueError as e:
            logger.error(f"Webhook payload 无效: {e}")
            return CallbackResponse(
                success=False,
                error_message="Invalid payload"
            )
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Webhook 签名验证失败: {e}")
            return CallbackResponse(
                success=False,
                error_message="Invalid signature"
            )
        except Exception as e:
            logger.exception(f"Webhook 处理失败: {e}")
            return CallbackResponse(
                success=False,
                error_message=str(e)
            )

