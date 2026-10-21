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
  CardTitle,
} from "@/components/ui/card";
import {
  Sparkles,
  BrainCircuit,
  Feather,
  BookOpen,
  ChevronRight,
  ShieldCheck,
  History,
  Coins,
  MonitorSmartphone,
} from "lucide-react";
import { fadeUp, scaleIn, VIEWPORT_ONCE } from "@/lib/motion";
import { RELEASE_STATUS } from "@/legal/siteLegal";

// 渐变容器（品牌光晕 + 细腻网格纹理）
const GradientContainer = ({ className }: { className?: string }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.3 }}
    className={cn(
      "absolute inset-0 pointer-events-none overflow-hidden",
      className,
    )}
  >
    {/* 顶部点阵网格（径向渐隐） */}
    <div className="absolute inset-x-0 top-0 h-[60vh] bg-grid-dots mask-fade-radial" />
    {/* 品牌光晕 */}
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-brand-500/15 to-transparent opacity-30" />
    <div className="absolute top-1/4 left-0 w-[400px] h-[400px] rounded-full bg-gradient-radial from-brand-blue/10 to-transparent opacity-30" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-brand-purple/10 to-transparent opacity-20" />
  </motion.div>
);

// 眉题徽章
const Eyebrow = ({ children }: { children: React.ReactNode }) => (
  <motion.div variants={fadeUp} custom={0}>
    <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-line-1 bg-surface-2 text-xs md:text-sm text-ink-secondary backdrop-blur">
      <Sparkles size={14} className="text-brand-400" />
      {children}
    </span>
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
    className="h-full"
  >
    <Card className="group relative h-full overflow-hidden border-line-1 bg-surface-1 backdrop-blur-sm transition-all duration-300 hover:border-line-2 hover:bg-surface-2 hover:translate-y-[-4px] hover:shadow-apple">
      {/* hover 光晕 */}
      <div className="pointer-events-none absolute -top-20 -right-20 w-48 h-48 rounded-full bg-brand-500/[0.08] blur-3xl opacity-0 transition-opacity duration-300 group-hover:opacity-100" />
      <CardHeader>
        <div className="w-12 h-12 rounded-xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center mb-2 transition-transform duration-300 group-hover:scale-110">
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

  // "开始创作"按下去必须真到得了那件事。实测网页端没有任何作品功能，桌面端还没有安装包：
  // 未登录就去注册（这一步今天真能完成），已登录就去下载页看桌面端状态。
  // 原先已登录分支的 `navigate("/")` 是停在本页的空转按钮——点了什么都没发生。
  const handleStartCreating = () => {
    navigate(isAuthenticated ? "/download" : "/auth/register");
  };

  return (
    <div className="relative min-h-screen w-full text-ink-primary overflow-hidden">
      {/* 背景渐变 */}
      <GradientContainer />

      {/* Hero 部分 */}
      <section className="relative pt-32 md:pt-44 pb-20 md:pb-32 px-6">
        <motion.div
          initial="hidden"
          animate="visible"
          className="max-w-4xl mx-auto text-center"
        >
          <Eyebrow>AI 驱动的长篇小说创作平台</Eyebrow>
          <motion.h1
            variants={fadeUp}
            custom={1}
            className="mt-8 text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] text-balance bg-brand-gradient bg-clip-text text-transparent"
          >
            让AI为您的创作赋能
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={2}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            专业的AI小说创作平台，为您提供智能写作助手、角色塑造、情节规划等功能，
            让您的创作之路更加轻松愉快。
          </motion.p>
          <motion.div
            variants={fadeUp}
            custom={3}
            className="mt-12 flex flex-col sm:flex-row gap-4 justify-center"
          >
            <Button
              variant="gradient"
              size="xl"
              onClick={handleStartCreating}
              className="group rounded-full w-full sm:w-auto px-8"
            >
              {isAuthenticated ? "看桌面端状态" : "免费注册账号"}
              <ChevronRight className="ml-2 h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5" />
            </Button>
            <Button
              variant="outline"
              size="xl"
              className="rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white w-full sm:w-auto px-8"
              onClick={() => navigate("/pricing")}
            >
              查看价格
            </Button>
          </motion.div>
        </motion.div>
      </section>

      {/* 波浪分隔 */}
      <div className="relative h-24 md:h-32">
        <svg
          className="absolute w-full h-full"
          preserveAspectRatio="none"
          viewBox="0 0 1440 74"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
        >
          <path
            d="M0 74L60 67.8333C120 61.6667 240 49.3333 360 44.4C480 39.4667 600 41.9333 720 51.8333C840 61.7333 960 79.0667 1080 72.3333C1200 65.6 1320 34.8 1380 19.4L1440 4V0H1380C1320 0 1200 0 1080 0C960 0 840 0 720 0C600 0 480 0 360 0C240 0 120 0 60 0H0V74Z"
            fill="url(#paint0_linear)"
            fillOpacity="0.1"
          />
          <defs>
            <linearGradient
              id="paint0_linear"
              x1="720"
              y1="0"
              x2="720"
              y2="74"
              gradientUnits="userSpaceOnUse"
            >
              <stop stopColor="#6366F1" />
              <stop offset="1" stopColor="#6366F1" stopOpacity="0" />
            </linearGradient>
          </defs>
        </svg>
      </div>

      {/* 信任元素区 */}
      <section className="py-10 md:py-14">
        <div className="container mx-auto px-4">
          <div className="flex flex-col sm:flex-row items-center justify-center gap-6 sm:gap-0 sm:divide-x divide-line-1">
            {[
              {
                icon: <ShieldCheck className="h-5 w-5 text-brand-400" />,
                title: "本地优先存储",
                desc: "作品文件存在你自己的电脑上",
              },
              {
                icon: <History className="h-5 w-5 text-brand-400" />,
                title: "版本历史留痕",
                desc: "每一稿都可追溯",
              },
              {
                icon: <Coins className="h-5 w-5 text-brand-400" />,
                title: "上下文压缩与缓存",
                desc: "长篇创作更省 token",
              },
              {
                icon: <MonitorSmartphone className="h-5 w-5 text-brand-400" />,
                title: "桌面端授权登录",
                desc: "与网页端同一个账号",
              },
            ].map((item, index) => (
              <motion.div
                key={item.title}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="flex items-center gap-3 px-8"
              >
                <div className="w-10 h-10 rounded-xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center flex-shrink-0">
                  {item.icon}
                </div>
                <div>
                  <div className="text-sm font-medium text-ink-primary">
                    {item.title}
                  </div>
                  <div className="text-xs text-ink-secondary mt-0.5">
                    {item.desc}
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* 特性部分 */}
      <section className="py-16 md:py-24">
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
              className="text-section font-semibold tracking-tight mb-4 text-balance bg-brand-gradient bg-clip-text text-transparent"
            >
              核心功能
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="text-lg text-ink-secondary max-w-2xl mx-auto"
            >
              我们提供全方位的AI辅助创作工具，满足您的不同创作需求
            </motion.p>
          </motion.div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-8">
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
            className="text-center mb-20"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight mb-4 text-balance bg-brand-gradient bg-clip-text text-transparent"
            >
              简单易用的创作流程
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="text-lg text-ink-secondary max-w-2xl mx-auto"
            >
              只需几个简单步骤，即可开始AI辅助创作之旅
            </motion.p>
          </motion.div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-10 max-w-4xl mx-auto">
            {[
              {
                number: "01",
                title: "创建作品",
                description: "设定基本信息，确定创作方向和目标",
              },
              {
                number: "02",
                title: "构建世界观",
                description: "设计角色、场景和世界规则",
              },
              {
                number: "03",
                title: "开始创作",
                description: "利用AI辅助，将您的创意转化为精彩内容",
              },
            ].map((step, index) => (
              <motion.div
                key={step.number}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="relative text-center"
              >
                <div className="text-6xl md:text-7xl font-semibold tracking-tight bg-gradient-to-b from-white/20 to-white/[0.02] bg-clip-text text-transparent">
                  {step.number}
                </div>
                <h3 className="mt-4 text-xl font-semibold text-ink-primary">
                  {step.title}
                </h3>
                <p className="mt-2 text-ink-secondary">{step.description}</p>
                {index < 2 && (
                  <ChevronRight
                    size={32}
                    className="hidden md:block absolute top-8 -right-6 text-line-3"
                  />
                )}
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA 部分 */}
      <section className="py-16 md:py-24 px-6">
        <div className="container mx-auto">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={scaleIn}
            className="relative max-w-4xl mx-auto rounded-appleLg border border-line-1 bg-gradient-to-b from-brand-600/15 via-gray-950 to-black p-10 md:p-16 text-center overflow-hidden shadow-glow"
          >
            {/* 内部光晕 */}
            <div className="pointer-events-none absolute top-[-40%] left-1/2 -translate-x-1/2 w-[600px] h-[400px] rounded-full bg-brand-600/20 blur-[100px]" />
            <div className="relative">
              <h2 className="text-3xl md:text-5xl font-semibold tracking-tight mb-4 text-balance text-ink-primary">
                开启您的创作之旅
              </h2>
              <p className="text-lg text-ink-secondary mb-10">
                {RELEASE_STATUS.createNote}
              </p>
              <Button
                variant="gradient"
                size="xl"
                className="rounded-full min-w-[200px]"
                onClick={() => navigate("/auth/register")}
              >
                免费注册
              </Button>
            </div>
          </motion.div>
        </div>
      </section>
    </div>
  );
};

export default HomePage;
