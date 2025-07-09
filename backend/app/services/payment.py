import uuid
import json
import datetime
import traceback
from typing import Dict, Any, Optional, Tuple, cast
from sqlalchemy.orm import Session
from datetime import datetime, timedelta

from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel
from alipay.aop.api.AlipayApiException import AlipayApiException

# 尝试导入微信支付客户端
try:
    from wechatpaypy.client import Client as WeChatPayClient
    from wechatpaypy.exceptions import WechatPayException
except ImportError:
    # 如果wechatpaypy不可用，使用模拟类
    class WeChatPayClient:
        def __init__(self, *args, **kwargs):
            pass
    
    class WechatPayException(Exception):
        pass

from app import models
from app.core.settings import get_settings
from app.schemas import payment as payment_schemas
from app.payment.errors import (
    PaymentError, PaymentErrorType, AlipayConfigError, WechatPayConfigError,
    parse_alipay_error, parse_wechat_error
)


class PaymentService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self._setup_clients()

    def _setup_clients(self):
        """初始化支付宝和微信支付客户端，并捕获配置错误"""
        # Alipay client setup
        self.alipay_client = None
        try:
            if self.settings.ALIPAY_APP_ID and self.settings.ALIPAY_APP_PRIVATE_KEY and self.settings.ALIPAY_ALIPAY_PUBLIC_KEY:
                self.alipay_client = DefaultAlipayClient(
                    serverUrl="https://openapi.alipay.com/gateway.do" if not self.settings.ALIPAY_SANDBOX else "https://openapi.alipaydev.com/gateway.do",
                    appId=self.settings.ALIPAY_APP_ID,
                    alipayPublicKey=self.settings.ALIPAY_ALIPAY_PUBLIC_KEY,
                    privateKey=self.settings.ALIPAY_APP_PRIVATE_KEY,
                    signType="RSA2",
                    charset="utf-8"
                )
        except Exception as e:
            # 记录配置错误，但不阻止服务启动
            print(f"初始化支付宝客户端失败: {e}")
            traceback.print_exc()

        # WeChat Pay client setup
        self.wechat_pay_client = None
        try:
            if (self.settings.WECHAT_APP_ID and self.settings.WECHAT_MCH_ID and
                    self.settings.WECHAT_MCH_PRIVATE_KEY and self.settings.WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER):
                self.wechat_pay_client = WeChatPayClient(
                    app_id=self.settings.WECHAT_APP_ID,
                    mch_id=self.settings.WECHAT_MCH_ID,
                    mch_private_key=self.settings.WECHAT_MCH_PRIVATE_KEY,
                    mch_cert_serial_no=self.settings.WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER,
                    api_v3_key=self.settings.WECHAT_API_V3_KEY,
                    timeout=30
                )
        except Exception as e:
            # 记录配置错误，但不阻止服务启动
            print(f"初始化微信支付客户端失败: {e}")
            traceback.print_exc()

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
        """创建支付宝支付并返回支付URL。包含详细的错误处理"""
        if not self.alipay_client:
            raise AlipayConfigError(
                "支付宝客户端未配置", 
                error_code="CLIENT_NOT_CONFIGURED",
                details={
                    "missing_configs": [
                        k for k, v in {
                            "ALIPAY_APP_ID": self.settings.ALIPAY_APP_ID,
                            "ALIPAY_APP_PRIVATE_KEY": bool(self.settings.ALIPAY_APP_PRIVATE_KEY),
                            "ALIPAY_ALIPAY_PUBLIC_KEY": bool(self.settings.ALIPAY_ALIPAY_PUBLIC_KEY)
                        }.items() if not v
                    ]
                }
            )
        
        try:
            # 构建支付宝交易模型
            model = AlipayTradePagePayModel()
            model.out_trade_no = order_id
            model.total_amount = str(amount)
            model.subject = f"AINovel 会员订阅"
            model.product_code = "FAST_INSTANT_TRADE_PAY"
            
            # 创建请求对象
            request = AlipayTradePagePayRequest(notify_url=self.settings.ALIPAY_NOTIFY_URL)
            request.set_return_url(return_url or self.settings.ALIPAY_RETURN_URL)
            request.set_biz_model(model)
            
            # 执行请求
            response = self.alipay_client.page_execute(request, http_method="GET")
            return response
            
        except AlipayApiException as e:
            # 解析支付宝API异常
            error_data = {
                "code": e.code,
                "msg": e.msg,
                "sub_code": e.sub_code,
                "sub_msg": e.sub_msg
            }
            payment_error = parse_alipay_error(error_data)
            print(f"支付宝创建支付错误: {payment_error.message}")
            raise payment_error
            
        except Exception as e:
            # 处理其他未知异常
            print(f"支付宝支付创建未知错误: {str(e)}")
            traceback.print_exc()
            raise PaymentError(
                error_type=PaymentErrorType.SYSTEM_ERROR,
                message=f"创建支付宝支付时发生未知错误: {str(e)}",
                provider="alipay"
            )

    def _create_wechat_payment(self, order_id: str, amount: float, return_url: str) -> str:
        """创建微信支付并返回支付URL。包含详细的错误处理"""
        if not self.wechat_pay_client:
            raise WechatPayConfigError(
                "微信支付客户端未配置",
                error_code="CLIENT_NOT_CONFIGURED",
                details={
                    "missing_configs": [
                        k for k, v in {
                            "WECHAT_APP_ID": self.settings.WECHAT_APP_ID,
                            "WECHAT_MCH_ID": self.settings.WECHAT_MCH_ID,
                            "WECHAT_MCH_PRIVATE_KEY": bool(self.settings.WECHAT_MCH_PRIVATE_KEY),
                            "WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER": bool(self.settings.WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER),
                            "WECHAT_API_V3_KEY": bool(self.settings.WECHAT_API_V3_KEY)
                        }.items() if not v
                    ]
                }
            )
        
        # 微信支付金额需要转换为分(整数)
        amount_in_cents = int(amount * 100)
        
        # 创建H5支付
        try:
            # 构建H5支付参数
            h5_pay_params = {
                "out_trade_no": order_id,
                "description": "AINovel 会员订阅",
                "amount": {
                    "total": amount_in_cents,
                    "currency": "CNY"
                },
                "scene_info": {
                    "payer_client_ip": "127.0.0.1",  # 应当是实际客户端IP
                    "h5_info": {
                        "type": "Wap",
                        "app_name": "AINovel",
                        "app_url": self.settings.FRONTEND_URL
                    }
                },
                "notify_url": self.settings.WECHAT_NOTIFY_URL
            }
            
            # 调用H5下单API
            response = self.wechat_pay_client.create_h5_order(h5_pay_params)
            
            # 处理返回结果
            if isinstance(response, dict) and "h5_url" in response:
                return response["h5_url"]
            elif isinstance(response, dict) and "code" in response:
                # 返回了错误信息
                payment_error = parse_wechat_error(response)
                print(f"微信支付创建错误: {payment_error.message}")
                raise payment_error
            else:
                # 返回数据格式异常
                raise PaymentError(
                    error_type=PaymentErrorType.WECHAT_TRADE_ERROR,
                    message="微信支付返回数据格式异常",
                    provider="wechat",
                    details={"response": response}
                )
                
        except WechatPayException as e:
            # 处理微信支付SDK异常
            error_data = {
                "code": getattr(e, "code", "UNKNOWN"),
                "message": str(e)
            }
            payment_error = parse_wechat_error(error_data)
            print(f"微信支付SDK错误: {payment_error.message}")
            raise payment_error
            
        except PaymentError:
            # 直接抛出已转换的支付错误
            raise
            
        except Exception as e:
            # 处理其他未知异常
            print(f"微信支付创建未知错误: {str(e)}")
            traceback.print_exc()
            raise PaymentError(
                error_type=PaymentErrorType.SYSTEM_ERROR,
                message=f"创建微信支付时发生未知错误: {str(e)}",
                provider="wechat"
            )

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

    async def query_payment_status(self, order_id: str) -> Optional[payment_schemas.PaymentStatusResponse]:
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
        """查询支付宝支付状态，并处理可能的错误"""
        if not self.alipay_client:
            print("支付宝客户端未配置，无法查询支付状态")
            return None
            
        try:
            # 构建查询请求
            model = AlipayTradeQueryModel()
            model.out_trade_no = order_id
            
            request = AlipayTradeQueryRequest()
            request.set_biz_model(model)
            
            # 发送请求
            response = self.alipay_client.execute(request)
            response_dict = json.loads(response)
            
            # 获取响应结果
            response_key = "alipay_trade_query_response"
            if response_key in response_dict:
                result = response_dict[response_key]
                if "code" in result and result["code"] != "10000":
                    # 服务器返回错误
                    error = parse_alipay_error(result)
                    print(f"支付宝查询错误: {error.message}, 错误码: {error.error_code}")
                    if error.error_code == "TRADE_NOT_EXIST":
                        # 订单不存在可能是未支付
                        return models.PaymentStatus.PENDING
                    return None
                
                # 成功响应，获取交易状态
                trade_status = result.get("trade_status")
                
                if trade_status == "TRADE_SUCCESS" or trade_status == "TRADE_FINISHED":
                    return models.PaymentStatus.SUCCESS
                elif trade_status == "TRADE_CLOSED":
                    return models.PaymentStatus.CANCELLED
                elif trade_status == "WAIT_BUYER_PAY":
                    return models.PaymentStatus.PENDING
                else:
                    print(f"支付宝返回未知交易状态: {trade_status}")
            else:
                print(f"支付宝响应格式异常: {response_dict}")
            
        except AlipayApiException as e:
            # 处理支付宝SDK异常
            error_data = {
                "code": e.code,
                "msg": e.msg,
                "sub_code": e.sub_code,
                "sub_msg": e.sub_msg
            }
            payment_error = parse_alipay_error(error_data)
            print(f"支付宝查询SDK错误: {payment_error.message}")
            
        except Exception as e:
            # 处理其他未知异常
            print(f"支付宝查询未知错误: {str(e)}")
            traceback.print_exc()
            
        return None
        
    def _query_wechat_status(self, order_id: str) -> Optional[models.PaymentStatus]:
        """查询微信支付状态，并处理可能的错误"""
        if not self.wechat_pay_client:
            print("微信支付客户端未配置，无法查询支付状态")
            return None
            
        try:
            # 使用商户订单号查询订单状态
            resp = self.wechat_pay_client.query_order_by_out_trade_no(out_trade_no=order_id)
            
            # 判断响应是否包含错误
            if isinstance(resp, dict) and "code" in resp:
                # 服务器返回错误
                error = parse_wechat_error(resp)
                print(f"微信支付查询错误: {error.message}, 错误码: {error.error_code}")
                if error.error_code == "ORDERNOTEXIST" or error.error_code == "INVALID_REQUEST":
                    # 订单不存在可能是未支付
                    return models.PaymentStatus.PENDING
                return None
                
            # 获取订单状态
            trade_state = resp.get("trade_state")
            
            if trade_state == "SUCCESS":
                return models.PaymentStatus.SUCCESS
            elif trade_state in ["CLOSED", "REVOKED"]:
                return models.PaymentStatus.CANCELLED
            elif trade_state in ["NOTPAY", "USERPAYING"]:
                return models.PaymentStatus.PENDING
            else:
                print(f"微信支付返回未知交易状态: {trade_state}")
            
        except WechatPayException as e:
            # 处理微信支付SDK异常
            error_data = {
                "code": getattr(e, "code", "UNKNOWN"),
                "message": str(e)
            }
            payment_error = parse_wechat_error(error_data)
            print(f"微信支付查询SDK错误: {payment_error.message}")
            
            # 判断是否是订单不存在
            if payment_error.error_type == PaymentErrorType.WECHAT_ORDER_ERROR and \
               "not exist" in payment_error.message.lower():
                return models.PaymentStatus.PENDING
            
        except Exception as e:
            # 处理其他未知异常
            print(f"微信支付查询未知错误: {str(e)}")
            traceback.print_exc()
            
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