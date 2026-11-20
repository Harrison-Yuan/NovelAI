"""
支付系统错误定义模块
包含支付宝和微信支付可能遇到的各种错误类型
"""
from enum import Enum
from typing import Dict, Any, Optional


class PaymentErrorType(str, Enum):
    """支付错误类型枚举"""
    # 通用错误
    CONFIG_ERROR = "config_error"  # 配置相关错误
    PARAM_ERROR = "param_error"  # 参数错误
    NETWORK_ERROR = "network_error"  # 网络连接错误
    AUTH_ERROR = "auth_error"  # 授权/认证错误
    SYSTEM_ERROR = "system_error"  # 平台系统错误
    SERVICE_ERROR = "service_error"  # 服务不可用

    # 支付宝特有错误
    ALIPAY_APPID_ERROR = "alipay_appid_error"  # APPID错误
    ALIPAY_SIGN_ERROR = "alipay_sign_error"  # 签名错误
    ALIPAY_FORMAT_ERROR = "alipay_format_error"  # 格式错误
    ALIPAY_NOTIFY_ERROR = "alipay_notify_error"  # 回调通知错误
    ALIPAY_TRADE_ERROR = "alipay_trade_error"  # 交易相关错误
    ALIPAY_ACCOUNT_ERROR = "alipay_account_error"  # 账户相关错误

    # 微信支付特有错误
    WECHAT_APPID_ERROR = "wechat_appid_error"  # APPID错误
    WECHAT_MCHID_ERROR = "wechat_mchid_error"  # 商户号错误
    WECHAT_SIGN_ERROR = "wechat_sign_error"  # 签名错误
    WECHAT_CERT_ERROR = "wechat_cert_error"  # 证书错误
    WECHAT_KEY_ERROR = "wechat_key_error"  # 密钥错误
    WECHAT_IP_ERROR = "wechat_ip_error"  # IP白名单错误
    WECHAT_NOTIFY_ERROR = "wechat_notify_error"  # 回调通知错误
    WECHAT_TRADE_ERROR = "wechat_trade_error"  # 交易相关错误
    WECHAT_ACCOUNT_ERROR = "wechat_account_error"  # 账户相关错误
    WECHAT_ORDER_ERROR = "wechat_order_error"  # 订单相关错误


class PaymentError(Exception):
    """
    支付系统统一错误类
    用于处理支付过程中的各种异常
    """
    def __init__(
        self, 
        error_type: PaymentErrorType, 
        message: str, 
        provider: str = "unknown",
        error_code: Optional[str] = None, 
        details: Optional[Dict[str, Any]] = None
    ):
        self.error_type = error_type
        self.message = message
        self.provider = provider  # 支付提供商: alipay/wechat/unknown
        self.error_code = error_code  # 原始错误码
        self.details = details or {}  # 附加错误详情
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式，用于API响应"""
        return {
            "error_type": self.error_type,
            "message": self.message,
            "provider": self.provider,
            "error_code": self.error_code,
            "details": self.details
        }


# 支付宝错误码映射
ALIPAY_ERROR_MAPPINGS = {
    # 系统级错误
    "20000": (PaymentErrorType.SYSTEM_ERROR, "服务不可用"),
    "20001": (PaymentErrorType.SYSTEM_ERROR, "授权权限不足"),
    "40001": (PaymentErrorType.ALIPAY_APPID_ERROR, "缺少必选参数"),
    "40002": (PaymentErrorType.PARAM_ERROR, "非法的参数"),
    "40004": (PaymentErrorType.ALIPAY_TRADE_ERROR, "业务处理失败"),
    "40006": (PaymentErrorType.ALIPAY_SIGN_ERROR, "权限不足"),
    
    # 应用级错误
    "ILLEGAL_ARGUMENT": (PaymentErrorType.PARAM_ERROR, "参数不合法"),
    "ILLEGAL_SIGN": (PaymentErrorType.ALIPAY_SIGN_ERROR, "签名错误"),
    "INVALID_APP_ID": (PaymentErrorType.ALIPAY_APPID_ERROR, "无效的APPID"),
    "INVALID_PARAMETER": (PaymentErrorType.PARAM_ERROR, "参数无效"),
    "INVALID_FORMAT": (PaymentErrorType.ALIPAY_FORMAT_ERROR, "无效的数据格式"),
    "SYSTEM_ERROR": (PaymentErrorType.SYSTEM_ERROR, "系统错误"),
    "INVALID_NOTIFY_ID": (PaymentErrorType.ALIPAY_NOTIFY_ERROR, "无效的通知ID"),
    "TRADE_NOT_EXIST": (PaymentErrorType.ALIPAY_TRADE_ERROR, "交易不存在"),
    "TRADE_STATUS_ERROR": (PaymentErrorType.ALIPAY_TRADE_ERROR, "交易状态不合法"),
    "ACQ.TRADE_HAS_SUCCESS": (PaymentErrorType.ALIPAY_TRADE_ERROR, "交易已被支付"),
    "ACQ.INVALID_PARAMETER": (PaymentErrorType.PARAM_ERROR, "参数无效"),
    "ACQ.SELLER_BALANCE_NOT_ENOUGH": (PaymentErrorType.ALIPAY_ACCOUNT_ERROR, "卖家余额不足"),
    "ACQ.TRADE_NOT_EXIST": (PaymentErrorType.ALIPAY_TRADE_ERROR, "交易不存在"),
    "ACQ.TRADE_STATUS_ERROR": (PaymentErrorType.ALIPAY_TRADE_ERROR, "交易状态错误"),
    "ACQ.SYSTEM_ERROR": (PaymentErrorType.SYSTEM_ERROR, "系统错误"),
    "ACQ.INVALID_AUTH_CODE": (PaymentErrorType.AUTH_ERROR, "无效的授权码"),
    "ACQ.AUTH_CODE_INVALID": (PaymentErrorType.AUTH_ERROR, "授权码无效"),
    "ACQ.USER_ACCOUNT_FREEZED": (PaymentErrorType.ALIPAY_ACCOUNT_ERROR, "用户账户被冻结"),
    "ACQ.USER_CANCELED": (PaymentErrorType.ALIPAY_TRADE_ERROR, "用户取消交易"),
}


# 微信支付错误码映射
WECHAT_ERROR_MAPPINGS = {
    # 通用错误
    "SYSTEMERROR": (PaymentErrorType.SYSTEM_ERROR, "系统错误"),
    "PARAM_ERROR": (PaymentErrorType.PARAM_ERROR, "参数错误"),
    "INVALID_REQUEST": (PaymentErrorType.PARAM_ERROR, "无效请求"),
    "NOAUTH": (PaymentErrorType.AUTH_ERROR, "商户无权限"),
    "SIGN_ERROR": (PaymentErrorType.WECHAT_SIGN_ERROR, "签名错误"),
    "LACK_PARAMS": (PaymentErrorType.PARAM_ERROR, "缺少参数"),
    "NOT_FOUND": (PaymentErrorType.WECHAT_ORDER_ERROR, "资源不存在"),
    "INVALID_REQUEST_TIME": (PaymentErrorType.PARAM_ERROR, "无效的请求时间"),
    
    # 配置相关错误
    "APPID_NOT_EXIST": (PaymentErrorType.WECHAT_APPID_ERROR, "APPID不存在"),
    "MCHID_NOT_EXIST": (PaymentErrorType.WECHAT_MCHID_ERROR, "商户号不存在"),
    "APPID_MCHID_NOT_MATCH": (PaymentErrorType.CONFIG_ERROR, "appid和mch_id不匹配"),
    "INVALID_TRANSACTIONID": (PaymentErrorType.WECHAT_ORDER_ERROR, "无效的微信订单号"),
    "INVALID_OUT_TRADE_NO": (PaymentErrorType.WECHAT_ORDER_ERROR, "无效的商户订单号"),
    "INVALID_REQUEST": (PaymentErrorType.PARAM_ERROR, "请求参数符合参数格式，但不符合业务规则"),
    "ORDERNOTEXIST": (PaymentErrorType.WECHAT_ORDER_ERROR, "订单不存在"),
    
    # 交易状态相关
    "ORDERPAID": (PaymentErrorType.WECHAT_TRADE_ERROR, "订单已支付"),
    "ORDERCLOSED": (PaymentErrorType.WECHAT_TRADE_ERROR, "订单已关闭"),
    "BANKERROR": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "银行系统异常"),
    "USERPAYING": (PaymentErrorType.WECHAT_TRADE_ERROR, "用户支付中，需要输入密码"),
    "AUTH_CODE_INVALID": (PaymentErrorType.AUTH_ERROR, "授权码检验错误"),
    "TRADE_SCENE_NOT_MATCH": (PaymentErrorType.WECHAT_TRADE_ERROR, "交易场景不匹配"),
    
    # 证书相关错误
    "CERT_ERROR": (PaymentErrorType.WECHAT_CERT_ERROR, "证书错误"),
    "CERTIFICATE_EXPIRED": (PaymentErrorType.WECHAT_CERT_ERROR, "证书已过期"),
    "CERTIFICATE_NOT_MATCH": (PaymentErrorType.WECHAT_CERT_ERROR, "证书与商户不匹配"),
    
    # 账户相关错误
    "ACCOUNT_ABNORMAL": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "账户异常"),
    "ACCOUNT_NOT_EXIST": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "账户不存在"),
    "RULELIMIT": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "交易规则限制"),
    "FREQUENCY_LIMITED": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "频率限制"),
    
    # 网络相关错误
    "INVALID_URL": (PaymentErrorType.WECHAT_NOTIFY_ERROR, "无效的通知URL"),
    "IP_NOT_ALLOWED": (PaymentErrorType.WECHAT_IP_ERROR, "IP地址不允许"),
    
    # V3接口特有错误
    "RESOURCE_ALREADY_EXISTS": (PaymentErrorType.WECHAT_ORDER_ERROR, "资源已存在"),
    "USER_ACCOUNT_ABNORMAL": (PaymentErrorType.WECHAT_ACCOUNT_ERROR, "用户账户异常"),
    "INVALID_REQUEST_TIME": (PaymentErrorType.PARAM_ERROR, "请求时间无效"),
    "SIGNATURE_ERROR": (PaymentErrorType.WECHAT_SIGN_ERROR, "签名错误"),
    "MEDIA_ERROR": (PaymentErrorType.PARAM_ERROR, "媒体文件错误"),
    "AMOUNT_LIMIT": (PaymentErrorType.WECHAT_TRADE_ERROR, "金额限制"),
}


def parse_alipay_error(response_data: Dict[str, Any]) -> PaymentError:
    """
    解析支付宝错误响应，转换为统一的PaymentError
    
    Args:
        response_data: 支付宝返回的原始错误数据
        
    Returns:
        格式化后的PaymentError对象
    """
    # 获取错误码
    sub_code = response_data.get("sub_code") or ""
    code = response_data.get("code") or ""
    
    # 获取错误信息
    sub_msg = response_data.get("sub_msg", "")
    msg = response_data.get("msg", "")
    
    # 优先使用子错误码(更详细)
    error_code = sub_code or code
    error_msg = sub_msg or msg
    
    # 查找映射的错误类型，如果没找到则使用默认值
    if error_code in ALIPAY_ERROR_MAPPINGS:
        error_type, default_msg = ALIPAY_ERROR_MAPPINGS[error_code]
    else:
        # 根据错误码前缀判断错误类型
        if error_code.startswith("ACQ."):
            error_type = PaymentErrorType.ALIPAY_TRADE_ERROR
        elif error_code.startswith("SYSTEM"):
            error_type = PaymentErrorType.SYSTEM_ERROR
        elif error_code.startswith("ILLEGAL_") or error_code.startswith("INVALID_"):
            error_type = PaymentErrorType.PARAM_ERROR
        else:
            error_type = PaymentErrorType.SERVICE_ERROR
        
        default_msg = "支付宝未知错误"
    
    return PaymentError(
        error_type=error_type,
        message=error_msg or default_msg,
        provider="alipay",
        error_code=error_code,
        details={
            "code": code,
            "msg": msg,
            "sub_code": sub_code,
            "sub_msg": sub_msg,
            "raw_response": response_data
        }
    )


def parse_wechat_error(response_data: Dict[str, Any]) -> PaymentError:
    """
    解析微信支付错误响应，转换为统一的PaymentError
    
    Args:
        response_data: 微信支付返回的原始错误数据
        
    Returns:
        格式化后的PaymentError对象
    """
    # 微信V2和V3 API返回格式不同，需要区分处理
    if "code" in response_data:
        # V3 API格式
        error_code = response_data.get("code", "UNKNOWN")
        error_msg = response_data.get("message", "")
        details = response_data
    else:
        # V2 API格式
        error_code = response_data.get("err_code", "UNKNOWN")
        error_msg = response_data.get("err_code_des", "")
        if not error_code or error_code == "UNKNOWN":
            # 尝试获取返回状态码
            error_code = response_data.get("return_code", "UNKNOWN")
            error_msg = response_data.get("return_msg", "")
        details = response_data
    
    # 查找映射的错误类型，如果没找到则使用默认值
    if error_code in WECHAT_ERROR_MAPPINGS:
        error_type, default_msg = WECHAT_ERROR_MAPPINGS[error_code]
    else:
        # 根据错误码名称判断错误类型
        if "CERT" in error_code or "CERTIFICATE" in error_code:
            error_type = PaymentErrorType.WECHAT_CERT_ERROR
        elif "SIGN" in error_code:
            error_type = PaymentErrorType.WECHAT_SIGN_ERROR
        elif "TRADE" in error_code or "ORDER" in error_code:
            error_type = PaymentErrorType.WECHAT_TRADE_ERROR
        elif "PARAM" in error_code or "INVALID" in error_code:
            error_type = PaymentErrorType.PARAM_ERROR
        elif "AUTH" in error_code:
            error_type = PaymentErrorType.AUTH_ERROR
        elif "ACCOUNT" in error_code or "USER" in error_code:
            error_type = PaymentErrorType.WECHAT_ACCOUNT_ERROR
        else:
            error_type = PaymentErrorType.SERVICE_ERROR
        
        default_msg = "微信支付未知错误"
    
    return PaymentError(
        error_type=error_type,
        message=error_msg or default_msg,
        provider="wechat",
        error_code=error_code,
        details=details
    )


# 支付宝配置错误
class AlipayConfigError(PaymentError):
    """支付宝配置错误"""
    def __init__(self, message: str, error_code: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            error_type=PaymentErrorType.CONFIG_ERROR,
            message=message,
            provider="alipay",
            error_code=error_code or "CONFIG_ERROR",
            details=details
        )


# 微信支付配置错误
class WechatPayConfigError(PaymentError):
    """微信支付配置错误"""
    def __init__(self, message: str, error_code: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            error_type=PaymentErrorType.CONFIG_ERROR,
            message=message,
            provider="wechat",
            error_code=error_code or "CONFIG_ERROR",
            details=details
        )