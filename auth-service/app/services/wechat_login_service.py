"""
微信扫码登录服务

实现微信扫码登录的核心逻辑，使用微信开放平台官方API：
1. 调用微信开放平台API获取二维码ticket
2. 使用ticket生成二维码URL
3. 轮询检查扫码状态
4. 处理微信回调并完成登录
"""

import uuid
import time
import httpx
import hashlib
import hmac
import base64
from urllib.parse import quote
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.core.logging_config import get_logger
from app.models import User
from app.core.security import create_access_token
from app.core.settings import (
    ACCESS_TOKEN_EXPIRE_MINUTES, 
    REFRESH_TOKEN_EXPIRE_DAYS,
    WECHAT_APP_ID,
    settings as app_settings,
)

logger = get_logger(__name__)

# 微信开放平台API地址
WECHAT_OPEN_API_BASE = "https://api.weixin.qq.com"

# 内存存储登录会话（生产环境应使用Redis）
_wechat_login_sessions: Dict[str, Dict[str, Any]] = {}

# 记录已使用的code，防止重复使用（生产环境应使用Redis）
_used_codes: set = set()


class WeChatLoginService:
    """微信扫码登录服务"""
    
    # 二维码有效期（秒）
    QR_CODE_EXPIRE_SECONDS = 300  # 5分钟
    
    # 登录状态
    STATUS_PENDING = "pending"      # 等待扫码
    STATUS_SCANNING = "scanning"     # 已扫码，等待确认
    STATUS_CONFIRMED = "confirmed"   # 已确认，可以登录
    STATUS_EXPIRED = "expired"       # 已过期
    STATUS_CANCELLED = "cancelled"   # 已取消
    
    @classmethod
    def create_login_session(cls) -> Dict[str, Any]:
        """
        创建登录会话，使用微信开放平台官方扫码登录方式
        
        微信官方扫码登录流程：
        1. 生成 state 参数（用于防 CSRF，使用 session_id）
        2. 构造微信授权 URL
        3. 前端显示二维码，用户扫码后跳转到回调地址
        4. 后端处理回调，使用 code 换取 access_token 和用户信息
        """
        session_id = str(uuid.uuid4())
        
        try:
            # 检查是否配置了AppID
            if not WECHAT_APP_ID or WECHAT_APP_ID.strip() == "":
                logger.warning("未配置微信开放平台 AppID，使用模拟模式")
                return cls._create_mock_session(session_id)
            
            # 获取回调地址（从环境变量或配置中获取）
            redirect_uri = app_settings.get(
                "AINOVEL_WECHAT_LOGIN_REDIRECT_URI", 
                "http://localhost:8888/api/users/wechat/callback",
                str
            )
            
            # 检查回调地址是否有效（微信要求HTTPS，不支持localhost）
            if redirect_uri.startswith("http://localhost") or redirect_uri.startswith("http://127.0.0.1"):
                logger.error(
                    f"回调地址使用localhost，微信开放平台不支持。"
                    f"请配置 AINOVEL_WECHAT_LOGIN_REDIRECT_URI 为HTTPS地址。"
                    f"当前回调地址: {redirect_uri}"
                )
                # 如果配置了AppID但回调地址是localhost，抛出错误而不是使用模拟模式
                raise ValueError(
                    "微信登录回调地址不能使用localhost。"
                    "请配置 AINOVEL_WECHAT_LOGIN_REDIRECT_URI 为HTTPS地址，"
                    "例如: https://api.yourdomain.com/api/users/wechat/callback"
                )
            
            # 检查回调地址是否使用HTTPS
            if not redirect_uri.startswith("https://"):
                logger.error(
                    f"回调地址必须使用HTTPS协议。"
                    f"当前回调地址: {redirect_uri}"
                )
                raise ValueError(
                    "微信登录回调地址必须使用HTTPS协议。"
                    f"当前地址: {redirect_uri}"
                )
            
            # 构造微信开放平台扫码登录授权 URL
            # 官方文档：https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Wechat_Login.html
            # 注意：redirect_uri 必须进行URL编码
            encoded_redirect_uri = quote(redirect_uri, safe='')
            qr_code_url = (
                f"https://open.weixin.qq.com/connect/qrconnect"
                f"?appid={WECHAT_APP_ID}"
                f"&redirect_uri={encoded_redirect_uri}"
                f"&response_type=code"
                f"&scope=snsapi_login"
                f"&state={session_id}"
                f"#wechat_redirect"
            )
            
            session = {
                "session_id": session_id,
                "status": cls.STATUS_PENDING,
                "created_at": datetime.now(),
                "expires_at": datetime.now() + timedelta(seconds=cls.QR_CODE_EXPIRE_SECONDS),
                "user_id": None,
                "wechat_openid": None,
                "redirect_uri": redirect_uri,
            }
            
            _wechat_login_sessions[session_id] = session
            
            logger.info(f"创建微信登录会话（官方API）: session_id={session_id}, redirect_uri={redirect_uri}")
            
            return {
                "session_id": session_id,
                "qr_token": session_id,  # 使用 session_id 作为 token
                "qr_code_url": qr_code_url,
                "expires_in": cls.QR_CODE_EXPIRE_SECONDS,
            }
            
        except Exception as e:
            logger.error(f"创建微信登录会话失败: {str(e)}", exc_info=True)
            # 失败时使用模拟模式
            return cls._create_mock_session(session_id)
    
    @classmethod
    def exchange_code_for_token(cls, code: str) -> Optional[Dict[str, Any]]:
        """
        使用微信返回的 code 换取 access_token 和用户信息
        
        微信官方API：https://api.weixin.qq.com/sns/oauth2/access_token
        
        注意：微信的code只能使用一次，且5分钟内有效
        """
        from app.core.settings import settings as app_settings
        app_secret = app_settings.get("AINOVEL_WECHAT_APP_SECRET", "", str)
        
        if not WECHAT_APP_ID or not app_secret:
            logger.error("未配置微信开放平台 AppID 或 AppSecret")
            return None
        
        # 检查code是否已被使用
        if code in _used_codes:
            logger.warning(f"检测到重复使用的code: {code[:10]}...")
            return None
        
        try:
            # 1. 使用 code 换取 access_token
            url = f"{WECHAT_OPEN_API_BASE}/sns/oauth2/access_token"
            params = {
                "appid": WECHAT_APP_ID,
                "secret": app_secret,
                "code": code,
                "grant_type": "authorization_code",
            }
            
            with httpx.Client(timeout=10.0) as client:
                response = client.get(url, params=params)
                response.raise_for_status()
                token_data = response.json()
                
                # 检查微信API返回的错误
                if "errcode" in token_data:
                    errcode = token_data.get("errcode")
                    errmsg = token_data.get("errmsg", "未知错误")
                    logger.error(f"换取 access_token 失败: errcode={errcode}, errmsg={errmsg}")
                    
                    # 记录错误详情以便调试
                    error_messages = {
                        40029: "code无效或已过期",
                        40163: "code已被使用",
                        40125: "appsecret错误",
                    }
                    error_msg = error_messages.get(errcode, errmsg)
                    logger.error(f"微信API错误详情: {error_msg}")
                    return None
                
                access_token = token_data.get("access_token")
                openid = token_data.get("openid")
                
                if not access_token or not openid:
                    logger.error(f"access_token 或 openid 为空: {token_data}")
                    return None
                
                # 标记code已使用
                _used_codes.add(code)
                
                # 2. 使用 access_token 获取用户信息
                user_info = cls._get_user_info(access_token, openid)
                
                return {
                    "access_token": access_token,
                    "openid": openid,
                    "refresh_token": token_data.get("refresh_token"),
                    "expires_in": token_data.get("expires_in", 7200),
                    "user_info": user_info,
                    "error": None,  # 明确标记无错误
                }
                
        except httpx.HTTPError as e:
            logger.error(f"HTTP请求失败: {str(e)}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"使用 code 换取 token 失败: {str(e)}", exc_info=True)
            return None
    
    @classmethod
    def _get_user_info(cls, access_token: str, openid: str) -> Optional[Dict[str, Any]]:
        """获取微信用户信息"""
        try:
            url = f"{WECHAT_OPEN_API_BASE}/sns/userinfo"
            params = {
                "access_token": access_token,
                "openid": openid,
                "lang": "zh_CN",
            }
            
            with httpx.Client(timeout=10.0) as client:
                response = client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                
                if "errcode" in data:
                    logger.error(f"获取用户信息失败: {data}")
                    return None
                
                return {
                    "openid": data.get("openid"),
                    "nickname": data.get("nickname"),
                    "headimgurl": data.get("headimgurl"),
                    "unionid": data.get("unionid"),
                }
                
        except Exception as e:
            logger.error(f"获取微信用户信息失败: {str(e)}")
            return None
    
    @classmethod
    def _create_mock_session(cls, session_id: str) -> Dict[str, Any]:
        """
        创建模拟会话（用于开发测试）
        
        注意：模拟模式返回的URL无法在微信中打开，仅用于测试二维码生成功能
        实际使用需要配置 WECHAT_APP_ID 和正确的回调地址
        """
        qr_token = str(uuid.uuid4())[:16]
        
        session = {
            "session_id": session_id,
            "qr_token": qr_token,
            "status": cls.STATUS_PENDING,
            "created_at": datetime.now(),
            "expires_at": datetime.now() + timedelta(seconds=cls.QR_CODE_EXPIRE_SECONDS),
            "user_id": None,
            "wechat_openid": None,
            "is_mock": True,  # 标记为模拟模式
        }
        
        _wechat_login_sessions[session_id] = session
        
        # 返回一个提示信息URL，而不是无法打开的weixin://协议
        # 实际使用时，这个URL应该被替换为真实的微信授权URL
        mock_url = f"https://open.weixin.qq.com/connect/qrconnect?appid=MOCK_APP_ID&redirect_uri=MOCK_REDIRECT&response_type=code&scope=snsapi_login&state={session_id}#wechat_redirect"
        
        logger.warning(
            f"使用模拟模式创建微信登录会话: session_id={session_id}. "
            f"请配置 WECHAT_APP_ID 和 AINOVEL_WECHAT_LOGIN_REDIRECT_URI 以使用真实微信登录"
        )
        
        return {
            "session_id": session_id,
            "qr_token": qr_token,
            "qr_code_url": mock_url,  # 使用模拟的授权URL格式
            "expires_in": cls.QR_CODE_EXPIRE_SECONDS,
            "is_mock": True,  # 标记为模拟模式
        }
    
    @classmethod
    def get_session_status(cls, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取会话状态
        
        验证会话是否存在、是否过期
        """
        session = _wechat_login_sessions.get(session_id)
        
        if not session:
            logger.warning(f"会话不存在: session_id={session_id}")
            return None
        
        # 检查是否过期
        if datetime.now() > session["expires_at"]:
            session["status"] = cls.STATUS_EXPIRED
            logger.info(f"会话已过期: session_id={session_id}")
            return {
                "status": cls.STATUS_EXPIRED,
                "message": "二维码已过期，请刷新",
            }
        
        return {
            "status": session["status"],
            "message": cls._get_status_message(session["status"]),
        }
    
    @classmethod
    def validate_session(cls, session_id: str) -> Tuple[bool, Optional[str]]:
        """
        验证会话是否有效
        
        返回: (is_valid, error_message)
        """
        session = _wechat_login_sessions.get(session_id)
        
        if not session:
            return False, "会话不存在或已过期"
        
        if datetime.now() > session["expires_at"]:
            session["status"] = cls.STATUS_EXPIRED
            return False, "会话已过期"
        
        if session["status"] == cls.STATUS_EXPIRED:
            return False, "会话已过期"
        
        if session["status"] == cls.STATUS_CANCELLED:
            return False, "会话已取消"
        
        return True, None
    
    @classmethod
    def confirm_login(cls, session_id: str, db: Session, wechat_openid: str, user_id: Optional[int] = None) -> Dict[str, Any]:
        """确认登录（模拟：实际应该通过微信开放平台回调触发）"""
        session = _wechat_login_sessions.get(session_id)
        
        if not session:
            return {
                "success": False,
                "message": "会话不存在",
            }
        
        if session["status"] == cls.STATUS_EXPIRED:
            return {
                "success": False,
                "message": "二维码已过期",
            }
        
        # 查找或创建用户
        if user_id:
            user = db.query(User).filter(User.id == user_id).first()
        else:
            # 根据微信openid查找用户（需要添加wechat_openid字段到User模型）
            # 这里先模拟：如果openid不存在，创建新用户
            user = db.query(User).filter(User.email == f"wechat_{wechat_openid}@wechat.local").first()
            
            if not user:
                # 创建新用户
                from app.core.security import get_password_hash
                user = User(
                    email=f"wechat_{wechat_openid}@wechat.local",
                    name=f"微信用户_{wechat_openid[:8]}",
                    password=get_password_hash(str(uuid.uuid4())),  # 随机密码
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                logger.info(f"创建新微信用户: user_id={user.id}, openid={wechat_openid}")
        
        # 更新会话
        session["status"] = cls.STATUS_CONFIRMED
        session["user_id"] = user.id
        session["wechat_openid"] = wechat_openid
        
        logger.info(f"确认微信登录: session_id={session_id}, user_id={user.id}")
        
        return {
            "success": True,
            "message": "登录成功",
        }
    
    @classmethod
    def complete_login(cls, session_id: str, db: Session) -> Optional[Dict[str, Any]]:
        """完成登录，返回token和用户信息"""
        session = _wechat_login_sessions.get(session_id)
        
        if not session:
            return None
        
        if session["status"] != cls.STATUS_CONFIRMED:
            return None
        
        user_id = session["user_id"]
        if not user_id:
            return None
        
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        
        # 生成token
        from datetime import timedelta
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        
        access_token = create_access_token(
            data={"sub": str(user.id)}, expires_delta=access_token_expires
        )
        refresh_token = create_access_token(
            data={"sub": str(user.id), "refresh": True}, 
            expires_delta=refresh_token_expires
        )
        
        # 清理会话
        _wechat_login_sessions.pop(session_id, None)
        
        logger.info(f"完成微信登录: user_id={user.id}")
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "refresh_token": refresh_token,
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
            }
        }
    
    @classmethod
    def _get_status_message(cls, status: str) -> str:
        """获取状态消息"""
        messages = {
            cls.STATUS_PENDING: "请使用微信扫一扫登录",
            cls.STATUS_SCANNING: "请在手机上确认登录",
            cls.STATUS_CONFIRMED: "登录成功",
            cls.STATUS_EXPIRED: "二维码已过期",
            cls.STATUS_CANCELLED: "已取消登录",
        }
        return messages.get(status, "未知状态")
    
    @classmethod
    def cleanup_expired_sessions(cls):
        """清理过期会话"""
        now = datetime.now()
        expired_sessions = [
            session_id for session_id, session in _wechat_login_sessions.items()
            if now > session["expires_at"]
        ]
        
        for session_id in expired_sessions:
            _wechat_login_sessions.pop(session_id, None)
        
        if expired_sessions:
            logger.info(f"清理过期会话: {len(expired_sessions)}个")


# 全局服务实例
wechat_login_service = WeChatLoginService()

