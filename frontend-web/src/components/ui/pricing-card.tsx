import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { Check } from "lucide-react";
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
  features: string[];
  buttonText: string;
  /** 按钮按下真的去做什么。原先这里靠 `buttonText === "联系我们"` 这类**文案匹配**决定跳哪，
   *  改一个字就换一条通路（而那条通路可以是根本不存在的页面）⇒ 动作是行为，不是文案。 */
  action: "register" | "pay";
  buttonVariant: "default" | "outline" | "gradient";
  highlighted?: boolean;
}

interface PricingCardProps {
  plan: PricingPlan;
  yearly: boolean;
  index: number;
}

export function PricingCard({ plan, yearly, index }: PricingCardProps) {
  const navigate = useNavigate();

  const handleClick = () => {
    if (plan.action === "register") {
      navigate("/auth/register");
      return;
    }
    navigate(`/payment?plan=${plan.id}&cycle=${yearly ? "yearly" : "monthly"}`);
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

          <ul className="space-y-3 mb-6">
            {plan.features.map((feature) => (
              <li key={feature} className="flex items-start">
                <Check className="h-5 w-5 text-brand-400 mr-2 mt-0.5 flex-shrink-0" />
                <span className="text-ink-secondary text-sm">{feature}</span>
              </li>
            ))}
          </ul>
        </CardContent>
        <CardFooter>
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
        </CardFooter>
      </Card>
    </motion.div>
  );
}
