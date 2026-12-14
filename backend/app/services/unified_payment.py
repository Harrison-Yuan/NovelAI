"""
统一支付服务
使用统一支付模块提供支付服务
"""
import calendar
import hashlib
import re
from datetime import datetime
from enum import Enum
from typing import Dict, Any, Optional, Union

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app import models
from app.payment import PaymentFactory, PaymentStatus
from app.schemas import payment as payment_schemas
from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 幂等键的**形状**。它会被编进对外单号 `order_id`（`String(128)` + 唯一约束），
#: 所以长度有界、字符集有限：不校验就是"把任意字符串拼进支付单号与查询条件里"。
#: 上限 32（而不是 64）是给 `AINovel_` + user_id 留位置——溢出会被数据库静默截断或报错，
#: 两种都不是"下单"这条链该有的失败方式。
IDEMPOTENCY_KEY_RE = re.compile(r"[A-Za-z0-9_-]{8,32}")


def add_calendar_months(moment: datetime, months: int) -> datetime:
    """自然月加法：**同日优先，那个月没有那一天就夹到月末**（作者 2026-12-04 定形）。

    这一格存在的全部理由是它替换掉的那两行（旧账 N63，2026-12-04 当天引爆）：

    ```
    return now.replace(year=now.year + 1)      # 闰日的年费炸
    return now.replace(month=now.month + 1)    # 12 月炸；每月"月底溢出日"也炸
    ```

    `datetime.replace` 既不做进位也不做夹取，它只做**校验**：算出来的字段越界就抛
    `ValueError: month must be in 1..12`。所以故障面比"12 月"宽得多——每个 12 月、
    1/3/5/8/10 月的 31 号、以及闰年 2 月 29 日的年费。而抛点下游是**支付下单端点**，
    作者看到的是一句 `500: 保存订单失败`（那里有个 `except Exception` 把真异常兜成了普通话）。

    ⚠️ 反过来有一条要记住的好消息，它决定了"要不要修历史数据"这个问题不存在：
    `replace` 只有两种下场——算对，或者抛异常，**它从不写进一个错日期**。
    所以这条雷从来没有产生过脏数据，只是拒绝产生数据。现跑 `~/.novelai/novelai.db`
    里 `subscriptions` 与 `payments` 两张表都是空的，那是旁证，不是依据
    （依据是上面那半句：抛异常的那一发根本没落库）。

    为什么"夹到月末"而不是"固定 30 天"：用户买一个月，直觉是"下个月的同一天到期"，
    而 1 月 31 日买的东西 3 月 2 日到期是假话。夹取让每一期都落在**该月的最后一天**，
    与银行、与几乎所有订阅制产品同一口径。
    """
    year, month = divmod(moment.year * 12 + (moment.month - 1) + months, 12)
    month += 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def plan_prices() -> Dict[str, Dict[str, float]]:
    """档位价格的**唯一产地**（读侧入口）。

    为什么是个函数而不是直接用 `settings.PLAN_PRICES`：这一份数字现在有**两个读者**
    （下单时算钱、官网显示价格），封条要钉的是"这两个读者读的是同一份"，
    而"同一个函数"是一个能被静态检查钉住的形状，"同一个模块级变量"不是。
    ⚠️ 这里**不许出现任何数字字面量**：上一版在两个地方各自写了兜底数
    （`PLAN_PRICES.get(k, {}).get(c, 0)` 的那个 `0`，与 `get_subscription_plans` 里
    整套 `{"monthly": 39.99, "yearly": 399.99}`）——那就是同一份价格的第二、第三个产地，
    而多产地的下场已经实测过一次（前端那份 49/468 与这里的 39.99/399.99 谁也没说服谁，
    最后由 URL 说了算）。
    拿不到档位就让它拿不到（由调用方拒绝下单），不在这里编一个数。
    """
    from app.core.settings import PLAN_PRICES

    return PLAN_PRICES

class OrderSaveFailure(str, Enum):
    """保存订单这一步**已知**的失败种类 —— 每种都有名字。

    这一格是照着 huiyi 那条形态补的（`MacCaptureFailure.DeviceStuck` ⇒ 直接告诉用户
    "重启一下"，而不是让他看到一个码）。本仓的对照是旧账 N63：那枚日期地雷抛出的
    `ValueError` 被下面那个 `except Exception` 兜成一句"保存订单失败"，
    作者什么也做不了，工程也 grep 不到 —— 真异常只活在 traceback 里。

    ⚠️ 名字住在这里、**不在日志的自由文本里**：日志要能按 `reason` 聚合，
    而"保存订单失败"这种一句话永远只有一个桶。
    """

    ALREADY_SUBSCRIBED = "already_subscribed"   # 撞唯一约束：这单的订阅已经开通过
    DATABASE_BUSY = "database_busy"             # 库暂时不可用（锁、连接、磁盘）
    BAD_SUBSCRIPTION = "bad_subscription"       # 枚举/日期算不出来 ⇒ 服务端数据不自洽
    UNEXPECTED = "unexpected"                   # 说不出名字的那一类：仍然 500，但要给号


#: 每一类失败 → (HTTP 状态, 给作者的一句话)。**没有一类叫"保存订单失败"**：
#: 那句话信息量为零，而它曾经盖住了三族完全不同的病（见 N63）。
#: 两句 500/503 写着「这一单没有扣款」是有凭据的：抛出点在支付链接交给作者**之前**，
#: 没人拿得到那个链接，就没人付得出去。
#: ⚠️ 而 409 那一句**不许**这么写：订阅行已经存在，反而说明上一单可能已经付过款了 ——
#: 在那里断言"没有扣款"就是一句没有凭据的安慰（AGENTS.md 第六条），所以它只让人去查状态。
_FAILURE_COPY = {
    OrderSaveFailure.ALREADY_SUBSCRIBED: (
        status.HTTP_409_CONFLICT,
        "这笔订阅已经开通过，先刷新看看状态；别重复付款。",
    ),
    OrderSaveFailure.DATABASE_BUSY: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "服务暂时忙，这一单没有扣款，稍后重试就可以。",
    ),
    OrderSaveFailure.BAD_SUBSCRIPTION: (
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "订阅信息对不上，这一单没有扣款。错误号 {ref}，把它告诉开发就能定位。",
    ),
    OrderSaveFailure.UNEXPECTED: (
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "保存订单时出了点问题，这一单没有扣款。错误号 {ref}，把它告诉开发就能定位。",
    ),
}


def order_save_failure_ref(order_id: str, exc: BaseException) -> str:
    """给一次"说不出名字"的失败一个**可检索**的号：作者念得出，日志 grep 得到。

    为什么不用随机 id：随机号只对"这一次"有用，而人复述时往往只记得前几位，也拼不回原文。
    用 `(订单号, 异常类型)` 派生 ⇒ 同一个 bug 在两次下单上给出**同一个号**，
    "这个号又出现了"才是一句能成立的话；而订单号本身是 (用户, 幂等键) 的确定性函数
    （`_order_id_for`），所以同一个人重试同一单，号也稳定。
    """
    raw = f"{order_id}:{type(exc).__name__}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:8]


def describe_order_save_failure(order_id: str, exc: BaseException):
    """把保存订单这一步的失败**命名**，返回 `(reason, HTTP 状态, 给作者的一句话)`。

    判据全部按异常类型走（不解析文案）：`IntegrityError` 是撞约束、`OperationalError` 是库
    不可用、`ValueError` 是枚举或日期算不出来，其余归 `UNEXPECTED`。新增一类就该在这里
    加一行，而不是在下面的调用点再写一个 `except` 分支——两处各说各话正是旧账的形状。

    ⚠️ 射程边界：这里只说得出"属于哪一族"，说不出"哪个字段错了"。想把话说得更细，
    得让那个抛点自己带结构化信息（例如日期那一段传回它算到哪一年哪一月），
    那是另一口；本口只做"不再一律念同一句话"。
    """
    if isinstance(exc, IntegrityError):
        reason = OrderSaveFailure.ALREADY_SUBSCRIBED
    elif isinstance(exc, OperationalError):
        reason = OrderSaveFailure.DATABASE_BUSY
    elif isinstance(exc, ValueError):
        reason = OrderSaveFailure.BAD_SUBSCRIPTION
    else:
        reason = OrderSaveFailure.UNEXPECTED
    code, copy = _FAILURE_COPY[reason]
    return reason, code, copy.format(ref=order_save_failure_ref(order_id, exc))


class UnifiedPaymentService:
    """统一支付服务"""
    
    def __init__(self, db: Session):
        """
        初始化统一支付服务
        
        Args:
            db: 数据库会话
        """
        self.db = db
    
    def _calculate_subscription_end_date(self, billing_cycle: payment_schemas.BillingCycle) -> datetime:
        """根据计费周期计算订阅结束日期（口径见 `add_calendar_months` 的说明）。

        ⚠️ 这里的算法**只能有一个出处**：`add_calendar_months`。别在别处再写一遍
        `replace(month=…+1)`——旧账 N63 那枚雷能活到 2026-12-04，一半原因是"按月"这件事
        全仓只有这一处这么算，所以没人对账过它。判据是逐日扫，见
        `tests/test_subscription_end_date.py`。
        """
        now = datetime.now()
        if billing_cycle == payment_schemas.BillingCycle.YEARLY:
            return add_calendar_months(now, 12)
        return add_calendar_months(now, 1)  # 默认按月
    
    def _get_plan_amount(self, plan: payment_schemas.SubscriptionPlan,
                         billing_cycle: payment_schemas.BillingCycle) -> float:
        """**这个订单该收多少钱，只有这里能回答**（v4.2：金额只有一个产地）。

        真实事故（实测，不是推演）：原先这里是
        `amount = payment_data.amount; if amount == 0: 才用档位价`，而 `payment_data.amount`
        来自官网 `PaymentPage.tsx:23` 的 `searchParams.get("amount")`——
        也就是说 **URL 查询串里写多少就收多少**：`/payment?plan=pro&cycle=yearly&amount=0.01`
        今天就能买到年费专业版。前端那份 `planPrices`（49/468/199/1908）与后端
        `PLAN_PRICES`（39.99/399.99）本来就是两套数字，谁说了算取决于谁先被填进请求体——
        而答案是"客户端"。涉钱的东西由客户端定价，这条一旦上线就是**静默的**（订单、账目、
        回调全都正常，没有任何一处会红）。

        所以这一版把口径钉死：
        · 请求里**没有** amount 这个字段（schema 层删掉，见 `PaymentCreate`），
          不是"传了不信"，是**根本没有这条通路**；
        · 价格只从 `PLAN_PRICES` 这一个产地取；
        · 取不到正数就当错误处理，**不回落 0**。原先 `return PLAN_PRICES.get(plan, {}).get(cycle, 0)`
          那个 `, 0` 是同一件事的另一半：配置漂了会静默生成 0 元订单，而不是当场拒绝。
        """
        if plan == payment_schemas.SubscriptionPlan.FREE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="免费版不需要支付，请直接使用",
            )

        price = plan_prices().get(plan.value, {}).get(billing_cycle.value)
        if not isinstance(price, (int, float)) or price <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"该套餐没有可用定价（{plan.value}/{billing_cycle.value}），已拒绝下单而不是按 0 元收款",
            )
        return float(price)
    
    def _order_id_for(self, user_id: int, idempotency_key: str) -> str:
        """订单号由 (user, 幂等键) **确定性**导出。

        原先这里拼的是 `AINovel_{key}_{int(time.time())}`——带时间戳 ⇒ **同一个 key 每次算出不同单号**，
        于是"这单是不是下过了"只能写成 `order_id LIKE '%key%'` 那种模糊匹配（L1-4 的病名）。
        时间戳正是"一个 key 对多张订单"的成因：幂等键要的就是"重复请求指向同一张订单"，
        而单号里塞进请求时刻，等于亲手把这件事打散。
        去掉时间戳之后，`payments.order_id` 上那条**既有**的唯一约束就成了最后防线
        （并发两个同 key 的请求：查询都 miss，但第二个 insert 撞唯一约束 ⇒ 见 create_payment）。
        """
        return f"AINovel_{user_id}_{idempotency_key}"

    async def create_payment(self,
                       user_id: int,
                       payment_data: payment_schemas.PaymentCreate,
                       idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        """创建支付（幂等：同一 (用户, 幂等键) 只会存在一张订单）。

        ⚠️ 这一格 v4.3 之前的形状（实测读码，不是推演）：
        · 端点在没带 `X-Idempotency-Key` 时**自己 `uuid4()` 造一个** ⇒ 造出来的键下次不会再出现
          ⇒ 幂等检查永远 miss ⇒ "看起来有幂等，其实每次都是新订单"（用户在付款页双击就是两张
          可支付的 PENDING 订单，而重复扣款这件事在账面上是静默的）；
        · 带了键则用 `LIKE '%key%'` 找历史订单，命中后返回 `"payment_url": ""`，
          而前端那句 `if (paymentData.payment_url)` 会把它变成"无法获取支付链接，请稍后再试"
          ——订单其实存在，指引却是错的（该去查订单状态，不是再试一次）。
        两条都在"静默"那一侧，所以修法是把通路拆了而不是加日志。
        """
        if not idempotency_key or not IDEMPOTENCY_KEY_RE.fullmatch(idempotency_key):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "下单必须携带 X-Idempotency-Key（8–32 位字母、数字、- 或 _）。"
                    "服务端不会替你生成：伪造一个随机键等于每次都是新订单，幂等就不存在了。"
                ),
            )

        order_id = self._order_id_for(user_id, idempotency_key)
        existing = self.db.query(models.Payment).filter(
            models.Payment.user_id == user_id,
            models.Payment.order_id == order_id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"这个付款意图已经下过单了：订单 {existing.order_id}，"
                    f"当前状态 {existing.status.value}。请查订单状态，不要重复下单。"
                ),
            )

        # 金额**只**由服务端按档位算（v4.2）。这里曾经写的是
        # `amount = payment_data.amount; if amount == 0: 才查档位价` ⇒ URL 里写多少收多少。
        amount = self._get_plan_amount(payment_data.plan, payment_data.billing_cycle)

        # 创建支付记录（订单号确定 ⇒ 唯一约束就是同 key 并发的兜底）
        payment = models.Payment(
            user_id=user_id,
            payment_method=models.PaymentMethod(payment_data.payment_method.value),
            amount=amount,
            order_id=order_id,
            status=models.PaymentStatus.PENDING
        )

        self.db.add(payment)
        try:
            # 注意：这里先不 commit，等支付创建成功后再提交
            self.db.flush()  # 获取 ID 但不提交
            self.db.refresh(payment)
        except IntegrityError:
            # 两个同 key 的请求同时过了上面的查询：这里撞 `order_id` 唯一约束。
            # 不接住它会落到端点那个 `except Exception` ⇒ 500"创建支付失败"，
            # 而真话是"这单已经在了"——状态码与指引都得说对的才是幂等。
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"同一幂等键的订单已在另一条请求里创建（订单 {order_id}），请查订单状态。",
            )
        
        # 获取对应的支付提供者
        provider_name = payment_data.payment_method.value
        provider = PaymentFactory.get_provider(provider_name)
        
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的支付方式: {provider_name}"
            )
        
        # 创建支付
        payment_response = await provider.create_payment(
            order_id=order_id,
            amount=amount,
            description=f"AINovel {payment_data.plan.value} 订阅",
            notify_url="",  # 使用默认配置的回调URL
            return_url=payment_data.return_url,
        )
        
        if not payment_response.success:
            # 支付创建失败，更新状态并回滚
            payment.status = models.PaymentStatus.FAILED
            self.db.rollback()
            
            logger.error(f"创建支付失败: order_id={order_id}, error={payment_response.error_message}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"创建支付失败: {payment_response.error_message}"
            )
        
        try:
            # 创建订阅（支付成功后激活）
            subscription_end_date = self._calculate_subscription_end_date(payment_data.billing_cycle)
            subscription = models.Subscription(
                user_id=user_id,
                plan=models.SubscriptionPlan(payment_data.plan.value),
                billing_cycle=models.BillingCycle(payment_data.billing_cycle.value),
                is_active=False,  # 支付成功后激活
                end_date=subscription_end_date
            )
            
            self.db.add(subscription)
            # ✅ 改进：在一个事务中提交支付和订阅
            self.db.commit()
            
            logger.info(f"支付订单创建成功: order_id={order_id}, payment_url={payment_response.payment_url}")
            
        except Exception as e:
            # ⚠️ 这一层**必须**接住全部（它是唯一的事务边界），但它不许一律念同一句话：
            # 命名交给 `describe_order_save_failure`，日志按 `reason` 可聚合，作者拿得到错误号。
            self.db.rollback()
            reason, http_status, detail = describe_order_save_failure(order_id, e)
            logger.exception(f"保存订单失败: reason={reason.value} order_id={order_id}")
            raise HTTPException(status_code=http_status, detail=detail)
        
        # 返回支付响应
        return {
            "id": payment.id,
            "payment_method": payment_data.payment_method,
            "amount": payment.amount,
            "order_id": payment.order_id,
            "status": payment_schemas.PaymentStatus(payment.status.value),
            "created_at": payment.created_at,
            "payment_url": payment_response.payment_url
        }
    
    async def handle_payment_callback(
        self, 
        provider_name: str, 
        data: Union[Dict[str, Any], str],
        headers: Optional[Dict[str, str]] = None
    ) -> bool:
        """
        处理支付回调
        
        Args:
            provider_name: 支付提供者名称
            data: 回调数据
            headers: 请求头（用于签名验证，微信支付需要）
            
        Returns:
            bool: 处理是否成功
        """
        logger.info(f"处理 {provider_name} 支付回调")
        
        # 获取支付提供者
        provider = PaymentFactory.get_provider(provider_name)
        if not provider:
            logger.error(f"不支持的支付方式: {provider_name}")
            return False
        
        # 处理回调
        # ✅ 对于微信支付，传递请求头用于签名验证
        if provider_name == "wechatpay" and headers:
            callback_response = await provider.process_callback(data, headers)
        else:
            callback_response = await provider.process_callback(data)
        
        if not callback_response.success:
            logger.error(f"处理支付回调失败: {callback_response.error_message}")
            return False
        
        # 查找支付记录
        payment = self.db.query(models.Payment).filter(
            models.Payment.order_id == callback_response.order_id
        ).first()
        
        if not payment:
            logger.error(f"找不到订单: {callback_response.order_id}")
            return False
        
        # ✅ 幂等性检查：防止重复处理回调
        if payment.status == models.PaymentStatus.SUCCESS:
            logger.info(f"订单已处理: {callback_response.order_id}，跳过重复处理")
            return True  # 返回成功，避免支付平台重复回调
        
        try:
            # ✅ 使用事务确保数据一致性
            # 更新支付状态
            if callback_response.status == PaymentStatus.SUCCESS:
                payment.status = models.PaymentStatus.SUCCESS
                payment.transaction_id = callback_response.transaction_id
                payment.callback_data = callback_response.raw_data
                
                # 激活订阅
                self._activate_subscription(payment.user_id)
            
            elif callback_response.status == PaymentStatus.CANCELLED:
                payment.status = models.PaymentStatus.CANCELLED
                payment.callback_data = callback_response.raw_data
            
            self.db.commit()
            logger.info(f"支付回调处理成功: order_id={callback_response.order_id}, status={callback_response.status}")
            return True
            
        except Exception as e:
            self.db.rollback()
            logger.exception(f"处理支付回调失败: {e}")
            return False
    
    async def query_payment_status(self, order_id: str) -> Optional[payment_schemas.PaymentStatusResponse]:
        """
        查询支付状态
        
        Args:
            order_id: 订单ID
            
        Returns:
            Optional[payment_schemas.PaymentStatusResponse]: 支付状态
        """
        # 查找支付记录
        payment = self.db.query(models.Payment).filter(
            models.Payment.order_id == order_id
        ).first()
        
        if not payment:
            return None
        
        # 如果支付状态为待支付，查询最新状态
        if payment.status == models.PaymentStatus.PENDING:
            # 获取支付提供者
            provider = PaymentFactory.get_provider(payment.payment_method.value)
            
            if provider:
                # 查询支付状态
                payment_response = await provider.query_order(order_id)
                
                if payment_response.success:
                    # 更新支付状态
                    updated_status = payment_response.status
                    
                    if updated_status != PaymentStatus(payment.status.value):
                        payment.status = models.PaymentStatus(updated_status.value)
                        self.db.commit()
                        
                        # 如果支付成功，激活订阅
                        if updated_status == PaymentStatus.SUCCESS:
                            self._activate_subscription(payment.user_id)
        
        # 返回状态
        return payment_schemas.PaymentStatusResponse(
            order_id=payment.order_id,
            status=payment_schemas.PaymentStatus(payment.status.value),
            transaction_id=payment.transaction_id
        )
    
    def _activate_subscription(self, user_id: int) -> None:
        """
        激活用户订阅
        
        Args:
            user_id: 用户ID
        """
        # 找到最新的未激活订阅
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
            # 停用现有激活的订阅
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
            
            # 激活新订阅
            subscription.is_active = True
            self.db.commit()
    
    def get_active_subscription(self, user_id: int) -> Optional[payment_schemas.SubscriptionResponse]:
        """
        获取用户活跃订阅
        
        Args:
            user_id: 用户ID
            
        Returns:
            Optional[payment_schemas.SubscriptionResponse]: 订阅信息
        """
        # 查找活跃订阅
        subscription = self.db.query(models.Subscription).filter(
            models.Subscription.user_id == user_id,
            models.Subscription.is_active == True
        ).first()
        
        if not subscription:
            return None
        
        # 返回订阅信息
        return payment_schemas.SubscriptionResponse(
            id=subscription.id,
            user_id=subscription.user_id,
            plan=payment_schemas.SubscriptionPlan(subscription.plan.value),
            billing_cycle=payment_schemas.BillingCycle(subscription.billing_cycle.value),
            start_date=subscription.start_date,
            end_date=subscription.end_date,
            is_active=subscription.is_active,
            auto_renew=subscription.auto_renew,
            created_at=subscription.created_at,
            updated_at=subscription.updated_at
        )
    
    # （原先这里有一个 `get_subscription_plans()`，v4.2 整条删掉。三条理由：
    # ① **零读者**——全仓没有任何端点或调用方用它（`app/api/endpoints/payments.py` 只挂了
    #   create / status/{order_id} / alipay.notify / alipay.return / wechat.notify），
    #   而它带着一整套 `{"monthly": 39.99, ...}` 兜底数字，是同一份价格的**第三个产地**；
    # ② 它的 features 写的是**不存在的卖点**（"多用户协作""批量导出"——团队协作前后端零实现，
    #   "批量导出"那条链路的 `get_exports_dir` 刚在 v4.0 按实测删掉）；
    # ③ 价格对外应该走 `GET /payment/plans`（只有数字、没有编造的功能清单），
    #   档位"该卖什么"由产品定完再加，不由一个没人读的方法代劳。）