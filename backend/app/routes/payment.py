from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, List

from app import models
from app.database import get_db
from app.services.payment import PaymentService
from app.schemas import payment as payment_schemas
from app.utils.auth import get_current_user_id

router = APIRouter(prefix="/api/payment", tags=["payment"])

# Create a new payment
@router.post("/create", response_model=payment_schemas.PaymentResponse)
async def create_payment(
    payment_data: payment_schemas.PaymentCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id)
):
    payment_service = PaymentService(db)
    result = await payment_service.create_payment(user_id, payment_data)
    return result

# Query payment status
@router.get("/status/{order_id}", response_model=payment_schemas.PaymentStatusResponse)
async def get_payment_status(
    order_id: str,
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id)
):
    payment_service = PaymentService(db)
    result = payment_service.query_payment_status(order_id)
    if not result:
        raise HTTPException(status_code=404, detail="Payment not found")
    return result

# Alipay callback
@router.post("/alipay/notify")
async def alipay_notify(request: Request, db: Session = Depends(get_db)):
    # Parse form data from Alipay callback
    form_data = await request.form()
    callback_data = dict(form_data)
    
    payment_service = PaymentService(db)
    success = await payment_service.handle_alipay_callback(callback_data)
    
    if success:
        return "success"  # This specific string is required by Alipay
    return Response(status_code=status.HTTP_400_BAD_REQUEST)

# Alipay return URL (user redirect after payment)
@router.get("/alipay/return")
async def alipay_return(request: Request, db: Session = Depends(get_db)):
    # Process query parameters from Alipay return
    params = dict(request.query_params)
    
    # Redirect user to appropriate page based on payment status
    order_id = params.get("out_trade_no", "")
    if not order_id:
        return RedirectResponse(url="/payment/failed")
    
    payment_service = PaymentService(db)
    payment_status = payment_service.query_payment_status(order_id)
    
    if payment_status and payment_status.status == payment_schemas.PaymentStatus.SUCCESS:
        return RedirectResponse(url="/payment/success")
    
    return RedirectResponse(url="/payment/processing")

# WeChat callback
@router.post("/wechat/notify")
async def wechat_notify(request: Request, db: Session = Depends(get_db)):
    # Parse JSON data from WeChat callback
    callback_data = await request.json()
    
    payment_service = PaymentService(db)
    success = await payment_service.handle_wechat_callback(callback_data)
    
    if success:
        return {"code": "SUCCESS", "message": "OK"}
    return Response(status_code=status.HTTP_400_BAD_REQUEST)

# Get user's active subscription
@router.get("/subscription", response_model=payment_schemas.SubscriptionResponse)
async def get_active_subscription(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id)
):
    subscription = db.query(models.Subscription).filter(
        models.Subscription.user_id == user_id,
        models.Subscription.is_active == True
    ).first()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="No active subscription found")
    
    return subscription 