import uuid
import json
import datetime
from typing import Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel

from wechatpay.sign import WeChatSigner
from wechatpay.crypto.rsa import RSASigner
from wechatpay.api.payments import jsapi
from wechatpay.api.payments.h5 import H5PayRequest, H5PayResponse

from app import models
from app.config import get_settings
from app.schemas import payment as payment_schemas


class PaymentService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self._setup_clients()

    def _setup_clients(self):
        # Alipay client setup
        self.alipay_client = None
        if self.settings.ALIPAY_APP_ID and self.settings.ALIPAY_APP_PRIVATE_KEY and self.settings.ALIPAY_ALIPAY_PUBLIC_KEY:
            self.alipay_client = DefaultAlipayClient(
                serverUrl="https://openapi.alipay.com/gateway.do" if not self.settings.ALIPAY_SANDBOX else "https://openapi.alipaydev.com/gateway.do",
                appId=self.settings.ALIPAY_APP_ID,
                alipayPublicKey=self.settings.ALIPAY_ALIPAY_PUBLIC_KEY,
                privateKey=self.settings.ALIPAY_APP_PRIVATE_KEY,
                signType="RSA2",
                charset="utf-8"
            )

        # WeChat Pay client setup
        self.wechat_signer = None
        if (self.settings.WECHAT_APP_ID and self.settings.WECHAT_MCH_ID and
                self.settings.WECHAT_MCH_PRIVATE_KEY and self.settings.WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER):
            self.wechat_signer = RSASigner(
                self.settings.WECHAT_MCH_PRIVATE_KEY,
                self.settings.WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER
            )

    def _generate_order_id(self) -> str:
        """Generate a unique order ID."""
        return f"AINovel_{uuid.uuid4().hex[:16]}_{int(datetime.now().timestamp())}"

    def _calculate_subscription_end_date(self, billing_cycle: payment_schemas.BillingCycle) -> datetime:
        """Calculate subscription end date based on billing cycle."""
        now = datetime.now()
        if billing_cycle == payment_schemas.BillingCycle.YEARLY:
            return now + timedelta(days=365)
        return now + timedelta(days=30)  # Monthly by default

    def _get_plan_amount(self, plan: payment_schemas.SubscriptionPlan, billing_cycle: payment_schemas.BillingCycle) -> float:
        """Get the amount to charge based on plan and billing cycle."""
        if plan == payment_schemas.SubscriptionPlan.FREE:
            return 0
        
        plan_key = plan.value
        cycle_key = billing_cycle.value
        
        return self.settings.PLAN_PRICES.get(plan_key, {}).get(cycle_key, 0)

    async def create_payment(self, user_id: int, payment_data: payment_schemas.PaymentCreate) -> Dict[str, Any]:
        """Create a new payment and return payment URL."""
        # Calculate amount based on plan and billing cycle if not provided
        amount = payment_data.amount
        if amount == 0:
            amount = self._get_plan_amount(payment_data.plan, payment_data.billing_cycle)
            
        # Generate order ID
        order_id = self._generate_order_id()
        
        # Create payment record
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
        
        # Generate payment URL based on payment method
        payment_url = ""
        if payment_data.payment_method == payment_schemas.PaymentMethod.ALIPAY:
            payment_url = self._create_alipay_payment(payment.order_id, amount, payment_data.return_url)
        elif payment_data.payment_method == payment_schemas.PaymentMethod.WECHAT:
            payment_url = self._create_wechat_payment(payment.order_id, amount, payment_data.return_url)
        
        # Create subscription (will be activated after payment)
        subscription_end_date = self._calculate_subscription_end_date(payment_data.billing_cycle)
        subscription = models.Subscription(
            user_id=user_id,
            plan=models.SubscriptionPlan(payment_data.plan.value),
            billing_cycle=models.BillingCycle(payment_data.billing_cycle.value),
            is_active=False,  # Will be set to True after payment confirmation
            end_date=subscription_end_date
        )
        
        self.db.add(subscription)
        self.db.commit()
        
        return {
            "id": payment.id,
            "payment_method": payment_data.payment_method,
            "amount": payment.amount,
            "order_id": payment.order_id,
            "status": models.PaymentStatus(payment.status.value),
            "created_at": payment.created_at,
            "payment_url": payment_url
        }

    def _create_alipay_payment(self, order_id: str, amount: float, return_url: str) -> str:
        """Create Alipay payment and return payment URL."""
        if not self.alipay_client:
            raise ValueError("Alipay client not configured")
        
        model = AlipayTradePagePayModel()
        model.out_trade_no = order_id
        model.total_amount = str(amount)
        model.subject = f"AINovel Subscription"
        model.product_code = "FAST_INSTANT_TRADE_PAY"
        
        request = AlipayTradePagePayRequest(notify_url=self.settings.ALIPAY_NOTIFY_URL)
        request.set_return_url(return_url or self.settings.ALIPAY_RETURN_URL)
        request.set_biz_model(model)
        
        response = self.alipay_client.page_execute(request, http_method="GET")
        return response

    def _create_wechat_payment(self, order_id: str, amount: float, return_url: str) -> str:
        """Create WeChat payment and return payment URL."""
        if not self.wechat_signer:
            raise ValueError("WeChat Pay client not configured")
        
        # The actual amount for WeChat Pay should be in cents (integer)
        amount_in_cents = int(amount * 100)
        
        # Create a H5 payment for WeChat
        request = H5PayRequest()
        request.mchid = self.settings.WECHAT_MCH_ID
        request.out_trade_no = order_id
        request.appid = self.settings.WECHAT_APP_ID
        request.description = "AINovel Subscription"
        request.notify_url = self.settings.WECHAT_NOTIFY_URL
        request.amount = {"total": amount_in_cents, "currency": "CNY"}
        request.scene_info = {
            "payer_client_ip": "127.0.0.1",  # This should be the actual client IP
            "h5_info": {
                "type": "Wap"
            }
        }
        
        # Send the request
        try:
            resp = jsapi.create_order(
                mchid=self.settings.WECHAT_MCH_ID,
                out_trade_no=order_id,
                appid=self.settings.WECHAT_APP_ID,
                description="AINovel Subscription",
                notify_url=self.settings.WECHAT_NOTIFY_URL,
                amount={"total": amount_in_cents, "currency": "CNY"},
                payer={"openid": "OPENID"}  # Replace with actual OpenID
            )
            return resp.get("h5_url", "")
        except Exception as e:
            print(f"WeChat Pay error: {e}")
            return ""

    async def handle_alipay_callback(self, callback_data: Dict[str, Any]) -> bool:
        """Handle Alipay payment callback."""
        order_id = callback_data.get("out_trade_no")
        trade_status = callback_data.get("trade_status")
        
        # Verify the signature if needed
        # ...
        
        payment = self.db.query(models.Payment).filter(models.Payment.order_id == order_id).first()
        if not payment:
            return False
        
        if trade_status == "TRADE_SUCCESS":
            payment.status = models.PaymentStatus.SUCCESS
            payment.transaction_id = callback_data.get("trade_no")
            payment.callback_data = callback_data
            
            # Update subscription status
            self._activate_subscription(payment.user_id)
            
            self.db.commit()
            return True
            
        elif trade_status == "TRADE_CLOSED":
            payment.status = models.PaymentStatus.CANCELLED
            payment.callback_data = callback_data
            self.db.commit()
            return True
            
        return False

    async def handle_wechat_callback(self, callback_data: Dict[str, Any]) -> bool:
        """Handle WeChat payment callback."""
        # Parse the callback data
        order_id = callback_data.get("out_trade_no")
        trade_state = callback_data.get("trade_state")
        
        # Verify the signature if needed
        # ...
        
        payment = self.db.query(models.Payment).filter(models.Payment.order_id == order_id).first()
        if not payment:
            return False
        
        if trade_state == "SUCCESS":
            payment.status = models.PaymentStatus.SUCCESS
            payment.transaction_id = callback_data.get("transaction_id")
            payment.callback_data = callback_data
            
            # Update subscription status
            self._activate_subscription(payment.user_id)
            
            self.db.commit()
            return True
            
        elif trade_state in ["CLOSED", "REVOKED"]:
            payment.status = models.PaymentStatus.CANCELLED
            payment.callback_data = callback_data
            self.db.commit()
            return True
            
        return False

    def query_payment_status(self, order_id: str) -> Optional[payment_schemas.PaymentStatusResponse]:
        """Query payment status from database and payment provider if needed."""
        payment = self.db.query(models.Payment).filter(models.Payment.order_id == order_id).first()
        if not payment:
            return None
            
        # For pending payments, query the status from the payment provider
        if payment.status == models.PaymentStatus.PENDING:
            updated_status = None
            
            if payment.payment_method == models.PaymentMethod.ALIPAY:
                updated_status = self._query_alipay_status(order_id)
            elif payment.payment_method == models.PaymentMethod.WECHAT:
                updated_status = self._query_wechat_status(order_id)
                
            # Update payment status if changed
            if updated_status and updated_status != payment.status:
                payment.status = updated_status
                self.db.commit()
                
                # Activate subscription if payment is successful
                if updated_status == models.PaymentStatus.SUCCESS:
                    self._activate_subscription(payment.user_id)
        
        return payment_schemas.PaymentStatusResponse(
            order_id=payment.order_id,
            status=payment_schemas.PaymentStatus(payment.status.value),
            transaction_id=payment.transaction_id
        )
        
    def _query_alipay_status(self, order_id: str) -> Optional[models.PaymentStatus]:
        """Query Alipay payment status."""
        if not self.alipay_client:
            return None
            
        model = AlipayTradeQueryModel()
        model.out_trade_no = order_id
        
        request = AlipayTradeQueryRequest()
        request.set_biz_model(model)
        
        try:
            response = self.alipay_client.execute(request)
            response_dict = json.loads(response)
            trade_status = response_dict.get("alipay_trade_query_response", {}).get("trade_status")
            
            if trade_status == "TRADE_SUCCESS":
                return models.PaymentStatus.SUCCESS
            elif trade_status == "TRADE_CLOSED":
                return models.PaymentStatus.CANCELLED
            elif trade_status == "WAIT_BUYER_PAY":
                return models.PaymentStatus.PENDING
            
        except Exception as e:
            print(f"Alipay query error: {e}")
            
        return None
        
    def _query_wechat_status(self, order_id: str) -> Optional[models.PaymentStatus]:
        """Query WeChat payment status."""
        if not self.wechat_signer:
            return None
            
        try:
            resp = jsapi.query_order_by_out_trade_no(
                out_trade_no=order_id,
                mchid=self.settings.WECHAT_MCH_ID
            )
            
            trade_state = resp.get("trade_state")
            
            if trade_state == "SUCCESS":
                return models.PaymentStatus.SUCCESS
            elif trade_state in ["CLOSED", "REVOKED"]:
                return models.PaymentStatus.CANCELLED
            elif trade_state in ["NOTPAY", "USERPAYING"]:
                return models.PaymentStatus.PENDING
            
        except Exception as e:
            print(f"WeChat Pay query error: {e}")
            
        return None
        
    def _activate_subscription(self, user_id: int) -> None:
        """Activate user subscription after successful payment."""
        # Find the latest inactive subscription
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
            # Deactivate any existing active subscription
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
            
            # Activate the new subscription
            subscription.is_active = True
            self.db.commit() 