import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Apple,
  Monitor,
  Terminal,
  Download,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  History,
  BrainCircuit,
  Feather,
  BookOpen,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { fadeUp, scaleIn, VIEWPORT_ONCE } from "@/lib/motion";

/** 当前发布版本（与 frontend-electron/package.json 保持一致） */
const VERSION = "1.0.0";

/**
 * 下载文件约定路径：将构建产物放入 frontend-web/public/downloads/ 即可生效
 * 命名与 electron-builder 输出保持对应
 */
const DOWNLOADS = {
  mac: {
    arm64: `/downloads/AINovelEditor-${VERSION}-arm64.dmg`,
    x64: `/downloads/AINovelEditor-${VERSION}-x64.dmg`,
  },
  windows: {
    x64: `/downloads/AINovelEditor-Setup-${VERSION}.exe`,
  },
  linux: {
    appimage: `/downloads/AINovelEditor-${VERSION}.AppImage`,
    deb: `/downloads/AINovelEditor-${VERSION}-amd64.deb`,
  },
} as const;

type PlatformKey = "mac" | "windows" | "linux";
type ArchKey = string;

interface PlatformInfo {
  key: PlatformKey;
  name: string;
  req: string;
  icon: LucideIcon;
  archs: { key: ArchKey; label: string }[];
  /** 各架构下载地址 */
  url: (arch: ArchKey) => string;
}

const platforms: PlatformInfo[] = [
  {
    key: "mac",
    name: "macOS",
    req: "macOS 12.0 及以上",
    icon: Apple,
    archs: [
      { key: "arm64", label: "Apple 芯片" },
      { key: "x64", label: "Intel 芯片" },
    ],
    url: (arch) => DOWNLOADS.mac[arch as keyof typeof DOWNLOADS.mac],
  },
  {
    key: "windows",
    name: "Windows",
    req: "Windows 10 / 11（64 位）",
    icon: Monitor,
    archs: [{ key: "x64", label: "x64 安装包" }],
    url: () => DOWNLOADS.windows.x64,
  },
  {
    key: "linux",
    name: "Linux",
    req: "64 位 Linux 发行版",
    icon: Terminal,
    archs: [
      { key: "appimage", label: "AppImage" },
      { key: "deb", label: ".deb 包" },
    ],
    url: (arch) => DOWNLOADS.linux[arch as keyof typeof DOWNLOADS.linux],
  },
];

/** 根据 UA 自动识别推荐平台 */
const detectPlatform = (): PlatformKey => {
  const ua = navigator.userAgent;
  if (/Windows/i.test(ua)) return "windows";
  if (/Macintosh|Mac OS X/i.test(ua)) return "mac";
  return "linux";
};

// 背景容器（品牌光晕 + 网格纹理）
const GradientContainer = () => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.3 }}
    className="absolute inset-0 pointer-events-none overflow-hidden"
  >
    <div className="absolute inset-x-0 top-0 h-[60vh] bg-grid-dots mask-fade-radial" />
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-brand-500/15 to-transparent opacity-30" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-brand-purple/10 to-transparent opacity-20" />
  </motion.div>
);

export default function DownloadPage() {
  const navigate = useNavigate();
  const [selectedArch, setSelectedArch] = useState<Record<PlatformKey, ArchKey>>({
    mac: "arm64",
    windows: "x64",
    linux: "appimage",
  });
  const recommended = detectPlatform();

  return (
    <div className="relative min-h-screen w-full text-ink-primary overflow-hidden">
      <GradientContainer />

      {/* ==================== Hero ==================== */}
      <section className="relative pt-32 md:pt-44 pb-16 md:pb-24 px-6">
        <motion.div
          initial="hidden"
          animate="visible"
          className="max-w-4xl mx-auto text-center"
        >
          <motion.div variants={fadeUp} custom={0}>
            <span className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-line-1 bg-surface-2 text-xs md:text-sm text-ink-secondary backdrop-blur">
              <Download size={14} className="text-brand-400" />
              桌面端 · 本地优先
            </span>
          </motion.div>
          <motion.h1
            variants={fadeUp}
            custom={1}
            className="mt-8 text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] text-balance bg-brand-gradient bg-clip-text text-transparent"
          >
            下载 AINovel Editor
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={2}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            选择您的平台，即刻开始 AI 辅助创作。
            自动识别系统，已为您推荐
            <span className="text-ink-primary font-medium">
              {recommended === "mac" ? " macOS" : recommended === "windows" ? " Windows" : " Linux"}
            </span>
            版本。
          </motion.p>
        </motion.div>
      </section>

      {/* ==================== 平台卡片 ==================== */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-6xl mx-auto">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {platforms.map((platform, index) => {
              const arch = selectedArch[platform.key];
              return (
                <motion.div
                  key={platform.key}
                  initial="hidden"
                  whileInView="visible"
                  viewport={VIEWPORT_ONCE}
                  variants={fadeUp}
                  custom={index}
                  className="group relative flex flex-col rounded-apple border border-line-1 bg-surface-1 p-8 backdrop-blur-sm transition-all duration-300 hover:border-line-2 hover:bg-surface-2 hover:translate-y-[-4px] hover:shadow-apple"
                >
                  {/* 推荐角标 */}
                  {recommended === platform.key && (
                    <span className="absolute top-5 right-5 text-[10px] font-medium tracking-wider uppercase px-2.5 py-1 rounded-full bg-brand-500/15 text-brand-300 border border-brand-400/20">
                      推荐
                    </span>
                  )}

                  <div className="w-12 h-12 rounded-xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center mb-5 transition-transform duration-300 group-hover:scale-110">
                    <platform.icon className="h-6 w-6 text-brand-300" />
                  </div>
                  <h3 className="text-cardTitle font-semibold tracking-tight text-ink-primary">
                    {platform.name}
                  </h3>
                  <p className="mt-1.5 text-sm text-ink-secondary">{platform.req}</p>

                  {/* 架构选择 */}
                  <div className="mt-6 flex flex-wrap gap-2">
                    {platform.archs.map((a) => (
                      <button
                        key={a.key}
                        type="button"
                        onClick={() =>
                          setSelectedArch((prev) => ({ ...prev, [platform.key]: a.key }))
                        }
                        className={cn(
                          "px-3 py-1.5 rounded-full text-xs font-medium border transition-colors duration-200",
                          arch === a.key
                            ? "bg-brand-500/15 border-brand-400/30 text-brand-300"
                            : "border-line-2 text-ink-secondary hover:text-ink-primary hover:border-line-3"
                        )}
                      >
                        {a.label}
                      </button>
                    ))}
                  </div>

                  {/* 下载按钮 */}
                  <Button
                    variant="gradient"
                    size="lg"
                    className="mt-8 w-full rounded-full"
                    onClick={() => (window.location.href = platform.url(arch))}
                  >
                    <Download className="mr-2 h-4 w-4" />
                    下载 {platform.name} 版
                  </Button>
                  <p className="mt-3 text-center text-xs text-ink-tertiary">
                    v{VERSION} · {platform.archs.find((a) => a.key === arch)?.label}
                  </p>
                </motion.div>
              );
            })}
          </div>
        </div>
      </section>

      {/* ==================== 桌面端能力 ==================== */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-6xl mx-auto">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="text-center mb-16"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight text-balance bg-brand-gradient bg-clip-text text-transparent"
            >
              下载即享完整创作能力
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="mt-5 text-lg text-ink-secondary max-w-2xl mx-auto"
            >
              桌面端内置全部创作模块，本地优先存储，作品数据始终掌握在自己手中。
            </motion.p>
          </motion.div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
            {[
              {
                icon: <BrainCircuit className="h-5 w-5 text-brand-300" />,
                title: "AI 写作助手",
                desc: "流式对话续写、章节草稿、分析报告与一致性检查",
              },
              {
                icon: <Feather className="h-5 w-5 text-brand-300" />,
                title: "创作体系管理",
                desc: "角色、伏笔、冲突与世界观一体化管理",
              },
              {
                icon: <BookOpen className="h-5 w-5 text-brand-300" />,
                title: "大纲与思维导图",
                desc: "章节细纲、模板与可视化导图高效规划",
              },
              {
                icon: <ShieldCheck className="h-5 w-5 text-brand-300" />,
                title: "本地优先存储",
                desc: "数据不出本机，版本历史每一稿都可追溯",
              },
            ].map((item, index) => (
              <motion.div
                key={item.title}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="group rounded-3xl border border-line-1 bg-surface-1 p-7 transition-all duration-300 hover:border-line-2 hover:bg-surface-2"
              >
                <div className="w-11 h-11 rounded-xl bg-brand-500/10 border border-brand-400/20 flex items-center justify-center mb-5 transition-transform duration-300 group-hover:scale-110">
                  {item.icon}
                </div>
                <h3 className="text-lg font-semibold tracking-tight text-ink-primary mb-2">
                  {item.title}
                </h3>
                <p className="text-sm text-ink-secondary leading-relaxed">{item.desc}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* ==================== 系统要求 ==================== */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-4xl mx-auto">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="rounded-appleLg border border-line-1 bg-surface-1 p-8 md:p-12 backdrop-blur-sm"
          >
            <motion.h3
              variants={fadeUp}
              custom={0}
              className="text-2xl font-semibold tracking-tight text-ink-primary mb-8"
            >
              系统要求
            </motion.h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {[
                { name: "macOS", req: "12.0 及以上", note: "Apple 芯片 / Intel" },
                { name: "Windows", req: "10 / 11", note: "64 位" },
                { name: "Linux", req: "主流 64 位发行版", note: "AppImage / .deb" },
              ].map((item, index) => (
                <motion.div
                  key={item.name}
                  initial="hidden"
                  whileInView="visible"
                  viewport={VIEWPORT_ONCE}
                  variants={fadeUp}
                  custom={index + 1}
                  className="flex flex-col"
                >
                  <div className="flex items-center gap-2 text-brand-300 mb-2">
                    <Sparkles size={14} />
                    <span className="text-sm font-medium text-ink-primary">{item.name}</span>
                  </div>
                  <p className="text-sm text-ink-secondary">{item.req}</p>
                  <p className="text-xs text-ink-tertiary mt-0.5">{item.note}</p>
                </motion.div>
              ))}
            </div>
          </motion.div>
        </div>
      </section>

      {/* ==================== CTA ==================== */}
      <section className="relative px-6 pb-28 md:pb-40">
        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={VIEWPORT_ONCE}
          variants={scaleIn}
          className="relative max-w-4xl mx-auto rounded-appleLg border border-line-1 bg-gradient-to-b from-brand-600/15 via-gray-950 to-black p-10 md:p-16 text-center overflow-hidden shadow-glow"
        >
          <div className="pointer-events-none absolute top-[-40%] left-1/2 -translate-x-1/2 w-[600px] h-[400px] rounded-full bg-brand-600/20 blur-[100px]" />
          <div className="relative">
            <h2 className="text-3xl md:text-5xl font-semibold tracking-tight mb-4 text-balance text-ink-primary">
              下载后即可开始创作
            </h2>
            <p className="text-lg text-ink-secondary mb-10 max-w-xl mx-auto">
              免费注册账号，登录桌面端即可体验完整的 AI 创作工作流。
            </p>
            <Button
              variant="gradient"
              size="xl"
              className="rounded-full min-w-[200px]"
              onClick={() => navigate("/auth/register")}
            >
              免费注册
              <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
          </div>
        </motion.div>
      </section>
    </div>
  );
}
