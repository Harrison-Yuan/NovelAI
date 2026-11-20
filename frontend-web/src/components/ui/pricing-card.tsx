import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "./card";
import { Button } from "./button";
import { cn } from "@/lib/utils";
import { fadeUp, VIEWPORT_ONCE } from "@/lib/motion";

export interface PricingPlan {
  /** 档位 id（`free` / `pro` / `enterprise`）：它就是下单时的 `plan`，
   *  原先这里靠 `plan.title === "专业版" ? "pro" : "enterprise"` 猜——文案一改就下错单。 */
  id: string;
  title: string;
  /** 价格来自服务端 `GET /payment/plans`；**取不到就是 null**（页面宁可空着，不写一个猜的数）。 */
  price: Record<string, number> | null;
  description: string;
  /**
   * 这一档今天实际给到什么——一句实话，不是卖点清单。
   * v4.7 撤掉了原先的 `features: string[]`：那张表按档列着"每月 N 字额度""无限角色"
   * "AI 一致性检查"，而这些在后端**没有判定点也没有实现**（付费不解锁任何东西）。
   * 能力清单搬到了定价页正文里，全站一份；判据要求每一项都能在代码里指出产地
   * （`tests/test_release_gate.py::test_every_pricing_capability_has_a_code_origin`）。
   */
  status: string;
  /** 只有 `action === "register"` 会真画一个按钮，那时这句才用得上。 */
  buttonText?: string;
  /**
   * 这一档今天按下去真能完成的那一步。原先这里是 `"pay"` —— 按钮直连 `/payment` 下单，
   * 而实测付费不解锁任何能力（没有按套餐解锁的判定点、没有额度闸门）：
   * v4.7 撤掉支付引导，`"pay"` 整条删掉。开放升级时先做那个判定点，再把这一位改回去。
   */
  action: "register" | "unavailable";
  buttonVariant: "default" | "outline" | "gradient";
  highlighted?: boolean;
}

/**
 * 不开放升级时展示的那句状态（两个付费档共用一个产地）。
 * 形状沿用下载页：按钮按下去必须真拿得到东西，拿不到就只如实说明状态。
 */
const UPGRADE_UNAVAILABLE =
  "当前不开放升级：付费还不解锁任何能力（见服务条款第 6 节）";

interface PricingCardProps {
  plan: PricingPlan;
  yearly: boolean;
  index: number;
}

export function PricingCard({ plan, yearly, index }: PricingCardProps) {
  const navigate = useNavigate();

  const handleClick = () => {
    navigate("/auth/register");
  };

  return (
    <motion.div
      initial="hidden"
      whileInView="visible"
      viewport={VIEWPORT_ONCE}
      variants={fadeUp}
      custom={index}
      className={cn("h-full", plan.highlighted && "md:scale-105 z-10")}
    >
      <Card
        className={cn(
          "relative h-full overflow-hidden border-line-1 bg-surface-1 backdrop-blur-sm transition-all duration-300 hover:bg-surface-2 hover:translate-y-[-4px] hover:border-line-2 hover:shadow-apple",
          plan.highlighted &&
            "border-brand-500/40 shadow-glow bg-gradient-to-b from-surface-2 to-surface-1",
        )}
      >
        {plan.highlighted && (
          <div className="pointer-events-none absolute top-0 inset-x-0 h-px bg-gradient-to-r from-transparent via-brand-400/60 to-transparent" />
        )}
        <CardHeader
          className={cn(
            "border-b border-line-1 pb-6",
            plan.highlighted && "bg-brand-500/[0.06]",
          )}
        >
          <CardTitle className="text-cardTitle font-semibold tracking-tight text-ink-primary text-center">
            {plan.title}
          </CardTitle>
          <CardDescription className="text-ink-secondary text-center">
            {plan.description}
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-6">
          <div className="flex justify-center items-baseline mb-6">
            {plan.price ? (
              <>
                <span className="text-2xl font-medium text-ink-secondary mr-1">
                  ¥
                </span>
                <span className="text-4xl md:text-5xl font-semibold tracking-tight text-ink-primary">
                  {yearly ? plan.price.yearly : plan.price.monthly}
                </span>
                <span className="text-ink-secondary ml-2">/月</span>
              </>
            ) : (
              <span className="text-sm text-ink-tertiary">
                价格暂时取不到，请稍后刷新
              </span>
            )}
          </div>

          {/*
            一句"这一档今天实际给到什么"。原先这里渲染的是一张带 ✓ 的 features 表，
            按档列着不存在的额度与能力——✓ 号会把一句话变成"已交付"的样子。
          */}
          <p className="text-sm text-ink-tertiary leading-relaxed mb-6 text-center">
            {plan.status}
          </p>
        </CardContent>
        <CardFooter>
          {plan.action === "register" ? (
            <Button
              onClick={handleClick}
              variant={
                plan.buttonVariant === "gradient"
                  ? "gradient"
                  : plan.buttonVariant === "outline"
                    ? "outline"
                    : "default"
              }
              className={cn(
                "w-full rounded-full",
                plan.buttonVariant === "outline" &&
                  "border-line-2 text-white hover:bg-surface-3 hover:text-white",
              )}
            >
              {plan.buttonText}
            </Button>
          ) : (
            // 状态而不是按钮：付费今天还不解锁任何东西，那就不能摆一个会把人带去下单的按钮
            <div className="w-full rounded-full border border-line-2 bg-surface-2 px-4 py-3 text-center text-sm text-ink-secondary">
              {UPGRADE_UNAVAILABLE}
            </div>
          )}
        </CardFooter>
      </Card>
    </motion.div>
  );
}
