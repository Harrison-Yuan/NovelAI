"""
支付宝支付提供者实现
"""
import json
from typing import Any, Dict, Optional, Union
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.domain.AlipayTradeAppPayModel import AlipayTradeAppPayModel
from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel
from alipay.aop.api.domain.AlipayTradeRefundModel import AlipayTradeRefundModel
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
from alipay.aop.api.request.AlipayTradeAppPayRequest import AlipayTradeAppPayRequest
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
from alipay.aop.api.request.AlipayTradeRefundRequest import AlipayTradeRefundRequest

from app.payment.base import PaymentProvider, PaymentResponse, CallbackResponse, PaymentStatus
from app.core.settings import AppSettings, ALIPAY_APP_ID, ALIPAY_APP_PRIVATE_KEY, ALIPAY_ALIPAY_PUBLIC_KEY, ALIPAY_SANDBOX, ALIPAY_NOTIFY_URL, ALIPAY_RETURN_URL
from app.core.logging_config import get_logger

logger = get_logger(__name__)

class AlipayProvider(PaymentProvider):
    """支付宝支付提供者"""
    
    def __init__(self, settings: AppSettings = None):
        """
        初始化支付宝支付提供者
        
        Args:
            settings: 应用配置（可选，默认从全局配置加载）
        """
        self.settings = settings
        
        # 验证配置
        self._validate_config()
        
        # 初始化支付宝客户端
        self.client = None
        if ALIPAY_APP_ID and ALIPAY_APP_PRIVATE_KEY and ALIPAY_ALIPAY_PUBLIC_KEY:
            try:
                self.client = DefaultAlipayClient(
                    serverUrl="https://openapi.alipaydev.com/gateway.do" if ALIPAY_SANDBOX else "https://openapi.alipay.com/gateway.do",
                    appId=ALIPAY_APP_ID,
                    alipayPublicKey=ALIPAY_ALIPAY_PUBLIC_KEY,
                    privateKey=ALIPAY_APP_PRIVATE_KEY,
                    signType="RSA2",
                    charset="utf-8"
                )
                logger.info("支付宝客户端初始化成功")
            except Exception as e:
                logger.exception(f"初始化支付宝客户端失败: {e}")
        else:
            logger.warning("支付宝配置不完整，无法初始化客户端")
    
    def _validate_config(self) -> None:
        """验证支付宝配置"""
        missing = []
        if not ALIPAY_APP_ID:
            missing.append("ALIPAY_APP_ID")
        if not ALIPAY_APP_PRIVATE_KEY:
            missing.append("ALIPAY_APP_PRIVATE_KEY")
        if not ALIPAY_ALIPAY_PUBLIC_KEY:
            missing.append("ALIPAY_ALIPAY_PUBLIC_KEY")
        
        if missing:
            logger.warning(f"支付宝配置缺失: {', '.join(missing)}")
        else:
            logger.info("支付宝配置验证通过")
    
    @property
    def provider_name(self) -> str:
        """获取支付提供者名称"""
        return "alipay"
    
    async def create_payment(self, 
                      order_id: str, 
                      amount: float, 
                      description: str,
                      notify_url: str,
                      return_url: str,
                      **kwargs) -> PaymentResponse:
        """
        创建支付宝支付
        
        Args:
            order_id: 订单ID
            amount: 支付金额
            description: 订单描述
            notify_url: 支付通知URL
            return_url: 支付完成后跳转URL
            **kwargs: 其他支付宝特定参数
                payment_type: 支付类型，可选值有 "page"(电脑网站支付) 和 "app"(APP支付)，默认为"page"
        
        Returns:
            PaymentResponse: 支付响应
        """
        if not self.client:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="支付宝客户端未初始化"
            )
        
        try:
            # 获取支付类型，默认为电脑网站支付
            payment_type = kwargs.get("payment_type", "page")
            
            if payment_type == "page":
                # 电脑网站支付
                model = AlipayTradePagePayModel()
                model.out_trade_no = order_id
                model.total_amount = str(amount)
                model.subject = description
                model.product_code = "FAST_INSTANT_TRADE_PAY"
                
                request = AlipayTradePagePayRequest(notify_url=notify_url or ALIPAY_NOTIFY_URL)
                request.set_return_url(return_url or ALIPAY_RETURN_URL)
                request.set_biz_model(model)
                
                response = self.client.page_execute(request, http_method="GET")
                
                return PaymentResponse(
                    success=True,
                    payment_url=response,
                    order_id=order_id,
                    provider=self.provider_name,
                    status=PaymentStatus.PENDING
                )
            
            elif payment_type == "app":
                # APP支付
                model = AlipayTradeAppPayModel()
                model.out_trade_no = order_id
                model.total_amount = str(amount)
                model.subject = description
                model.product_code = "QUICK_MSECURITY_PAY"
                
                request = AlipayTradeAppPayRequest(notify_url=notify_url or ALIPAY_NOTIFY_URL)
                request.set_biz_model(model)
                
                response = self.client.sdk_execute(request)
                
                return PaymentResponse(
                    success=True,
                    payment_url=response,  # 对于APP支付，这里返回的是一个订单字符串，需要在APP中调用
                    order_id=order_id,
                    provider=self.provider_name,
                    status=PaymentStatus.PENDING
                )
            
            else:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message=f"不支持的支付类型: {payment_type}"
                )
                
        except Exception as e:
            logger.exception(f"创建支付宝支付失败: {str(e)}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"创建支付失败: {str(e)}"
            )
    
    def _verify_alipay_signature(self, data: Dict[str, Any]) -> bool:
        """
        验证支付宝签名
        
        Args:
            data: 回调数据
            
        Returns:
            bool: 签名是否有效
        """
        if not self.client:
            logger.warning("支付宝客户端未初始化，无法验证签名")
            return False
        
        try:
            # 提取签名
            sign = data.get("sign")
            if not sign:
                logger.warning("回调数据中缺少签名")
                return False
            
            # 移除sign和sign_type参数
            verify_data = {k: v for k, v in data.items() if k not in ["sign", "sign_type"]}
            
            # 使用支付宝SDK验证签名
            is_valid = self.client.verify(verify_data, sign)
            
            if not is_valid:
                logger.warning("支付宝签名验证失败")
            
            return is_valid
            
        except Exception as e:
            logger.exception(f"验证支付宝签名时发生错误: {e}")
            return False
    
    async def process_callback(self, data: Union[Dict[str, Any], str]) -> CallbackResponse:
        """
        处理支付宝回调
        
        Args:
            data: 回调数据，可能是字典或表单字符串
            
        Returns:
            CallbackResponse: 回调处理结果
        """
        try:
            # 确保data是字典类型
            callback_data = data if isinstance(data, dict) else dict(data)
            
            # ✅ 验证签名
            if not self._verify_alipay_signature(callback_data):
                logger.error("支付宝回调签名验证失败")
                return CallbackResponse(
                    success=False,
                    order_id=callback_data.get("out_trade_no", "unknown"),
                    status=PaymentStatus.FAILED,
                    error_message="签名验证失败"
                )
            
            order_id = callback_data.get("out_trade_no")
            trade_status = callback_data.get("trade_status")
            trade_no = callback_data.get("trade_no")
            total_amount = callback_data.get("total_amount")
            
            # 转换支付状态
            status = PaymentStatus.PENDING
            if trade_status == "TRADE_SUCCESS":
                status = PaymentStatus.SUCCESS
            elif trade_status == "TRADE_CLOSED":
                status = PaymentStatus.CANCELLED
            elif trade_status == "TRADE_FINISHED":
                status = PaymentStatus.SUCCESS
            
            logger.info(f"支付宝回调处理成功: order_id={order_id}, status={status.value}")
            
            return CallbackResponse(
                success=True,
                order_id=order_id,
                transaction_id=trade_no,
                status=status,
                amount=float(total_amount) if total_amount else None,
                raw_data=callback_data
            )
            
        except Exception as e:
            logger.exception(f"处理支付宝回调失败: {e}")
            return CallbackResponse(
                success=False,
                order_id=callback_data.get("out_trade_no", "unknown") if isinstance(data, dict) or hasattr(data, 'get') else "unknown",
                status=PaymentStatus.FAILED,
                error_message=f"处理回调失败: {str(e)}"
            )
    
    async def query_order(self, order_id: str, **kwargs) -> PaymentResponse:
        """
        查询支付宝订单状态
        
        Args:
            order_id: 订单ID
            **kwargs: 其他特定参数
            
        Returns:
            PaymentResponse: 支付响应
        """
        if not self.client:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="支付宝客户端未初始化"
            )
            
        try:
            model = AlipayTradeQueryModel()
            model.out_trade_no = order_id
            
            request = AlipayTradeQueryRequest()
            request.set_biz_model(model)
            
            response = self.client.execute(request)
            response_dict = json.loads(response)
            
            response_node = response_dict.get("alipay_trade_query_response")
            
            if not response_node:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message="查询订单失败: 响应数据格式错误"
                )
            
            code = response_node.get("code")
            if code != "10000":
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message=f"查询订单失败: {response_node.get('msg')} - {response_node.get('sub_msg')}",
                    raw_response=response_dict
                )
            
            # 获取订单状态
            trade_status = response_node.get("trade_status")
            
            # 转换为统一状态
            status = PaymentStatus.PENDING
            if trade_status == "TRADE_SUCCESS":
                status = PaymentStatus.SUCCESS
            elif trade_status == "TRADE_CLOSED":
                status = PaymentStatus.CANCELLED
            elif trade_status == "TRADE_FINISHED":
                status = PaymentStatus.SUCCESS
            
            return PaymentResponse(
                success=True,
                order_id=order_id,
                provider=self.provider_name,
                status=status,
                raw_response=response_dict
            )
            
        except Exception as e:
            logger.exception(f"查询支付宝订单失败: {str(e)}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"查询订单失败: {str(e)}"
            )
    
    async def refund(self, 
               order_id: str, 
               amount: Optional[float] = None, 
               reason: Optional[str] = None,
               **kwargs) -> PaymentResponse:
        """
        支付宝退款
        
        Args:
            order_id: 订单ID
            amount: 退款金额，默认为全额退款
            reason: 退款原因
            **kwargs: 其他特定参数
                refund_id: 退款请求号，默认使用订单ID
            
        Returns:
            PaymentResponse: 退款响应
        """
        if not self.client:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="支付宝客户端未初始化"
            )
            
        try:
            # 首先查询订单以获取订单金额（如果未指定退款金额）
            if amount is None:
                query_response = await self.query_order(order_id)
                if not query_response.success:
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message=f"退款失败，无法获取订单信息: {query_response.error_message}"
                    )
                    
                response_dict = query_response.raw_response
                response_node = response_dict.get("alipay_trade_query_response")
                amount = float(response_node.get("total_amount", 0))
            
            # 创建退款请求
            model = AlipayTradeRefundModel()
            model.out_trade_no = order_id
            model.refund_amount = str(amount)
            model.out_request_no = kwargs.get("refund_id", order_id)
            if reason:
                model.refund_reason = reason
            
            request = AlipayTradeRefundRequest()
            request.set_biz_model(model)
            
            response = self.client.execute(request)
            response_dict = json.loads(response)
            
            response_node = response_dict.get("alipay_trade_refund_response")
            
            if not response_node:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message="退款失败: 响应数据格式错误",
                    raw_response=response_dict
                )
            
            code = response_node.get("code")
            if code != "10000":
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message=f"退款失败: {response_node.get('msg')} - {response_node.get('sub_msg')}",
                    raw_response=response_dict
                )
            
            # 退款成功
            return PaymentResponse(
                success=True,
                order_id=order_id,
                provider=self.provider_name,
                status=PaymentStatus.REFUNDED,
                raw_response=response_dict
            )
            
        except Exception as e:
            logger.exception(f"支付宝退款失败: {str(e)}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"退款失败: {str(e)}"
            )