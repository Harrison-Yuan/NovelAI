from pydantic import BaseModel
from typing import Dict, Optional
from enum import Enum
from datetime import datetime

class PaymentMethod(str, Enum):
    ALIPAY = "alipay"
    WECHAT = "wechat"

class PaymentStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"

class SubscriptionPlan(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"

class BillingCycle(str, Enum):
    MONTHLY = "monthly"
    YEARLY = "yearly"

# Request Schemas
class PaymentCreate(BaseModel):
    """下单请求体。

    ⚠️ **这里没有、也不该有 `amount` 字段**（v4.2 删掉）。它原先长这样：
    `amount = payment_data.amount; if amount == 0: 才用服务端档位价`，而官网付款页把它填成
    `searchParams.get("amount")` ⇒ `/payment?plan=pro&cycle=yearly&amount=0.01` 这种 URL
    就能按 1 分钱买到年费专业版，而订单、回调、账目全都"正常"——涉钱的静默错误。
    口径是**根本没有这条通路**（不是"传了不信"）：字段不存在，pydantic 默认忽略多余键，
    价格只能由 `UnifiedPaymentService._get_plan_amount` 从 `plan_prices()` 这一处算。
    形状封条见 `tests/test_payment_amount_origin.py`——加回一个"可选的 amount"当场红。
    """
    payment_method: PaymentMethod
    return_url: str
    billing_cycle: Optional[BillingCycle] = BillingCycle.MONTHLY
    plan: SubscriptionPlan


class PlanPricesResponse(BaseModel):
    """对外报价：**只有数字**，没有功能清单（卖点该卖什么由产品定完再加，见上线清单 L1-1）。

    官网显示的价格与下单收的钱必须来自这一条，否则又是两个产地。
    """
    prices: Dict[str, Dict[str, float]]

# Response Schemas
class PaymentResponse(BaseModel):
    id: int
    payment_method: PaymentMethod
    amount: float
    order_id: str
    status: PaymentStatus
    created_at: datetime
    payment_url: Optional[str] = None

    model_config = {
        "from_attributes": True
    }

class PaymentStatusResponse(BaseModel):
    order_id: str
    status: PaymentStatus
    transaction_id: Optional[str] = None

    model_config = {
        "from_attributes": True
    }

class SubscriptionBase(BaseModel):
    plan: SubscriptionPlan
    billing_cycle: BillingCycle
    auto_renew: bool = True

class SubscriptionCreate(SubscriptionBase):
    user_id: int
    end_date: datetime

class SubscriptionUpdate(BaseModel):
    plan: Optional[SubscriptionPlan] = None
    billing_cycle: Optional[BillingCycle] = None
    is_active: Optional[bool] = None
    auto_renew: Optional[bool] = None
    end_date: Optional[datetime] = None

class SubscriptionResponse(SubscriptionBase):
    id: int
    user_id: int
    start_date: datetime
    end_date: datetime
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {
        "from_attributes": True
    } 