import React from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { useAuthState } from "@/store";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { 
  Card, 
  CardContent, 
  CardDescription, 
  CardHeader, 
  CardTitle 
} from "@/components/ui/card";
import { 
  BrainCircuit, 
  Feather, 
  BookOpen,
  ChevronRight
} from "lucide-react";
import { fadeUp, VIEWPORT_ONCE } from "@/lib/motion";

// 渐变容器
const GradientContainer = ({ className }: { className?: string }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.5 }}
    className={cn(
      "absolute inset-0 pointer-events-none overflow-hidden",
      className
    )}
  >
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-brand-500/20 to-transparent opacity-40" />
    <div className="absolute top-1/4 left-0 w-[400px] h-[400px] rounded-full bg-gradient-radial from-brand-blue/10 to-transparent opacity-30" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-brand-purple/10 to-transparent opacity-20" />
  </motion.div>
);

// 特性卡片
const FeatureCard = ({
  icon,
  title,
  description,
  delay = 0,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  delay?: number;
}) => (
  <motion.div
    initial="hidden"
    whileInView="visible"
    viewport={VIEWPORT_ONCE}
    variants={fadeUp}
    custom={delay}
  >
    <Card className="h-full border-line-1 bg-surface-1 backdrop-blur-sm hover:bg-surface-2 transition-all duration-500 hover:translate-y-[-4px]">
      <CardHeader>
        <div className="w-12 h-12 rounded-lg bg-brand-500/10 flex items-center justify-center mb-2">
          {icon}
        </div>
        <CardTitle className="text-xl text-ink-primary">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <CardDescription className="text-ink-secondary text-sm leading-relaxed">
          {description}
        </CardDescription>
      </CardContent>
    </Card>
  </motion.div>
);

// 特性数据
const features = [
  {
    icon: <Feather size={24} className="text-brand-300" />,
    title: "智能写作助手",
    description:
      "基于先进的AI技术，为您提供专业的写作建议和灵感启发，让创作过程更加流畅。",
  },
  {
    icon: <BrainCircuit size={24} className="text-brand-300" />,
    title: "角色塑造",
    description:
      "深度分析角色性格，生成合理的人物对话和行为，让故事中的每个角色都栩栩如生。",
  },
  {
    icon: <BookOpen size={24} className="text-brand-300" />,
    title: "情节规划",
    description:
      "智能分析故事结构，提供情节发展建议，帮助您构建引人入胜的故事线。",
  },
];

const HomePage: React.FC = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuthState();

  // 处理"开始创作"按钮点击事件（网页端无作品功能，引导登录后使用桌面应用）
  const handleStartCreating = () => {
    if (isAuthenticated) {
      navigate("/");
    } else {
      navigate("/auth/login");
    }
  };

  return (
    <div className="min-h-screen w-full bg-black text-ink-primary">
      {/* 背景渐变 */}
      <GradientContainer />
      
      {/* Hero 部分 */}
      <section className="relative pt-24 md:pt-32 pb-16 md:pb-24">
        <div className="container mx-auto px-4">
          <motion.div
            initial="hidden"
            animate="visible"
            className="text-center max-w-3xl mx-auto"
          >
            <motion.h1
              variants={fadeUp}
              custom={0}
              className="text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] mb-6 bg-brand-gradient bg-clip-text text-transparent"
            >
              让AI为您的创作赋能
            </motion.h1>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="text-lg md:text-2xl text-ink-secondary mb-8 leading-relaxed"
            >
              专业的AI小说创作平台，为您提供智能写作助手、角色塑造、情节规划等功能，
              让您的创作之路更加轻松愉快。
            </motion.p>
            <motion.div
              variants={fadeUp}
              custom={2}
              className="flex flex-col sm:flex-row gap-4 justify-center"
            >
              <Button 
                variant="gradient"
                size="xl"
                onClick={handleStartCreating}
                className="rounded-full w-full sm:w-auto"
              >
                开始创作
                <ChevronRight className="ml-2 h-4 w-4" />
              </Button>
              <Button 
                variant="outline"
                size="xl"
                className="rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white w-full sm:w-auto"
                onClick={() => navigate('/pricing')}
              >
                查看价格
              </Button>
            </motion.div>
          </motion.div>
        </div>
      </section>

      {/* 波浪分隔 */}
      <div className="relative h-24 md:h-32">
        <svg className="absolute w-full h-full" preserveAspectRatio="none" viewBox="0 0 1440 74" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M0 74L60 67.8333C120 61.6667 240 49.3333 360 44.4C480 39.4667 600 41.9333 720 51.8333C840 61.7333 960 79.0667 1080 72.3333C1200 65.6 1320 34.8 1380 19.4L1440 4V0H1380C1320 0 1200 0 1080 0C960 0 840 0 720 0C600 0 480 0 360 0C240 0 120 0 60 0H0V74Z" fill="url(#paint0_linear)" fillOpacity="0.1"/>
          <defs>
            <linearGradient id="paint0_linear" x1="720" y1="0" x2="720" y2="74" gradientUnits="userSpaceOnUse">
              <stop stopColor="#6366F1"/>
              <stop offset="1" stopColor="#6366F1" stopOpacity="0"/>
            </linearGradient>
          </defs>
        </svg>
      </div>

      {/* 特性部分 */}
      <section className="py-16 md:py-24">
        <div className="container mx-auto px-4">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="text-center mb-12"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight mb-4 bg-brand-gradient bg-clip-text text-transparent"
            >
              核心功能
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="text-ink-secondary max-w-2xl mx-auto"
            >
              我们提供全方位的AI辅助创作工具，满足您的不同创作需求
            </motion.p>
          </motion.div>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {features.map((feature, index) => (
              <FeatureCard
                key={feature.title}
                icon={feature.icon}
                title={feature.title}
                description={feature.description}
                delay={index}
              />
            ))}
          </div>
        </div>
      </section>

      {/* 使用流程部分 */}
      <section className="py-16 md:py-24 bg-gradient-to-b from-surface-1 to-black">
        <div className="container mx-auto px-4">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="text-center mb-16"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight mb-4 bg-brand-gradient bg-clip-text text-transparent"
            >
              简单易用的创作流程
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="text-ink-secondary max-w-2xl mx-auto"
            >
              只需几个简单步骤，即可开始AI辅助创作之旅
            </motion.p>
          </motion.div>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 max-w-4xl mx-auto">
            {[
              {
                number: "01",
                title: "创建作品",
                description: "设定基本信息，确定创作方向和目标"
              },
              {
                number: "02",
                title: "构建世界观",
                description: "设计角色、场景和世界规则"
              },
              {
                number: "03",
                title: "开始创作",
                description: "利用AI辅助，将您的创意转化为精彩内容"
              }
            ].map((step, index) => (
              <motion.div
                key={step.number}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="relative"
              >
                <div className="text-5xl font-bold text-brand-500/20 mb-2">{step.number}</div>
                <h3 className="text-xl font-semibold text-ink-primary mb-2">{step.title}</h3>
                <p className="text-ink-secondary">{step.description}</p>
                {index < 2 && (
                  <div className="hidden md:block absolute top-8 right-[-30px] text-brand-500/30">
                    <ChevronRight size={40} />
                  </div>
                )}
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA 部分 */}
      <section className="py-16 md:py-24">
        <div className="container mx-auto px-4">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={fadeUp}
            className="max-w-3xl mx-auto text-center p-8 md:p-12 rounded-appleLg bg-gradient-to-br from-brand-600/30 to-brand-purple/20 border border-line-1 backdrop-blur-sm shadow-glow"
          >
            <h2 className="text-3xl md:text-5xl font-semibold tracking-tight mb-4 text-ink-primary">
              开启您的创作之旅
            </h2>
            <p className="text-ink-secondary mb-8">
              立即注册，体验AI辅助创作的魅力
            </p>
            <Button 
              variant="gradient"
              size="xl"
              className="rounded-full min-w-[180px]"
              onClick={() => navigate('/auth/register')}
            >
              免费注册
            </Button>
          </motion.div>
        </div>
      </section>
    </div>
  );
};

export default HomePage;
