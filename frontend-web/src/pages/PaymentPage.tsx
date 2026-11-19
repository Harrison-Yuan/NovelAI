import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { fadeUp, VIEWPORT_ONCE } from "@/lib/motion";
import {
  createPayment,
  createIdempotencyKey,
  getPlanPrices,
  PaymentMethod,
  BillingCycle,
  SubscriptionPlan,
} from "../api/payment";

/**
 * 这一页曾经把成交金额**写在 URL 里再发给后端**：
 * `const amount = searchParams.get("amount") || planPrices[plan]?.[cycle] || "0"`，
 * 而 `planPrices` 是页面上自己硬编码的一份价目表（pro 49/468、enterprise 199/1908），
 * 与后端 `PLAN_PRICES`（39.99/399.99）是**两套数字**。后端当时又只在 `amount == 0` 时才用档位价
 * ⇒ `/payment?plan=pro&cycle=yearly&amount=0.01` 就能按 1 分钱买到年费专业版，
 * 订单、回调、账目全都正常——没有任何一处会红。
 * ⇒ 现在这一页**不持有价格**：金额只有一个产地（`GET /payment/plans`），
 * 拿不到价格就宁可什么都不显示，也不"先写一个数占位"。
 */
export default function PaymentPage() {
  const [searchParams] = useSearchParams();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedMethod, setSelectedMethod] = useState<PaymentMethod | "">("");
  const [prices, setPrices] = useState<Record<
    string,
    Record<string, number>
  > | null>(null);
  const [priceError, setPriceError] = useState("");
  // 幂等键在**页面加载时**取一次、整页复用：写成 `createIdempotencyKey()` 放在 handlePayment 里
  // 就是每次点击一个新键 ⇒ 双击/网络重试各下一张订单，幂等当场失效。
  const [idempotencyKey] = useState(createIdempotencyKey);

  // Get parameters from URL
  const plan = (searchParams.get("plan") || "pro") as SubscriptionPlan;
  const cycle = (searchParams.get("cycle") || "monthly") as BillingCycle;

  useEffect(() => {
    let alive = true;
    getPlanPrices()
      .then((res) => {
        if (alive) setPrices(res.prices);
      })
      .catch(() => {
        if (alive) setPriceError("价格暂时取不到，请稍后刷新页面重试");
      });
    return () => {
      alive = false;
    };
  }, []);

  // 金额来自服务端定价表；档位不在表里（free、拼错、没配价）就是 undefined。
  const amount = prices?.[plan]?.[cycle];
  const canPay = amount !== undefined && amount > 0 && !priceError;

  async function handlePayment(method: PaymentMethod) {
    setSelectedMethod(method);
    setLoading(true);
    setError("");

    try {
      // Get the window URL origin for the return URL
      const returnUrl = window.location.origin + "/payment/callback";

      // 使用API客户端创建支付（**不传金额**：服务端按 plan/cycle 定价；键整页复用）
      const paymentData = await createPayment(
        {
          payment_method: method,
          return_url: returnUrl,
          billing_cycle: cycle,
          plan,
        },
        idempotencyKey,
      );

      if (paymentData.payment_url) {
        // Redirect to the payment URL
        window.location.href = paymentData.payment_url;
      } else {
        setError("无法获取支付链接，请稍后再试");
      }
    } catch (err: any) {
      // fetchClient 抛的是 `{success, message, code}` 这种**对象**，不是 Error 实例；
      // 原先写 `err instanceof Error ? err.message : "支付过程中出现错误"` ⇒
      // 后端刚说清楚的那句人话（"这单已经下过了""这个套餐没有定价"）在这里全被换成套话。
      setError(
        typeof err?.message === "string" && err.message
          ? err.message
          : "支付过程中出现错误",
      );
    } finally {
      setLoading(false);
    }
  }

  const payMethods: {
    key: PaymentMethod;
    name: string;
    color: string;
  }[] = [
    { key: PaymentMethod.ALIPAY, name: "支付宝", color: "#1677FF" },
    { key: PaymentMethod.WECHAT, name: "微信支付", color: "#07C160" },
  ];

  return (
    <div className="relative min-h-screen w-full text-ink-primary">
      <div className="mx-auto max-w-6xl px-6 pt-32 md:pt-40 pb-24 md:pb-32">
        {/* 头部 */}
        <motion.div
          initial="hidden"
          animate="visible"
          className="text-center max-w-3xl mx-auto mb-16"
        >
          <motion.h1
            variants={fadeUp}
            custom={0}
            className="text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] bg-brand-gradient bg-clip-text text-transparent"
          >
            完成您的订阅
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={1}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            选择支付方式完成订阅，订阅在支付成功后生效。
          </motion.p>
        </motion.div>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          {/* 订阅详情 */}
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={fadeUp}
            custom={0}
            className="lg:col-span-2 rounded-apple border border-line-1 bg-surface-1 p-8 backdrop-blur-sm"
          >
            <h2 className="text-lg font-semibold tracking-tight text-ink-primary mb-6">
              订阅详情
            </h2>
            <div className="space-y-4">
              <div className="flex justify-between">
                <span className="text-sm text-ink-secondary">套餐类型</span>
                <span className="text-sm text-ink-primary">
                  {plan === "pro"
                    ? "专业版"
                    : plan === "enterprise"
                      ? "企业版"
                      : "未知套餐"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-sm text-ink-secondary">计费周期</span>
                <span className="text-sm text-ink-primary">
                  {cycle === "monthly" ? "月付" : "年付"}
                </span>
              </div>
              <div className="border-t border-line-1 pt-4 flex justify-between items-center">
                <span className="font-medium text-ink-primary">总计</span>
                <div className="text-right">
                  <div className="text-3xl font-semibold tracking-tight text-brand-400">
                    {
                      /* 金额只在拿到服务端定价之后出现；拿不到时这里是一句实话而不是一个猜的数 */
                      amount === undefined
                        ? priceError || "正在获取价格…"
                        : `¥${amount}`
                    }
                  </div>
                  <div className="text-xs text-ink-tertiary">
                    {cycle === "monthly" ? "每月" : "每年"}
                  </div>
                </div>
              </div>
            </div>
          </motion.div>

          {/* 选择支付方式 */}
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={fadeUp}
            custom={1}
            className="lg:col-span-3 rounded-apple border border-line-1 bg-surface-1 p-8 backdrop-blur-sm"
          >
            <h2 className="text-lg font-semibold tracking-tight text-ink-primary mb-6">
              选择支付方式
            </h2>

            {error && (
              <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-3 mb-6">
                <p className="text-sm text-red-400">{error}</p>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {payMethods.map((method) => {
                const selected = selectedMethod === method.key;
                return (
                  <button
                    key={method.key}
                    type="button"
                    disabled={loading || !canPay}
                    onClick={() => handlePayment(method.key)}
                    className={cn(
                      "flex flex-col items-center justify-center gap-3 h-32 rounded-2xl border p-6 transition-all duration-300",
                      "hover:translate-y-[-2px] hover:shadow-apple",
                      selected ? "bg-surface-3" : "bg-surface-2",
                    )}
                    style={{
                      borderColor: selected ? method.color : undefined,
                    }}
                  >
                    <span
                      className="text-3xl leading-none"
                      style={{ color: method.color }}
                    >
                      {method.key === PaymentMethod.ALIPAY ? "支" : "微"}
                    </span>
                    <span className="text-sm font-medium text-ink-primary">
                      {method.name}
                    </span>
                  </button>
                );
              })}
            </div>

            {loading && (
              <div className="flex justify-center items-center gap-2 mt-6 text-sm text-ink-secondary">
                <Loader2 className="h-5 w-5 animate-spin text-brand-400" />
                正在跳转支付...
              </div>
            )}

            {!loading &&
              (priceError || (prices !== null && amount === undefined)) && (
                <div className="mt-6 rounded-xl bg-amber-500/10 border border-amber-500/20 p-3">
                  <p className="text-sm text-amber-400">
                    {priceError || "这个套餐没有可支付的定价，暂时不能下单。"}
                  </p>
                </div>
              )}

            <p className="mt-6 text-center text-xs text-ink-tertiary">
              点击支付按钮后，您将跳转到相应的支付页面完成支付
            </p>
          </motion.div>
        </div>
      </div>
    </div>
  );
}
