"""
支付相关API路由
"""
import json
import traceback
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status, Header
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.deps import get_current_user_id
from app.schemas import payment as payment_schemas
from app.services.unified_payment import UnifiedPaymentService, plan_prices
from app.core.logging_config import get_logger

router = APIRouter()
logger = get_logger(__name__)


# 档位报价（公开、无鉴权）
@router.get("/plans", response_model=payment_schemas.PlanPricesResponse)
async def get_plan_prices():
    """官网显示的价格与下单真正收的钱**必须来自这一条**（v4.2：钱只有一个产地）。

    为什么单独开一条而不是让前端自己写着：原先 `PricingPage` 与 `PaymentPage` 各自硬编码了一份
    （49/468、199/1908），后端 `PLAN_PRICES` 是另一份（39.99/399.99），而付款页把 URL 上的
    `?amount=` 直接当成交金额发过来 ⇒ 三个产地，最后说话的是客户端。
    这里**只回数字**：功能清单（额度、知识图谱、团队协作、批量导出……）在系统里都没有对应实现，
    等"卖点定真"那一格有了事实再加，不由报价端点替产品编。
    """
    return payment_schemas.PlanPricesResponse(prices=plan_prices())


# 创建支付
@router.post("/create", response_model=payment_schemas.PaymentResponse)
async def create_payment(
    payment_data: payment_schemas.PaymentCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),  # deps 返回的是 users.id（Integer），不是 6 位串
    idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key")
):
    """
    创建新支付

    Headers:
        X-Idempotency-Key: **必填**，一次付款意图一个（重试要复用同一个）

    成交金额不在请求体里（见 `PaymentCreate`）：由服务端按 (plan, billing_cycle) 定价。
    ⚠️ 这里原先在没带键时 `uuid.uuid4()` 造一个塞下去——那等于**每次都 miss**：
    造出来的键下次不会再出现，幂等检查形同虚设，而代码看起来像在防重复下单。
    服务端不代替客户端决定"这两次请求是不是同一件事"，所以缺键就是缺键，直接 400 说人话。
    """
    logger.info(
        "创建支付请求",
        extra={
            "user_id": user_id,
            "payment_method": payment_data.payment_method.value,
            "plan": payment_data.plan.value,
            "billing_cycle": payment_data.billing_cycle.value,
            "idempotency_key": idempotency_key
        }
    )

    try:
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
    user_id: int = Depends(get_current_user_id)  # 同上：Integer
):
    """
    查询支付状态
    """
    logger.info("查询支付状态", extra={"order_id": order_id, "user_id": user_id})
    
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