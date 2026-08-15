import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  Sparkles,
  BrainCircuit,
  Feather,
  BookOpen,
  Globe,
  Network,
  FileText,
  Zap,
  Swords,
  ShieldCheck,
  ChevronRight,
  ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";

/* ==================== 动画预设（苹果式渐进显现） ==================== */
const fadeUp = {
  hidden: { opacity: 0, y: 24 },
  visible: (i: number = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.7, delay: i * 0.08, ease: [0.22, 1, 0.36, 1] as const },
  }),
};

/* ==================== 眉题（eyebrow） ==================== */
const Eyebrow = ({ children }: { children: React.ReactNode }) => (
  <p className="text-xs md:text-sm uppercase tracking-[0.28em] text-indigo-400 font-medium">
    {children}
  </p>
);

/* ==================== 区块标题 ==================== */
const SectionTitle = ({
  eyebrow,
  title,
  subtitle,
}: {
  eyebrow: string;
  title: string;
  subtitle?: string;
}) => (
  <motion.div
    initial="hidden"
    whileInView="visible"
    viewport={{ once: true, margin: "-80px" }}
    className="max-w-3xl mx-auto text-center mb-16 md:mb-24"
  >
    <motion.div variants={fadeUp} custom={0}>
      <Eyebrow>{eyebrow}</Eyebrow>
    </motion.div>
    <motion.h2
      variants={fadeUp}
      custom={1}
      className="mt-5 text-4xl md:text-6xl font-semibold tracking-tight text-white"
    >
      {title}
    </motion.h2>
    {subtitle && (
      <motion.p
        variants={fadeUp}
        custom={2}
        className="mt-6 text-lg md:text-xl text-[#86868b] leading-relaxed"
      >
        {subtitle}
      </motion.p>
    )}
  </motion.div>
);

/* ==================== 大特性卡片（苹果式：图标 + 文案，无边框重留白） ==================== */
const HeroFeature = ({
  icon,
  title,
  description,
  points,
  index,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  points: string[];
  index: number;
}) => (
  <motion.div
    initial="hidden"
    whileInView="visible"
    viewport={{ once: true, margin: "-60px" }}
    variants={fadeUp}
    custom={index}
    className="group relative overflow-hidden rounded-[28px] border border-white/[0.06] bg-gradient-to-b from-white/[0.05] to-white/[0.01] p-8 md:p-12 backdrop-blur-xl transition-all duration-500 hover:border-white/[0.14] hover:from-white/[0.08]"
  >
    {/* 光晕 */}
    <div className="pointer-events-none absolute -top-24 -right-24 w-64 h-64 rounded-full bg-indigo-500/[0.07] blur-3xl transition-opacity duration-500 opacity-0 group-hover:opacity-100" />
    <div className="relative">
      <div className="flex items-start gap-5">
        <div className="flex-shrink-0 w-14 h-14 rounded-2xl bg-indigo-500/10 border border-indigo-400/20 flex items-center justify-center">
          {icon}
        </div>
        <div>
          <h3 className="text-2xl md:text-[28px] font-semibold tracking-tight text-white">
            {title}
          </h3>
          <p className="mt-3 text-base md:text-lg text-[#86868b] leading-relaxed">
            {description}
          </p>
        </div>
      </div>
      <ul className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-3">
        {points.map((point) => (
          <li key={point} className="flex items-center gap-2.5 text-sm md:text-[15px] text-gray-300">
            <span className="w-1 h-1 rounded-full bg-indigo-400 flex-shrink-0" />
            {point}
          </li>
        ))}
      </ul>
    </div>
  </motion.div>
);

/* ==================== 数据 ==================== */
const heroFeatures = [
  {
    icon: <Feather size={26} className="text-indigo-300" />,
    title: "智能写作助手",
    description:
      "基于先进 AI 的实时创作伙伴，在你落笔的每个瞬间提供灵感、建议与续写方向，让灵感不断流。",
    points: ["实时续写与灵感激发", "风格化文风适配", "多轮创作对话"],
  },
  {
    icon: <BrainCircuit size={26} className="text-indigo-300" />,
    title: "角色塑造系统",
    description:
      "七步框架深度刻画角色：身份、渴望、能力与行动冲突，AI 辅助让每个角色拥有独立人格与成长弧线。",
    points: ["七步角色塑造框架", "AI 生成性格特征", "角色一致性检测"],
  },
  {
    icon: <BookOpen size={26} className="text-indigo-300" />,
    title: "情节规划引擎",
    description:
      "从宏观故事弧到章节细纲，智能分析结构节奏与冲突张力，让每一章都紧扣主线、层层递进。",
    points: ["多叙事结构模板", "章节细纲自动生成", "冲突与张力分析"],
  },
];

const gridFeatures = [
  {
    icon: <Globe size={22} className="text-indigo-300" />,
    title: "世界观构建",
    description: "环境、社会、规则与历史体系化设计，AI 校验一致性，让世界真实可信。",
  },
  {
    icon: <Network size={22} className="text-indigo-300" />,
    title: "角色关系图谱",
    description: "可视化角色关系网络，理清人物纠葛，发现隐藏冲突与叙事可能。",
  },
  {
    icon: <FileText size={22} className="text-indigo-300" />,
    title: "章节细纲生成",
    description: "场景、人物、情节、冲突逐层细化，创作前胸有成竹。",
  },
  {
    icon: <Zap size={22} className="text-indigo-300" />,
    title: "AI 内容生成",
    description: "基于细纲生成正文，多风格、多语言，显著提升创作效率。",
  },
  {
    icon: <Swords size={22} className="text-indigo-300" />,
    title: "矛盾体系构建",
    description: "主次冲突、情感线索多层次设计，确保戏剧张力持续在线。",
  },
  {
    icon: <ShieldCheck size={22} className="text-indigo-300" />,
    title: "逻辑检查工具",
    description: "自动发现情节漏洞与行为不一致，给出专业修改建议，保证作品质量。",
  },
];

const steps = [
  { number: "01", title: "创建作品", description: "设定类型与风格，明确创作方向" },
  { number: "02", title: "构建世界", description: "设计世界观、角色与故事结构" },
  { number: "03", title: "AI 创作", description: "借助 AI 将创意转化为精彩内容" },
];

/* ==================== 页面 ==================== */
export default function FeaturesPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen w-full bg-black text-white overflow-hidden">
      {/* 全局背景光晕 */}
      <div className="pointer-events-none fixed inset-0 z-0">
        <div className="absolute top-[-10%] left-1/2 -translate-x-1/2 w-[900px] h-[900px] rounded-full bg-indigo-600/[0.08] blur-[120px]" />
        <div className="absolute top-[40%] left-[-10%] w-[500px] h-[500px] rounded-full bg-purple-600/[0.05] blur-[120px]" />
        <div className="absolute bottom-[-10%] right-[-5%] w-[600px] h-[600px] rounded-full bg-blue-600/[0.05] blur-[120px]" />
      </div>

      <div className="relative z-10">
        {/* ==================== Hero ==================== */}
        <section className="pt-32 md:pt-44 pb-20 md:pb-32 px-6">
          <motion.div
            initial="hidden"
            animate="visible"
            className="max-w-4xl mx-auto text-center"
          >
            <motion.div variants={fadeUp} custom={0}>
              <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-white/10 bg-white/[0.04] text-xs md:text-sm text-gray-300 backdrop-blur">
                <Sparkles size={14} className="text-indigo-400" />
                为创作者而生的 AI 创作平台
              </span>
            </motion.div>
            <motion.h1
              variants={fadeUp}
              custom={1}
              className="mt-8 text-5xl md:text-7xl lg:text-[84px] font-semibold tracking-tight leading-[1.05]"
            >
              让每一个灵感
              <span className="block bg-gradient-to-r from-indigo-400 via-blue-400 to-purple-400 bg-clip-text text-transparent">
                都成为好故事
              </span>
            </motion.h1>
            <motion.p
              variants={fadeUp}
              custom={2}
              className="mt-8 text-lg md:text-2xl text-[#86868b] leading-relaxed max-w-2xl mx-auto"
            >
              从世界观构建、角色塑造到章节生成与逻辑校验，
              一站式 AI 创作工具，陪你完成从构想到成稿的每一程。
            </motion.p>
            <motion.div
              variants={fadeUp}
              custom={3}
              className="mt-12 flex flex-col sm:flex-row gap-4 justify-center"
            >
              <Button
                variant="gradient"
                size="xl"
                onClick={() => navigate("/auth/register")}
                className="rounded-full w-full sm:w-auto px-8"
              >
                免费开始创作
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                size="xl"
                onClick={() => navigate("/pricing")}
                className="rounded-full border-white/15 text-white hover:bg-white/10 hover:text-white w-full sm:w-auto px-8"
              >
                查看价格
              </Button>
            </motion.div>
          </motion.div>
        </section>

        {/* ==================== 核心特性（三大能力） ==================== */}
        <section className="px-6 pb-24 md:pb-32">
          <div className="max-w-6xl mx-auto">
            <SectionTitle
              eyebrow="核心能力"
              title="不只是写作工具"
              subtitle="深度理解创作者的每一步，将 AI 能力嵌入创作全流程。"
            />
            <div className="grid grid-cols-1 md:grid-cols-3 gap-5 md:gap-6">
              {heroFeatures.map((feature, index) => (
                <HeroFeature key={feature.title} {...feature} index={index} />
              ))}
            </div>
          </div>
        </section>

        {/* ==================== 功能矩阵 ==================== */}
        <section className="px-6 pb-24 md:pb-32">
          <div className="max-w-6xl mx-auto">
            <SectionTitle
              eyebrow="完整能力矩阵"
              title="为长篇小说创作而设计"
              subtitle="每一个模块都对应创作者真实的工作流，环环相扣。"
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 md:gap-5">
              {gridFeatures.map((feature, index) => (
                <motion.div
                  key={feature.title}
                  initial="hidden"
                  whileInView="visible"
                  viewport={{ once: true, margin: "-40px" }}
                  variants={fadeUp}
                  custom={index}
                  className="group rounded-3xl border border-white/[0.06] bg-white/[0.02] p-7 md:p-8 transition-all duration-500 hover:border-white/[0.12] hover:bg-white/[0.04]"
                >
                  <div className="w-11 h-11 rounded-xl bg-indigo-500/10 border border-indigo-400/20 flex items-center justify-center mb-5 transition-transform duration-500 group-hover:scale-110">
                    {feature.icon}
                  </div>
                  <h3 className="text-lg font-semibold tracking-tight text-white mb-2">
                    {feature.title}
                  </h3>
                  <p className="text-sm text-[#86868b] leading-relaxed">
                    {feature.description}
                  </p>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        {/* ==================== 创作流程 ==================== */}
        <section className="px-6 pb-24 md:pb-32">
          <div className="max-w-5xl mx-auto">
            <SectionTitle
              eyebrow="创作流程"
              title="三步，开启创作"
              subtitle="极简的工作流，把复杂留给 AI，把灵感留给你。"
            />
            <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
              {steps.map((step, index) => (
                <motion.div
                  key={step.number}
                  initial="hidden"
                  whileInView="visible"
                  viewport={{ once: true, margin: "-40px" }}
                  variants={fadeUp}
                  custom={index}
                  className="relative text-center"
                >
                  <div className="text-6xl md:text-7xl font-semibold tracking-tight bg-gradient-to-b from-white/20 to-white/[0.02] bg-clip-text text-transparent">
                    {step.number}
                  </div>
                  <h3 className="mt-4 text-xl font-semibold text-white">{step.title}</h3>
                  <p className="mt-2 text-[#86868b]">{step.description}</p>
                  {index < steps.length - 1 && (
                    <ChevronRight
                      size={32}
                      className="hidden md:block absolute top-8 -right-6 text-white/15"
                    />
                  )}
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        {/* ==================== CTA ==================== */}
        <section className="px-6 pb-28 md:pb-40">
          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
            className="relative max-w-4xl mx-auto rounded-[32px] border border-white/[0.08] bg-gradient-to-b from-indigo-950/60 via-gray-950 to-black p-10 md:p-16 text-center overflow-hidden"
          >
            <div className="pointer-events-none absolute top-[-40%] left-1/2 -translate-x-1/2 w-[600px] h-[400px] rounded-full bg-indigo-600/20 blur-[100px]" />
            <div className="relative">
              <h2 className="text-3xl md:text-5xl font-semibold tracking-tight text-white">
                现在，开始你的下一部作品
              </h2>
              <p className="mt-6 text-lg text-[#86868b] max-w-xl mx-auto">
                免费注册，即刻体验完整的 AI 创作工作流。
              </p>
              <div className="mt-10 flex flex-col sm:flex-row gap-4 justify-center">
                <Button
                  variant="gradient"
                  size="xl"
                  onClick={() => navigate("/auth/register")}
                  className="rounded-full w-full sm:w-auto px-10"
                >
                  免费注册
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Button>
                <Button
                  variant="outline"
                  size="xl"
                  onClick={() => navigate("/features")}
                  className="rounded-full border-white/15 text-white hover:bg-white/10 hover:text-white w-full sm:w-auto"
                >
                  了解全部功能
                </Button>
              </div>
            </div>
          </motion.div>
        </section>
      </div>
    </div>
  );
}
