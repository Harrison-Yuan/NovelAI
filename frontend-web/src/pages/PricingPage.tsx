import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { PricingCard, type PricingPlan } from "@/components/ui/pricing-card";
import { fadeUp, scaleIn, VIEWPORT_ONCE } from "@/lib/motion";
import { getPlanPrices } from "@/api/payment";

/**
 * 页面上的**文案**（标题、描述、功能清单、按钮）住在这里；
 * **价格不住在这里**（v4.2）：以前这里硬编码了一份 49/39、199/159，
 * 付款页又硬编码了 49/468、199/1908，后端 `PLAN_PRICES` 是第三份 39.99/399.99
 * ⇒ 三个产地，而最终收多少钱由 URL 上的 `?amount=` 说了算。
 * 现在金额只有一个产地：`GET /payment/plans`。取不到价格就宁可空着，不"先写一个数"。
 * ⚠️ 下面那份 features 清单里的额度/知识图谱/团队协作等**还没有对应实现**，
 * 属上线清单 L1-1"把卖点定真"那一格——本轮只统一价格产地，文案没动。
 */
interface PlanCopy {
  id: string;
  title: string;
  description: string;
  features: string[];
  buttonText: string;
  buttonVariant: "default" | "outline" | "gradient";
  highlighted?: boolean;
}

const planCopy: PlanCopy[] = [
  {
    id: "free",
    title: "免费版",
    description: "适合个人尝试和轻度使用",
    features: [
      "每月5000字AI写作额度",
      "基础写作建议",
      "角色与场景管理",
      "伏笔与冲突管理",
      "本地项目存储",
    ],
    buttonText: "开始使用",
    buttonVariant: "outline",
  },
  {
    id: "pro",
    title: "专业版",
    description: "适合专业作家和创作团队",
    features: [
      "每月50000字AI写作额度",
      "高级写作建议与分析",
      "无限角色、伏笔、冲突与世界观",
      "大纲生成与思维导图",
      "版本历史管理",
      "知识图谱",
      "快速起名工具",
    ],
    buttonText: "升级专业版",
    buttonVariant: "gradient",
    highlighted: true,
  },
  {
    id: "enterprise",
    title: "企业版",
    description: "适合出版社和大型创作团队",
    features: [
      "每月200000字AI写作额度",
      "专业版全部功能",
      "深度数据分析报告",
      "自定义类型与文风",
      "AI 一致性检查",
    ],
    buttonText: "联系我们",
    buttonVariant: "outline",
  },
];

const faqItems = [
  {
    question: "如何选择合适的方案？",
    answer:
      "根据您的创作需求和使用频率选择。如果您是初次尝试，可以先使用免费版；对于经常创作的用户，推荐选择专业版以获得更多功能和配额。",
  },
  {
    question: "可以随时更改方案吗？",
    answer:
      "是的，您可以随时升级或降级您的方案。升级后立即生效，降级将在当前计费周期结束后生效。",
  },
  {
    question: "超出写作额度怎么办？",
    answer:
      "您可以选择购买额外的写作额度，或者等待下个月额度重置。我们也提供自定义企业方案，可以根据您的需求调整额度。",
  },
  {
    question: "如何获取发票？",
    answer:
      "专业版和企业版用户可以在账单页面申请开具发票。我们支持增值税专用发票和普通发票，一般在申请后3个工作日内开具。",
  },
];

// 背景渐变容器
const GradientContainer = ({ className }: { className?: string }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.5 }}
    className={cn(
      "absolute inset-0 pointer-events-none overflow-hidden",
      className,
    )}
  >
    <div className="absolute inset-x-0 top-0 h-[60vh] bg-grid-dots mask-fade-radial" />
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-brand-500/20 to-transparent opacity-40" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-brand-purple/10 to-transparent opacity-20" />
  </motion.div>
);

export default function PricingPage() {
  const [yearly, setYearly] = useState(false);
  const [prices, setPrices] = useState<Record<
    string,
    Record<string, number>
  > | null>(null);

  useEffect(() => {
    let alive = true;
    getPlanPrices()
      .then((res) => {
        if (alive) setPrices(res.prices);
      })
      .catch(() => {
        // 取不到价格就保持 null：卡片会显式说"价格暂时取不到"，而不是显示一个猜的数。
        if (alive) setPrices(null);
      });
    return () => {
      alive = false;
    };
  }, []);

  const plans: PricingPlan[] = planCopy.map((copy) => ({
    ...copy,
    price: prices?.[copy.id] ?? null,
  }));

  // 年付"省 X%"是从服务端那两个数**算出来的**，不是页面上写死的一句承诺
  //（原先硬写"省20%"，而真实档位是 39.99 / 399.99 ⇒ 约 16.7%，那句话没有任何产地）。
  const proPrice = prices?.pro;
  const yearlySaving =
    proPrice && proPrice.monthly > 0
      ? Math.round((1 - proPrice.yearly / (proPrice.monthly * 12)) * 100)
      : null;

  return (
    <div className="relative min-h-screen w-full text-ink-primary pb-20">
      {/* 背景渐变 */}
      <GradientContainer />

      {/* 头部区域 */}
      <section className="relative pt-32 md:pt-44 pb-20 md:pb-32 px-6">
        <motion.div
          initial="hidden"
          animate="visible"
          className="max-w-4xl mx-auto text-center"
        >
          <motion.h1
            variants={fadeUp}
            custom={0}
            className="text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] bg-brand-gradient bg-clip-text text-transparent"
          >
            选择适合您的方案
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={1}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            我们提供灵活的定价方案，满足不同创作者的需求。
            从个人创作到企业团队，总有一款适合您。
          </motion.p>

          {/* 计费方式切换 */}
          <motion.div
            variants={fadeUp}
            custom={2}
            className="mt-12 flex items-center justify-center gap-4"
          >
            <span
              className={cn(
                "text-sm font-medium transition-colors",
                yearly ? "text-ink-tertiary" : "text-ink-primary",
              )}
            >
              月付
            </span>
            <Switch checked={yearly} onCheckedChange={setYearly} />
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  "text-sm font-medium transition-colors",
                  yearly ? "text-ink-primary" : "text-ink-tertiary",
                )}
              >
                年付
              </span>
              {yearlySaving !== null && yearlySaving > 0 && (
                <span className="text-xs px-2.5 py-1 rounded-full bg-brand-gradient text-white font-medium">
                  省{yearlySaving}%
                </span>
              )}
            </div>
          </motion.div>
        </motion.div>
      </section>

      {/* 定价卡片区域 */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-6xl mx-auto">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-6">
            {plans.map((plan, index) => (
              <PricingCard
                key={plan.title}
                plan={plan}
                yearly={yearly}
                index={index}
              />
            ))}
          </div>
        </div>
      </section>

      {/* 常见问题区域 */}
      <section className="relative px-6 pb-28 md:pb-40">
        <div className="max-w-5xl mx-auto pt-12 border-t border-line-1">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="text-center mb-16"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight bg-brand-gradient bg-clip-text text-transparent"
            >
              常见问题
            </motion.h2>
          </motion.div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5 md:gap-6">
            {faqItems.map((item, index) => (
              <motion.div
                key={item.question}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="rounded-apple border border-line-1 bg-surface-1 p-7 md:p-8 transition-all duration-300 hover:border-line-2 hover:bg-surface-2"
              >
                <h3 className="text-lg font-semibold tracking-tight text-ink-primary mb-2">
                  {item.question}
                </h3>
                <p className="text-sm text-ink-secondary leading-relaxed">
                  {item.answer}
                </p>
              </motion.div>
            ))}
          </div>

          {/* 联系我们按钮 */}
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={scaleIn}
            className="mt-16 text-center"
          >
            <p className="text-ink-secondary mb-4">
              有其他问题? 我们很乐意为您提供帮助
            </p>
            <Button
              variant="outline"
              className="rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white px-8"
              onClick={() => (window.location.href = "/contact")}
            >
              联系我们
            </Button>
          </motion.div>
        </div>
      </section>
    </div>
  );
}
