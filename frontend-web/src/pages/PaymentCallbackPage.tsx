import { useState, useEffect } from "react";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { CheckCircle2, XCircle, Loader2, Clock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { scaleIn } from "@/lib/motion";
import {
  getPaymentStatus,
  PaymentStatus as ApiPaymentStatus,
} from "../api/payment";
import { LEGAL_ROUTES } from "@/legal/siteLegal";

/**
 * 支付回调页的三个状态语。v4.7 改口（原先这里也是对外谎的一处）：
 * · 成功那句写着"现在可以享受全部高级功能了！"——付费不解锁任何东西（没有按套餐解锁的判定点），
 *   那句话是在替不存在的东西背书；现在只陈述"这笔订单已记录"，能做什么交回服务条款第 6 节。
 * · 失败那句写着"联系客服获取帮助"——当前版本没有在线客服、工单或已公布的受理邮箱
 *   （服务条款第 8 节自己承认了），所以不指一条不存在的通路。
 * · 成功后的按钮原先写着"开始创作"并 `navigate("/")`：网页端没有创作工作区，
 *   那句话按下去到不了那件事。现在按钮只做它真能做的事：回到首页。
 */

export default function PaymentCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [status, setStatus] = useState<
    "success" | "pending" | "failed" | "loading"
  >("loading");
  const [orderId, setOrderId] = useState("");

  // 从URL中获取支付相关参数
  useEffect(() => {
    // 从URL参数中获取
    const outTradeNo = searchParams.get("out_trade_no") || "";
    if (outTradeNo) {
      setOrderId(outTradeNo);
      checkPaymentStatus(outTradeNo);
    } else {
      // 没有订单号参数，显示失败状态
      setStatus("failed");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // 查询支付状态
  const checkPaymentStatus = async (outTradeNo: string) => {
    try {
      const paymentStatus = await getPaymentStatus(outTradeNo);

      // 根据返回的支付状态设置页面状态
      if (paymentStatus.status === ApiPaymentStatus.SUCCESS) {
        setStatus("success");
      } else if (paymentStatus.status === ApiPaymentStatus.PENDING) {
        setStatus("pending");
        // 若支付状态为处理中，则每5秒查询一次
        setTimeout(() => checkPaymentStatus(outTradeNo), 5000);
      } else {
        setStatus("failed");
      }
    } catch (err) {
      console.error("查询支付状态出错:", err);
      setStatus("failed");
    }
  };

  return (
    <div className="relative flex min-h-screen w-full flex-col items-center justify-center px-4 py-10 overflow-hidden">
      {/* 状态光晕背景 */}
      <div className="pointer-events-none fixed inset-0">
        <div
          className="absolute top-[-10%] left-1/2 -translate-x-1/2 w-[600px] h-[600px] rounded-full blur-[120px]"
          style={{
            background:
              status === "success"
                ? "rgba(34, 197, 94, 0.08)"
                : status === "pending"
                  ? "rgba(250, 204, 21, 0.08)"
                  : status === "failed"
                    ? "rgba(239, 68, 68, 0.08)"
                    : "rgba(99, 102, 241, 0.08)",
          }}
        />
      </div>

      <motion.div
        initial="hidden"
        animate="visible"
        variants={scaleIn}
        className="relative w-full max-w-md rounded-appleLg border border-line-1 bg-surface-1 backdrop-blur-xl p-8 md:p-10 text-center"
      >
        {/* 状态图标 */}
        <div className="flex justify-center mb-6">
          {status === "loading" && (
            <Loader2 className="w-14 h-14 text-brand-400 animate-spin" />
          )}
          {status === "success" && (
            <CheckCircle2 className="w-14 h-14 text-green-400" />
          )}
          {status === "pending" && (
            <Clock className="w-14 h-14 text-yellow-400" />
          )}
          {status === "failed" && (
            <XCircle className="w-14 h-14 text-red-400" />
          )}
        </div>

        <h1 className="text-2xl font-semibold tracking-tight text-ink-primary mb-3">
          {status === "success" && "支付成功"}
          {status === "pending" && "支付处理中"}
          {status === "failed" && "支付失败"}
          {status === "loading" && "正在验证支付状态..."}
        </h1>

        <p className="text-sm text-ink-secondary leading-relaxed mb-8">
          {status === "success" && (
            <>
              支付已完成，这笔订单我们已经记录。这一档当前能做什么、计费与退款怎么处理，写在
              <Link to={LEGAL_ROUTES.terms} className="underline mx-1">
                服务条款第 6 节
              </Link>
              ，这里不复述。
            </>
          )}
          {status === "pending" &&
            "我们正在确认您的支付状态，这可能需要一点时间..."}
          {status === "failed" &&
            "支付未完成，我们没有收到这笔款项。可以稍后重新尝试；当前版本没有在线客服或工单，因此这里不承诺任何响应时限。"}
          {status === "loading" && "请稍候..."}
        </p>

        {/* 操作按钮 */}
        <div className="space-y-3">
          {status === "success" && (
            <Button
              variant="gradient"
              size="xl"
              className="w-full rounded-full"
              onClick={() => navigate("/")}
            >
              回到首页
            </Button>
          )}

          {status === "pending" && (
            <div className="flex items-center justify-center gap-2 text-sm text-ink-secondary mb-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在查询支付结果
            </div>
          )}

          {(status === "pending" || status === "failed") && (
            <>
              {status === "failed" && (
                <Button
                  variant="gradient"
                  size="xl"
                  className="w-full rounded-full"
                  onClick={() => window.history.back()}
                >
                  重新支付
                </Button>
              )}
              <Button
                variant="outline"
                size="xl"
                className="w-full rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white"
                onClick={() => navigate("/pricing")}
              >
                返回定价页
              </Button>
            </>
          )}
        </div>

        {/* 订单信息 */}
        {orderId && (status === "success" || status === "pending") && (
          <div className="mt-6 pt-5 border-t border-line-1">
            <p className="text-xs text-ink-tertiary">订单号: {orderId}</p>
          </div>
        )}
      </motion.div>
    </div>
  );
}
