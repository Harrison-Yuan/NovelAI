"""
微信支付提供者实现
"""
import json
import traceback
from typing import Any, Dict, Optional, Union

from app.core.logging_config import get_logger

# 检查wechatpay库结构并正确导入
logger = get_logger(__name__)

# 模拟WeChatPay类，避免导入失败时应用崩溃
class WeChatPayMock:
    def __init__(self, *args, **kwargs):
        logger.warning("使用WeChatPay模拟类，微信支付功能不可用")
        
    async def pay(self, *args, **kwargs):
        raise NotImplementedError("WeChatPay模拟类不支持支付操作")

# 设置默认类
WeChatPay = WeChatPayMock

# 尝试导入真实的微信支付库
try:
    # 首先尝试导入 wechatpay
    try:
        from wechatpay import WeChatPay as WeChatPayV1
        # 检查是否有v3版本
        try:
            from wechatpay.v3 import WeChatPay
            logger.info("成功导入 wechatpay.v3.WeChatPay")
        except ImportError:
            # 使用v1版本
            WeChatPay = WeChatPayV1
            logger.info("成功导入 wechatpay.WeChatPay")
    except ImportError:
        try:
            # 尝试wechatpay-py库（包名是 wechatpaypy）
            from wechatpaypy import WeChatPay
            logger.info("成功导入 wechatpaypy.WeChatPay")
        except ImportError:
            # 最后尝试其他可能的导入方式
            import wechatpay
            WeChatPay = getattr(wechatpay, 'WeChatPay', WeChatPayMock)
            if WeChatPay == WeChatPayMock:
                logger.warning("微信支付库已安装但无法找到WeChatPay类，使用模拟模式")
            else:
                logger.info("成功从wechatpay模块导入WeChatPay")
except ImportError as e:
    logger.warning(f"导入wechatpay库失败: {e}")
    logger.info("微信支付功能将在模拟模式下运行")
    # 使用已经定义的模拟类

from app.payment.base import PaymentProvider, PaymentResponse, CallbackResponse, PaymentStatus
from app.core.settings import (
    AppSettings,
    WECHAT_APP_ID,
    WECHAT_MCH_ID,
    WECHAT_MCH_PRIVATE_KEY,
    WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER,
    WECHAT_API_V3_KEY,
    WECHAT_NOTIFY_URL,
    WECHAT_RETURN_URL,
    WECHAT_SANDBOX,
    WECHAT_DEBUG,
    FRONTEND_URL
)

class WeChatPayProvider(PaymentProvider):
    """微信支付提供者"""
    
    def __init__(self, settings: AppSettings = None):
        """
        初始化微信支付提供者
        
        Args:
            settings: 应用配置（可选，默认从全局配置加载）
        """
        self.settings = settings
        
        # 验证配置
        self._validate_config()
        
        # 初始化微信支付客户端
        self.client = None
        logger.info("开始初始化微信支付客户端")
        
        # 输出配置参数（隐藏敏感信息）
        logger.info(f"微信支付配置: APP_ID={WECHAT_APP_ID[:4] if WECHAT_APP_ID else '***'}*** MCH_ID={WECHAT_MCH_ID[:4] if WECHAT_MCH_ID else '***'}*** 私钥长度={len(WECHAT_MCH_PRIVATE_KEY) if WECHAT_MCH_PRIVATE_KEY else 0}")
        logger.info(f"微信支付环境: {'沙盒' if WECHAT_SANDBOX else '生产'}, 调试模式: {'开启' if WECHAT_DEBUG else '关闭'}")
        
        if (WECHAT_APP_ID and WECHAT_MCH_ID and
                WECHAT_MCH_PRIVATE_KEY and WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER):
            try:
                # 适配wechatpay库的初始化方式
                self.client = WeChatPay(
                    appid=WECHAT_APP_ID,
                    mchid=WECHAT_MCH_ID,
                    private_key=WECHAT_MCH_PRIVATE_KEY,
                    serial_no=WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER,
                    apiv3_key=WECHAT_API_V3_KEY,
                    # 可能的其他参数
                    notify_url=WECHAT_NOTIFY_URL,
                    cert_dir=None,  # 证书目录
                    # 如果支持沙盒模式
                    sandbox=WECHAT_SANDBOX if hasattr(WeChatPay, 'sandbox') else None
                )
                logger.info("微信支付客户端初始化成功")
            except Exception as e:
                logger.exception(f"初始化微信支付客户端失败: {e}")
        else:
            logger.warning("微信支付配置不完整，无法初始化客户端")
    
    def _validate_config(self) -> None:
        """验证微信支付配置"""
        missing = []
        if not WECHAT_APP_ID:
            missing.append("WECHAT_APP_ID")
        if not WECHAT_MCH_ID:
            missing.append("WECHAT_MCH_ID")
        if not WECHAT_MCH_PRIVATE_KEY:
            missing.append("WECHAT_MCH_PRIVATE_KEY")
        if not WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER:
            missing.append("WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER")
        if not WECHAT_API_V3_KEY:
            missing.append("WECHAT_API_V3_KEY")
        
        if missing:
            logger.warning(f"微信支付配置缺失: {', '.join(missing)}")
        else:
            logger.info("微信支付配置验证通过")
    
    @property
    def provider_name(self) -> str:
        """获取支付提供者名称"""
        return "wechatpay"
    
    async def create_payment(self, 
                      order_id: str, 
                      amount: float, 
                      description: str,
                      notify_url: str,
                      return_url: str,
                      **kwargs) -> PaymentResponse:
        """
        创建微信支付
        
        Args:
            order_id: 订单ID
            amount: 支付金额
            description: 订单描述
            notify_url: 支付通知URL
            return_url: 支付完成后跳转URL
            **kwargs: 其他微信支付特定参数
                payment_type: 支付类型，可选值有 "h5"(H5支付)、"jsapi"(JSAPI支付)、"native"(扫码支付)，默认为"h5"
                openid: 用户OpenID，JSAPI支付必需
                client_ip: 客户端IP地址，默认为127.0.0.1
                
        Returns:
            PaymentResponse: 支付响应
        """
        logger.info(f"开始创建微信支付订单: 订单ID={order_id}, 金额={amount}, 描述={description}")
        logger.info(f"支付类型: {kwargs.get('payment_type', 'h5')}, 通知URL: {notify_url or self.settings.WECHAT_NOTIFY_URL}, 回调URL: {return_url}")
        
        if not self.client:
            logger.error("微信支付客户端未初始化，无法创建支付")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="微信支付客户端未初始化"
            )
        
        try:
            # 获取支付类型，默认为H5支付
            payment_type = kwargs.get("payment_type", "h5")
            logger.info(f"使用支付类型: {payment_type}")
            
            # 将金额转换为分（整数）
            amount_in_cents = int(amount * 100)
            
            if payment_type == "h5":
                # H5支付
                h5_pay_params = {
                    "out_trade_no": order_id,
                    "description": description,
                    "amount": {
                        "total": amount_in_cents,
                        "currency": "CNY"
                    },
                    "scene_info": {
                        "payer_client_ip": kwargs.get("client_ip", "127.0.0.1"),
                        "h5_info": {
                            "type": "Wap",
                            "app_name": "AINovel",
                            "app_url": FRONTEND_URL
                        }
                    },
                    "notify_url": notify_url or WECHAT_NOTIFY_URL
                }
                
                logger.info(f"H5支付参数: {json.dumps(h5_pay_params, ensure_ascii=False)}")
                
                try:
                    logger.debug("调用微信支付API创建H5订单")
                    # 使用正确的wechatpay库API创建H5支付
                    response = await self.client.pay.h5_order(
                        description=description,
                        out_trade_no=order_id,
                        amount=amount_in_cents,
                        notify_url=notify_url or WECHAT_NOTIFY_URL,
                        client_ip=kwargs.get("client_ip", "127.0.0.1"),
                        app_name="AINovel",
                        app_url=FRONTEND_URL,
                    )
                    logger.info(f"微信支付API响应: {json.dumps(response, ensure_ascii=False) if isinstance(response, dict) else str(response)}")
                    
                    # wechatpay库的返回格式
                    h5_url = response.get("h5_url", "")
                    if h5_url:
                        logger.info(f"成功创建微信H5支付，支付URL: {h5_url[:30]}...")
                        return PaymentResponse(
                            success=True,
                            payment_url=h5_url,
                            order_id=order_id,
                            provider=self.provider_name,
                            status=PaymentStatus.PENDING,
                            raw_response=response
                        )
                    else:
                        logger.error(f"微信支付API返回数据中缺少h5_url: {response}")
                        return PaymentResponse(
                            success=False,
                            order_id=order_id,
                            provider=self.provider_name,
                            error_message="支付URL不存在",
                            raw_response=response
                        )
                except Exception as e:
                    logger.error(f"调用微信H5支付API失败: {str(e)}")
                    logger.error(traceback.format_exc())
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message=f"H5支付API错误: {str(e)}"
                    )
                
            elif payment_type == "jsapi":
                # JSAPI支付（小程序、公众号）
                openid = kwargs.get("openid")
                if not openid:
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message="JSAPI支付需要提供openid参数"
                    )
                
                try:
                    # 使用正确的wechatpay库API创建JSAPI支付
                    response = await self.client.pay.jsapi_order(
                        description=description,
                        out_trade_no=order_id,
                        amount=amount_in_cents,
                        notify_url=notify_url or WECHAT_NOTIFY_URL,
                        payer_openid=openid,
                    )
                    
                    # 对于JSAPI支付，需要返回预支付ID等信息给前端
                    prepay_id = response.get("prepay_id", "")
                    if prepay_id:
                        return PaymentResponse(
                            success=True,
                            order_id=order_id,
                            provider=self.provider_name,
                            status=PaymentStatus.PENDING,
                            raw_response=response
                        )
                    else:
                        return PaymentResponse(
                            success=False,
                            order_id=order_id,
                            provider=self.provider_name,
                            error_message="预支付ID不存在",
                            raw_response=response
                        )
                except Exception as e:
                    logger.error(f"调用微信JSAPI支付API失败: {str(e)}")
                    logger.error(traceback.format_exc())
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message=f"JSAPI支付API错误: {str(e)}"
                    )
                
            elif payment_type == "native":
                # 扫码支付
                try:
                    # 使用正确的wechatpay库API创建扫码支付
                    response = await self.client.pay.native_order(
                        description=description,
                        out_trade_no=order_id,
                        amount=amount_in_cents,
                        notify_url=notify_url or WECHAT_NOTIFY_URL,
                    )
                    
                    # 返回二维码链接
                    code_url = response.get("code_url", "")
                    if code_url:
                        return PaymentResponse(
                            success=True,
                            payment_url=code_url,
                            order_id=order_id,
                            provider=self.provider_name,
                            status=PaymentStatus.PENDING,
                            raw_response=response
                        )
                    else:
                        return PaymentResponse(
                            success=False,
                            order_id=order_id,
                            provider=self.provider_name,
                            error_message="二维码URL不存在",
                            raw_response=response
                        )
                except Exception as e:
                    logger.error(f"调用微信扫码支付API失败: {str(e)}")
                    logger.error(traceback.format_exc())
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message=f"扫码支付API错误: {str(e)}"
                    )
                
            else:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message=f"不支持的支付类型: {payment_type}"
                )
                
        except Exception as e:
            logger.exception(f"创建微信支付失败: {str(e)}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"创建支付失败: {str(e)}"
            )
    
    def _verify_wechat_signature(self, headers: Dict[str, str], body: str) -> bool:
        """
        验证微信支付签名
        
        Args:
            headers: 请求头（包含签名信息）
            body: 请求体原始字符串
            
        Returns:
            bool: 签名是否有效
        """
        if not self.client:
            logger.warning("微信支付客户端未初始化，无法验证签名")
            return False
        
        try:
            # 从请求头中提取签名相关信息
            timestamp = headers.get("Wechatpay-Timestamp")
            nonce = headers.get("Wechatpay-Nonce")
            signature = headers.get("Wechatpay-Signature")
            serial = headers.get("Wechatpay-Serial")
            
            if not all([timestamp, nonce, signature, serial]):
                logger.warning("微信支付回调请求头缺少必要的签名信息")
                return False
            
            # 使用微信支付SDK验证签名
            is_valid = self.client.verify_signature(
                timestamp=timestamp,
                nonce=nonce,
                body=body,
                signature=signature,
                serial=serial
            )
            
            if not is_valid:
                logger.warning("微信支付签名验证失败")
            
            return is_valid
            
        except Exception as e:
            logger.exception(f"验证微信支付签名时发生错误: {e}")
            return False
    
    async def process_callback(
        self, 
        data: Union[Dict[str, Any], str],
        headers: Optional[Dict[str, str]] = None
    ) -> CallbackResponse:
        """
        处理微信支付回调
        
        Args:
            data: 回调数据，可能是字典或JSON字符串
            headers: 请求头（用于签名验证）
            
        Returns:
            CallbackResponse: 回调处理结果
        """
        try:
            # 确保data是字典类型
            callback_data = data if isinstance(data, dict) else json.loads(data) if isinstance(data, str) else {}
            
            # ✅ 验证签名
            if headers:
                body_str = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
                if not self._verify_wechat_signature(headers, body_str):
                    logger.error("微信支付回调签名验证失败")
                    return CallbackResponse(
                        success=False,
                        order_id="unknown",
                        status=PaymentStatus.FAILED,
                        error_message="签名验证失败"
                    )
            else:
                logger.warning("未提供请求头，跳过签名验证（不推荐）")
            
            # 解析回调数据
            resource = callback_data.get("resource", {})
            ciphertext = resource.get("ciphertext", "")
            nonce = resource.get("nonce", "")
            associated_data = resource.get("associated_data", "")
            
            # 解密回调数据
            decrypted_data = {}
            if self.client and ciphertext:
                try:
                    decrypted_data = self.client.decrypt_callback(
                        ciphertext, nonce, associated_data
                    )
                except Exception as e:
                    logger.error(f"解密微信支付回调数据失败: {e}")
                    return CallbackResponse(
                        success=False,
                        order_id="unknown",
                        status=PaymentStatus.FAILED,
                        error_message="数据解密失败"
                    )
            else:
                # 如果没有加密数据，使用原始数据
                decrypted_data = callback_data
            
            # 获取交易状态
            trade_state = decrypted_data.get("trade_state", "")
            transaction_id = decrypted_data.get("transaction_id", "")
            out_trade_no = decrypted_data.get("out_trade_no", "")
            amount_info = decrypted_data.get("amount", {})
            total = amount_info.get("total", 0)
            
            # 转换为统一状态
            status = PaymentStatus.PENDING
            if trade_state == "SUCCESS":
                status = PaymentStatus.SUCCESS
            elif trade_state in ["CLOSED", "REVOKED"]:
                status = PaymentStatus.CANCELLED
            elif trade_state == "REFUND":
                status = PaymentStatus.REFUNDED
            
            logger.info(f"微信支付回调处理成功: order_id={out_trade_no}, status={status.value}")
            
            return CallbackResponse(
                success=True,
                order_id=out_trade_no,
                transaction_id=transaction_id,
                status=status,
                amount=total / 100 if total else None,  # 转换为元
                raw_data=decrypted_data
            )
            
        except Exception as e:
            logger.exception(f"处理微信支付回调失败: {e}")
            return CallbackResponse(
                success=False,
                order_id="unknown",
                status=PaymentStatus.FAILED,
                error_message=f"处理回调失败: {str(e)}"
            )
    
    async def query_order(self, order_id: str, **kwargs) -> PaymentResponse:
        """
        查询微信支付订单状态
        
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
                error_message="微信支付客户端未初始化"
            )
            
        try:
            # 查询订单
            response = await self.client.query_order_by_out_trade_no(out_trade_no=order_id)
            
            if not response:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message="查询订单失败: 响应为空"
                )
            
            # 获取交易状态
            trade_state = response.get("trade_state", "")
            
            # 转换为统一状态
            status = PaymentStatus.PENDING
            if trade_state == "SUCCESS":
                status = PaymentStatus.SUCCESS
            elif trade_state in ["CLOSED", "REVOKED"]:
                status = PaymentStatus.CANCELLED
            elif trade_state == "REFUND":
                status = PaymentStatus.REFUNDED
            
            return PaymentResponse(
                success=True,
                order_id=order_id,
                provider=self.provider_name,
                status=status,
                raw_response=response
            )
            
        except Exception as e:
            logger.exception(f"查询微信支付订单失败: {str(e)}")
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
        微信支付退款
        
        Args:
            order_id: 订单ID
            amount: 退款金额，默认为全额退款
            reason: 退款原因
            **kwargs: 其他特定参数
                refund_id: 退款单号，默认生成新的
                total_amount: 原订单金额，如果提供了amount但没有total_amount，将查询订单获取
            
        Returns:
            PaymentResponse: 退款响应
        """
        if not self.client:
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message="微信支付客户端未初始化"
            )
            
        try:
            # 获取退款金额和原订单金额
            refund_amount = amount
            total_amount = kwargs.get("total_amount")
            
            # 如果未提供退款金额或原订单金额，查询订单获取
            if refund_amount is None or total_amount is None:
                query_response = await self.query_order(order_id)
                if not query_response.success:
                    return PaymentResponse(
                        success=False,
                        order_id=order_id,
                        provider=self.provider_name,
                        error_message=f"退款失败，无法获取订单信息: {query_response.error_message}"
                    )
                    
                response = query_response.raw_response
                amount_info = response.get("amount", {})
                
                if total_amount is None:
                    total_amount = amount_info.get("total", 0) / 100  # 转换为元
                
                if refund_amount is None:
                    refund_amount = total_amount
            
            # 退款金额转换为分
            refund_amount_cents = int(refund_amount * 100)
            total_amount_cents = int(total_amount * 100)
            
            # 生成退款单号
            refund_id = kwargs.get("refund_id", f"refund_{order_id}")
            
            # 创建退款请求
            refund_params = {
                "out_trade_no": order_id,
                "out_refund_no": refund_id,
                "amount": {
                    "refund": refund_amount_cents,
                    "total": total_amount_cents,
                    "currency": "CNY"
                }
            }
            
            if reason:
                refund_params["reason"] = reason
            
            response = await self.client.create_refund(refund_params)
            
            if not response:
                return PaymentResponse(
                    success=False,
                    order_id=order_id,
                    provider=self.provider_name,
                    error_message="退款失败: 响应为空"
                )
            
            # 获取退款状态
            refund_status = response.get("status", "")
            
            # 转换为统一状态
            status = PaymentStatus.PENDING
            if refund_status == "SUCCESS":
                status = PaymentStatus.REFUNDED
            elif refund_status == "CLOSED":
                status = PaymentStatus.CANCELLED
            
            return PaymentResponse(
                success=True,
                order_id=order_id,
                provider=self.provider_name,
                status=status,
                raw_response=response
            )
            
        except Exception as e:
            logger.exception(f"微信支付退款失败: {str(e)}")
            return PaymentResponse(
                success=False,
                order_id=order_id,
                provider=self.provider_name,
                error_message=f"退款失败: {str(e)}"
            )