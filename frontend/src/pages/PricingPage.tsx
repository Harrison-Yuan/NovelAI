import React, { useState } from "react";
import { motion } from "framer-motion";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { PricingCard, type PricingPlan } from "@/components/ui/pricing-card";

const plans: PricingPlan[] = [
  {
    title: "免费版",
    price: {
      monthly: 0,
      yearly: 0,
    },
    description: "适合个人尝试和轻度使用",
    features: [
      "每月5000字AI写作额度",
      "基础写作建议",
      "角色和场景生成",
      "云端存储3个项目",
      "社区支持",
    ],
    buttonText: "开始使用",
    buttonVariant: "outline",
  },
  {
    title: "专业版",
    price: {
      monthly: 49,
      yearly: 39,
    },
    description: "适合专业作家和创作团队",
    features: [
      "每月50000字AI写作额度",
      "高级写作建议和分析",
      "无限角色和场景生成",
      "云端存储无限项目",
      "优先技术支持",
      "高级编辑器功能",
      "团队协作功能",
      "版本管理",
    ],
    buttonText: "升级专业版",
    buttonVariant: "gradient",
    highlighted: true,
  },
  {
    title: "企业版",
    price: {
      monthly: 199,
      yearly: 159,
    },
    description: "适合出版社和大型创作团队",
    features: [
      "每月200000字AI写作额度",
      "企业级API访问",
      "自定义AI模型训练",
      "专属客户经理",
      "高级数据分析",
      "多团队管理",
      "自定义工作流",
      "SLA保障",
    ],
    buttonText: "联系我们",
    buttonVariant: "outline",
  },
];

const faqItems = [
  {
    question: "如何选择合适的方案？",
    answer: "根据您的创作需求和使用频率选择。如果您是初次尝试，可以先使用免费版；对于经常创作的用户，推荐选择专业版以获得更多功能和配额。"
  },
  {
    question: "可以随时更改方案吗？",
    answer: "是的，您可以随时升级或降级您的方案。升级后立即生效，降级将在当前计费周期结束后生效。"
  },
  {
    question: "超出写作额度怎么办？",
    answer: "您可以选择购买额外的写作额度，或者等待下个月额度重置。我们也提供自定义企业方案，可以根据您的需求调整额度。"
  },
  {
    question: "如何获取发票？",
    answer: "专业版和企业版用户可以在账单页面申请开具发票。我们支持增值税专用发票和普通发票，一般在申请后3个工作日内开具。"
  }
];

// 背景渐变容器
const GradientContainer = ({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.5 }}
    className={cn(
      "absolute inset-0 pointer-events-none overflow-hidden",
      className
    )}
    {...props}
  >
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-indigo-500/20 to-transparent opacity-40" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-purple-500/10 to-transparent opacity-20" />
  </motion.div>
);

export default function PricingPage() {
  const [yearly, setYearly] = useState(false);

  return (
    <div className="min-h-screen w-full bg-black text-white pb-20">
      {/* 背景渐变 */}
      <GradientContainer />
      
      {/* 头部区域 */}
      <section className="relative pt-24 md:pt-32 pb-16">
        <div className="container mx-auto px-4">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="text-center max-w-3xl mx-auto"
          >
            <h1 className="text-4xl md:text-5xl font-bold mb-6 bg-gradient-to-r from-blue-400 to-indigo-500 text-transparent bg-clip-text">
              选择适合您的方案
            </h1>
            <p className="text-lg text-gray-400 mb-12 leading-relaxed">
              我们提供灵活的定价方案，满足不同创作者的需求。
              从个人创作到企业团队，总有一款适合您。
            </p>
            
            {/* 计费方式切换 */}
            <div className="flex items-center justify-center gap-4 mb-16">
              <span className={cn(
                "text-sm font-medium transition-colors", 
                yearly ? "text-gray-400" : "text-white"
              )}>
                月付
              </span>
              <Switch
                checked={yearly}
                onCheckedChange={setYearly}
              />
              <div className="flex items-center gap-2">
                <span className={cn(
                  "text-sm font-medium transition-colors", 
                  yearly ? "text-white" : "text-gray-400"
                )}>
                  年付
                </span>
                <span className="text-xs px-2 py-1 rounded bg-gradient-to-r from-blue-500 to-indigo-500 text-white font-medium">
                  省20%
                </span>
              </div>
            </div>
          </motion.div>
        </div>
      </section>
      
      {/* 定价卡片区域 */}
      <section className="relative mb-24">
        <div className="container mx-auto px-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-8">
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
      <section className="relative">
        <div className="container mx-auto px-4 py-12 border-t border-gray-800">
          <motion.div
            initial={{ opacity: 0 }}
            whileInView={{ opacity: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5 }}
            className="text-center mb-12"
          >
            <h2 className="text-3xl md:text-4xl font-bold mb-6 bg-gradient-to-r from-blue-400 to-indigo-500 text-transparent bg-clip-text">
              常见问题
            </h2>
          </motion.div>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-8 max-w-5xl mx-auto">
            {faqItems.map((item, index) => (
              <motion.div
                key={item.question}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.5, delay: index * 0.1 }}
              >
                <h3 className="text-lg font-semibold text-white mb-2">{item.question}</h3>
                <p className="text-gray-400 text-sm leading-relaxed">{item.answer}</p>
              </motion.div>
            ))}
          </div>
          
          {/* 联系我们按钮 */}
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5 }}
            className="mt-16 text-center"
          >
            <p className="text-gray-400 mb-4">
              有其他问题? 我们很乐意为您提供帮助
            </p>
            <Button
              variant="outline"
              className="border-gray-700 text-white hover:bg-gray-800 hover:border-gray-600"
              onClick={() => window.location.href = '/contact'}
            >
              联系我们
            </Button>
          </motion.div>
        </div>
      </section>
    </div>
  );
}