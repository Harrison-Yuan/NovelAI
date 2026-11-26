import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Apple,
  Monitor,
  Download,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  BrainCircuit,
  Feather,
  BookOpen,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { fadeUp, scaleIn, VIEWPORT_ONCE } from "@/lib/motion";

/**
 * 发布状态：安装包由**我们自己的下载源**分发（2026-11-25 起不再挂 GitHub Releases），
 * 下载页按平台/架构从 CI 生成的清单里挑直链（见 `lib/desktopRelease`）；
 * 官网自己**不托管**安装包，所以 `RELEASE_STATUS.available` 仍是 false ——
 * 它管的是 `public/downloads/` 这件事，不是"外面有没有包"。
 *
 * 这一页曾把 `/downloads/AINovelEditor-1.0.0-arm64.dmg` 一类路径写死在按钮上，实测：
 * `frontend-web/public/` 这个目录**根本不存在**，整个版本库里 0 个 `.dmg/.exe/.zip`
 * ⇒ 作者点下去必然是 404，而页面、构建、类型检查一声不响（Vite 不解析运行期赋给
 * `window.location.href` 的字符串，所以"链接写了、文件不在"这类病不红任何判据）。
 * 现在按钮上的直链全部来自清单里**真实存在的那几行**，读不到清单就把按钮收成"暂时读不到"
 * （旧形状在这里退回一个发布页外链，而下载源没有那样一个页面可退）；
 * 真要改成官网自助分发，先定的是签名与托管，再把 `available` 翻成 true ——
 * 门禁 `scripts/release_gate.py::web_artifact_link_gaps` 会验站内安装包链接必须有真文件。
 */
import { RELEASE_STATUS } from "@/legal/siteLegal";
import {
  fetchDesktopRelease,
  formatAssetSize,
  pickMacAppleSilicon,
  pickMacIntel,
  pickWindowsInstaller,
  type DesktopRelease,
  type ReleaseFile,
} from "@/lib/desktopRelease";

type PlatformKey = "mac" | "windows";

interface PlatformInfo {
  key: PlatformKey;
  name: string;
  req: string;
  icon: LucideIcon;
  /** 支持的芯片架构（纯说明：选它没有下一步动作，因为现在没有包可下） */
  archs: string[];
}

const platforms: PlatformInfo[] = [
  {
    key: "mac",
    name: "macOS",
    req: "macOS 12.0 及以上",
    icon: Apple,
    archs: ["Apple 芯片", "Intel 芯片"],
  },
  {
    key: "windows",
    name: "Windows",
    req: "Windows 10 / 11（64 位）",
    icon: Monitor,
    archs: ["x64"],
  },
];

/** 根据 UA 自动识别推荐平台 */
const detectPlatform = (): PlatformKey => {
  const ua = navigator.userAgent;
  if (/Macintosh|Mac OS X/i.test(ua)) return "mac";
  return "windows";
};

/**
 * 一个下载按钮。清单还没读到（加载中 / 读不到 / 那一发没有这个架构的包）时
 * **不给链接**，只说一句读不到：这一发没有"退回发布页"可退（下载源上没有那样一个页面），
 * 而留一个点下去 404 的按钮比留一句实话坏得多。
 */
function DownloadButton({
  label,
  file,
}: {
  label: string;
  file: ReleaseFile | null;
}) {
  const size = file ? formatAssetSize(file) : "";
  if (!file) {
    return (
      <Button variant="gradient" className="w-full rounded-full" disabled>
        <Download className="mr-2 h-4 w-4" />
        暂时读不到安装包，请稍后再试
      </Button>
    );
  }
  return (
    <Button asChild variant="gradient" className="w-full rounded-full">
      <a href={file.url} target="_blank" rel="noreferrer">
        <Download className="mr-2 h-4 w-4" />
        {`下载 ${label}${size ? ` · ${size}` : ""}`}
      </a>
    </Button>
  );
}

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
  const recommended = detectPlatform();
  // 最新一版的清单（直链按平台/架构从里面挑）；读不到时按钮收成"暂时读不到"
  const [latest, setLatest] = useState<DesktopRelease | null>(null);

  useEffect(() => {
    let alive = true;
    fetchDesktopRelease().then((release) => {
      if (alive) setLatest(release);
    });
    return () => {
      alive = false;
    };
  }, []);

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
            神作 桌面端
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={2}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            {RELEASE_STATUS.downloadNote}。已为您识别当前系统为
            <span className="text-ink-primary font-medium">
              {recommended === "mac" ? " macOS" : " Windows"}
            </span>
            ；按下面的按钮直接下载对应版本。
          </motion.p>
        </motion.div>
      </section>

      {/* ==================== 平台卡片 ==================== */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-6xl mx-auto">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {platforms.map((platform, index) => {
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
                  <p className="mt-1.5 text-sm text-ink-secondary">
                    {platform.req}
                  </p>

                  {/* 支持架构：纯说明。没有包可下，就不给一个点下去什么都不改的选择器 */}
                  <p className="mt-6 text-xs text-ink-tertiary">
                    支持 {platform.archs.join(" / ")}
                  </p>

                  {/* 直链从清单里挑（见 lib/desktopRelease）：只列 CI 真交出去的那几个文件 */}
                  <div className="mt-8 w-full space-y-2">
                    {platform.key === "mac" ? (
                      <>
                        <DownloadButton
                          label="macOS · Apple 芯片（dmg）"
                          file={pickMacAppleSilicon(latest)}
                        />
                        <DownloadButton
                          label="macOS · Intel 芯片（dmg）"
                          file={pickMacIntel(latest)}
                        />
                      </>
                    ) : (
                      <DownloadButton
                        label="Windows 安装包（exe）"
                        file={pickWindowsInstaller(latest)}
                      />
                    )}
                    {/* 版本号出自清单（CI 从产物写的那一份），不是这里抄的第二个产地；
                        读不到就不报号——报一个凭印象的号等于对着一件没核过的事打保票 */}
                    <p className="pt-1 text-center text-xs text-ink-tertiary">
                      {latest ? (
                        <>
                          最新版本 {latest.version}
                          {latest.tag ? `（${latest.tag}）` : ""} ·{" "}
                          <a
                            href={RELEASE_STATUS.manifestUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="transition-colors hover:text-ink-secondary"
                          >
                            全部文件与 sha256
                          </a>
                        </>
                      ) : (
                        "正在读取安装包清单…"
                      )}
                    </p>
                  </div>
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
              桌面端内置的创作能力
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="mt-5 text-lg text-ink-secondary max-w-2xl mx-auto"
            >
              以下是桌面端已经实现的能力。发布后它们随安装包一起交付，本地优先存储，
              作品数据始终掌握在自己手中。
            </motion.p>
          </motion.div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 md:gap-5">
            {[
              {
                icon: <BrainCircuit className="h-5 w-5 text-brand-300" />,
                title: "AI 写作助手",
                desc: "流式对话续写、写新章与改稿、结构与节奏分析",
              },
              {
                icon: <Feather className="h-5 w-5 text-brand-300" />,
                title: "创作体系管理",
                desc: "角色、伏笔、冲突与世界观一体化管理",
              },
              {
                icon: <BookOpen className="h-5 w-5 text-brand-300" />,
                title: "大纲与思维导图",
                desc: "故事弧与情节点、模板导入、可视化导图",
              },
              {
                icon: <ShieldCheck className="h-5 w-5 text-brand-300" />,
                title: "本地优先存储",
                desc: "作品文件存在你自己的电脑上，每一稿都留版本可追溯",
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
                <p className="text-sm text-ink-secondary leading-relaxed">
                  {item.desc}
                </p>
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
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 max-w-2xl">
              {[
                {
                  name: "macOS",
                  req: "12.0 及以上",
                  note: "Apple 芯片 / Intel",
                },
                { name: "Windows", req: "10 / 11", note: "64 位" },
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
                    <span className="text-sm font-medium text-ink-primary">
                      {item.name}
                    </span>
                  </div>
                  <p className="text-sm text-ink-secondary">{item.req}</p>
                  <p className="text-xs text-ink-tertiary mt-0.5">
                    {item.note}
                  </p>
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
              先把账号建好
            </h2>
            <p className="text-lg text-ink-secondary mb-10 max-w-xl mx-auto">
              {RELEASE_STATUS.createNote}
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
