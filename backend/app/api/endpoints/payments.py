"""
支付相关API路由
"""
import json
import uuid
import traceback
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status, Header
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.deps import get_current_user_id
from app.schemas import payment as payment_schemas
from app.services.unified_payment import UnifiedPaymentService
from app.core.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)

# 创建支付
@router.post("/create", response_model=payment_schemas.PaymentResponse)
async def create_payment(
    payment_data: payment_schemas.PaymentCreate,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user_id),  # 6位UUID字符串
    idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key")
):
    """
    创建新支付
    
    Headers:
        X-Idempotency-Key: 幂等键，防止重复创建（可选）
    """
    logger.info(
        f"创建支付请求",
        extra={
            "user_id": user_id,
            "payment_method": payment_data.payment_method.value,
            "amount": payment_data.amount,
            "plan": payment_data.plan.value,
            "idempotency_key": idempotency_key
        }
    )
    
    try:
        # 如果没有提供幂等键，生成一个
        if not idempotency_key:
            idempotency_key = uuid.uuid4().hex[:16]
        
        payment_service = UnifiedPaymentService(db)
        result = await payment_service.create_payment(
            user_id, 
            payment_data,
            idempotency_key=idempotency_key
        )
        
        logger.info(f"支付创建成功: order_id={result['order_id']}")
        return result
    except HTTPException:
        raise  # 重新抛出 HTTP 异常
    except Exception as e:
        logger.exception(f"创建支付失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建支付失败，请稍后重试"
        )

# 查询支付状态
@router.get("/status/{order_id}", response_model=payment_schemas.PaymentStatusResponse)
async def get_payment_status(
    order_id: str,
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user_id)  # 6位UUID字符串
):
    """
    查询支付状态
    """
    logger.info(f"查询支付状态", extra={"order_id": order_id, "user_id": user_id})
    
    try:
        payment_service = UnifiedPaymentService(db)
        result = await payment_service.query_payment_status(order_id)
        if not result:
            logger.warning(f"支付不存在: order_id={order_id}")
            raise HTTPException(status_code=404, detail="支付订单不存在")
        
        logger.info(f"支付状态: order_id={order_id}, status={result.status.value}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"查询支付状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="查询支付状态失败"
        )

# 支付宝回调
@router.post("/alipay/notify")
async def alipay_notify(request: Request, db: Session = Depends(get_db)):
    """
    支付宝支付结果通知
    """
    # 解析表单数据
    form_data = await request.form()
    callback_data = dict(form_data)
    
    logger.info(f"收到支付宝回调: {json.dumps(callback_data, ensure_ascii=False)}")
    
    payment_service = UnifiedPaymentService(db)
    success = await payment_service.handle_payment_callback("alipay", callback_data)
    
    if success:
        logger.info("支付宝回调处理成功")
        return "success"  # 支付宝要求返回字符串"success"
    
    logger.warning("支付宝回调处理失败")
    return Response(status_code=status.HTTP_400_BAD_REQUEST)

# 支付宝返回URL（用户支付后跳转）
@router.get("/alipay/return")
async def alipay_return(request: Request, db: Session = Depends(get_db)):
    """
    支付宝支付完成后用户跳转
    """
    # 解析查询参数
    params = dict(request.query_params)
    
    # 根据支付状态重定向用户
    order_id = params.get("out_trade_no", "")
    if not order_id:
        return RedirectResponse(url="/payment/failed")
    
    payment_service = UnifiedPaymentService(db)
    payment_status = await payment_service.query_payment_status(order_id)
    
    if payment_status and payment_status.status == payment_schemas.PaymentStatus.SUCCESS:
        return RedirectResponse(url="/payment/success")
    
    return RedirectResponse(url="/payment/processing")

# 微信支付回调
@router.post("/wechat/notify")
async def wechat_notify(request: Request, db: Session = Depends(get_db)):
    """
    微信支付结果通知
    
    微信支付会在请求头中包含签名信息，需要验证签名
    """
    # ✅ 获取请求头（用于签名验证）
    headers = dict(request.headers)
    # 解析JSON数据
    try:
        body = await request.body()
        logger.info(f"收到微信支付回调原始数据: {body.decode('utf-8')}")
        
        callback_data = await request.json()
        logger.info(f"解析后的微信支付回调数据: {json.dumps(callback_data, ensure_ascii=False)}")
        
        payment_service = UnifiedPaymentService(db)
        # ✅ 传递请求头用于签名验证
        success = await payment_service.handle_payment_callback("wechatpay", callback_data, headers)
        
        if success:
            logger.info("微信支付回调处理成功")
            return {"code": "SUCCESS", "message": "OK"}
        
        logger.warning("微信支付回调处理失败")
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        logger.error(f"处理微信支付回调时发生错误: {str(e)}")
        logger.error(traceback.format_exc())
        return Response(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

# 获取用户活跃订阅
@router.get("/subscription", response_model=payment_schemas.SubscriptionResponse)
async def get_active_subscription(
    db: Session = Depends(get_db),
    user_id: str = Depends(get_current_user_id)  # 6位UUID字符串
):
    """
    获取用户当前活跃的订阅
    """
    payment_service = UnifiedPaymentService(db)
    subscription = await payment_service.get_active_subscription(user_id)
    
    if not subscription:
        raise HTTPException(status_code=404, detail="No active subscription found")
    
    return subscription

# 获取所有可用的订阅计划
@router.get("/plans", response_model=List[Dict[str, Any]])
async def get_subscription_plans(db: Session = Depends(get_db)):
    """
    获取所有可用的订阅计划与价格信息
    """
    payment_service = UnifiedPaymentService(db)
    return payment_service.get_subscription_plans()