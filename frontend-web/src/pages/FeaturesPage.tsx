import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  Sparkles,
  BrainCircuit,
  Feather,
  BookOpen,
  Globe,
  Users,
  FileText,
  Zap,
  Swords,
  ShieldCheck,
  ChevronRight,
  ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { fadeUp, scaleIn, VIEWPORT_ONCE } from "@/lib/motion";
import { RELEASE_STATUS } from "@/legal/siteLegal";

/* ==================== 眉题（eyebrow） ==================== */
const Eyebrow = ({ children }: { children: React.ReactNode }) => (
  <p className="text-eyebrow uppercase text-brand-400 font-medium">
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
    viewport={VIEWPORT_ONCE}
    className="max-w-3xl mx-auto text-center mb-16 md:mb-24"
  >
    <motion.div variants={fadeUp} custom={0}>
      <Eyebrow>{eyebrow}</Eyebrow>
    </motion.div>
    <motion.h2
      variants={fadeUp}
      custom={1}
      className="mt-5 text-section font-semibold tracking-tight text-ink-primary"
    >
      {title}
    </motion.h2>
    {subtitle && (
      <motion.p
        variants={fadeUp}
        custom={2}
        className="mt-6 text-lg md:text-xl text-ink-secondary leading-relaxed"
      >
        {subtitle}
      </motion.p>
    )}
  </motion.div>
);

/* ==================== 大特性卡片 ==================== */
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
    viewport={VIEWPORT_ONCE}
    variants={fadeUp}
    custom={index}
    className="group relative overflow-hidden rounded-apple border border-line-1 bg-gradient-to-b from-surface-2 to-surface-1 p-8 md:p-12 backdrop-blur-xl transition-all duration-300 hover:border-line-2 hover:from-surface-3"
  >
    {/* 光晕 */}
    <div className="pointer-events-none absolute -top-24 -right-24 w-64 h-64 rounded-full bg-brand-500/[0.07] blur-3xl transition-opacity duration-300 opacity-0 group-hover:opacity-100" />
    <div className="relative">
      <div className="flex items-start gap-5">
        <div className="flex-shrink-0 w-14 h-14 rounded-2xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center">
          {icon}
        </div>
        <div>
          <h3 className="text-cardTitle font-semibold tracking-tight text-ink-primary">
            {title}
          </h3>
          <p className="mt-3 text-base md:text-lg text-ink-secondary leading-relaxed">
            {description}
          </p>
        </div>
      </div>
      <ul className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-3">
        {points.map((point) => (
          <li
            key={point}
            className="flex items-center gap-2.5 text-sm md:text-[15px] text-ink-secondary"
          >
            <span className="w-1 h-1 rounded-full bg-brand-400 flex-shrink-0" />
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
    icon: <Feather size={26} className="text-brand-300" />,
    title: "智能写作助手",
    description:
      "基于先进 AI 的实时创作伙伴，在你落笔的每个瞬间提供灵感、建议与续写方向，让灵感不断流。",
    points: ["实时续写与灵感激发", "风格化文风适配", "多轮创作对话"],
  },
  {
    icon: <BrainCircuit size={26} className="text-brand-300" />,
    title: "角色与关系",
    description:
      "角色卡、分类与关系由你自己维护；需要时 AI 按内置的角色设计方法论帮你补性格、语言风格与对话区分度。",
    points: [
      "角色卡与分类管理",
      "关系逐条登记在角色卡上",
      "角色现状从章节现算",
    ],
  },
  {
    icon: <BookOpen size={26} className="text-brand-300" />,
    title: "情节规划",
    description:
      "故事弧与事件节点由你落笔，成体系的结构模板可以整份套进空大纲；梳理时 AI 会拆步骤做跨章分析，给出节奏与情绪曲线。",
    points: ["多叙事结构模板", "事件与因果画布", "结构与节奏分析"],
  },
];

const gridFeatures = [
  {
    icon: <Globe size={22} className="text-brand-300" />,
    title: "世界观圣经",
    description:
      "环境、社会、规则与历史逐条登记；AI 从已写章节里提炼设定候选，你确认后才入库。",
  },
  {
    icon: <Users size={22} className="text-brand-300" />,
    title: "人物关系与势力",
    description:
      "人物之间的关系一条条登记在角色卡上，势力的首领与成员同样登记；AI 写作与梳理时能按人、按势力随时查，不靠一张看不过来的图。",
  },
  {
    icon: <FileText size={22} className="text-brand-300" />,
    title: "大纲与画布",
    description:
      "事件、因果边、分组与线在一张画布上摆；现成的结构模板可以整份套进空大纲，再逐条改。",
  },
  {
    icon: <Zap size={22} className="text-brand-300" />,
    title: "AI 成文与改稿",
    description:
      "在对话里让它写新章、改某一段；每改一稿都存版本，动过的地方能逐行回看。",
  },
  {
    icon: <Swords size={22} className="text-brand-300" />,
    title: "冲突体系",
    description: "主次冲突与情感线索分层设计，逐条登记冲突的来龙去脉。",
  },
  {
    icon: <ShieldCheck size={22} className="text-brand-300" />,
    title: "故事状态账本",
    description:
      "角色、地点、物品、势力的现状与未回收伏笔，从章节索引现算；写新章前先对照它。",
  },
];

const steps = [
  {
    number: "01",
    title: "创建作品",
    description: "设定类型与风格，明确创作方向",
  },
  {
    number: "02",
    title: "构建世界",
    description: "设计世界观、角色与故事结构",
  },
  {
    number: "03",
    title: "AI 创作",
    description: "借助 AI 将创意转化为精彩内容",
  },
];

/* ==================== 页面 ==================== */
export default function FeaturesPage() {
  const navigate = useNavigate();

  return (
    <div className="relative min-h-screen w-full text-ink-primary overflow-hidden">
      {/* 全局背景光晕 */}
      <div className="pointer-events-none fixed inset-0 z-0">
        <div className="absolute inset-x-0 top-0 h-[70vh] bg-grid-dots mask-fade-radial" />
        <div className="absolute top-[-10%] left-1/2 -translate-x-1/2 w-[900px] h-[900px] rounded-full bg-brand-600/[0.08] blur-[120px]" />
        <div className="absolute top-[40%] left-[-10%] w-[500px] h-[500px] rounded-full bg-brand-purple/[0.05] blur-[120px]" />
        <div className="absolute bottom-[-10%] right-[-5%] w-[600px] h-[600px] rounded-full bg-brand-blue/[0.05] blur-[120px]" />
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
              <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-line-1 bg-surface-2 text-xs md:text-sm text-ink-secondary backdrop-blur">
                <Sparkles size={14} className="text-brand-400" />
                为创作者而生的 AI 创作平台
              </span>
            </motion.div>
            <motion.h1
              variants={fadeUp}
              custom={1}
              className="mt-8 text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05]"
            >
              让每一个灵感
              <span className="block bg-brand-gradient bg-clip-text text-transparent">
                都成为好故事
              </span>
            </motion.h1>
            <motion.p
              variants={fadeUp}
              custom={2}
              className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
            >
              从世界观登记、角色管理到章节成文与状态账本， 一站式 AI
              创作工具，陪你完成从构想到成稿的每一程。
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
                免费注册账号
                <ArrowRight className="ml-2 h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                size="xl"
                onClick={() => navigate("/pricing")}
                className="rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white w-full sm:w-auto px-8"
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
                  viewport={VIEWPORT_ONCE}
                  variants={fadeUp}
                  custom={index}
                  className="group rounded-3xl border border-line-1 bg-surface-1 p-7 md:p-8 transition-all duration-300 hover:border-line-2 hover:bg-surface-2"
                >
                  <div className="w-11 h-11 rounded-xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center mb-5 transition-transform duration-300 group-hover:scale-110">
                    {feature.icon}
                  </div>
                  <h3 className="text-lg font-semibold tracking-tight text-ink-primary mb-2">
                    {feature.title}
                  </h3>
                  <p className="text-sm text-ink-secondary leading-relaxed">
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
                  {index < steps.length - 1 && (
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

        {/* ==================== CTA ==================== */}
        <section className="px-6 pb-28 md:pb-40">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            variants={scaleIn}
            className="relative max-w-4xl mx-auto rounded-appleLg border border-line-1 bg-gradient-to-b from-brand-600/15 via-gray-950 to-black p-10 md:p-16 text-center overflow-hidden shadow-glow"
          >
            <div className="pointer-events-none absolute top-[-40%] left-1/2 -translate-x-1/2 w-[600px] h-[400px] rounded-full bg-brand-600/20 blur-[100px]" />
            <div className="relative">
              <h2 className="text-3xl md:text-5xl font-semibold tracking-tight text-ink-primary">
                现在，开始你的下一部作品
              </h2>
              <p className="mt-6 text-lg text-ink-secondary max-w-xl mx-auto">
                {RELEASE_STATUS.createNote}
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
                  onClick={() => navigate("/download")}
                  className="rounded-full border-line-2 text-white hover:bg-surface-3 hover:text-white w-full sm:w-auto"
                >
                  看桌面端状态
                </Button>
              </div>
            </div>
          </motion.div>
        </section>
      </div>
    </div>
  );
}
