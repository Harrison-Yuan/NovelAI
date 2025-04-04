from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Union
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
    payment_method: PaymentMethod
    amount: float
    return_url: str
    billing_cycle: Optional[BillingCycle] = BillingCycle.MONTHLY
    plan: SubscriptionPlan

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