import { Link as RouterLink } from "react-router-dom";
import { Lightbulb, BrainCircuit, ShieldCheck, Users } from "lucide-react";

/**
 * 关于我们
 * 设计：对齐 DESIGN_STANDARD.md——深色 Apple 玻璃风格（surface/line/ink tokens + 品牌渐变）
 */
const values = [
  {
    icon: <Lightbulb className="w-7 h-7" />,
    title: "创新",
    description:
      "我们不断探索AI技术的前沿，将最新的研究成果应用到产品中，为创作者提供更智能、更高效的写作工具。",
  },
  {
    icon: <BrainCircuit className="w-7 h-7" />,
    title: "专业",
    description:
      "围绕真实写作流程来设计功能：从大纲、角色到版本历史，而不是把一个通用模型套在创作上。",
  },
  {
    icon: <ShieldCheck className="w-7 h-7" />,
    title: "安全",
    description:
      "我们重视用户数据的安全和隐私，采用业界领先的加密技术和安全措施，确保您的创作成果得到妥善保护。",
  },
  {
    icon: <Users className="w-7 h-7" />,
    title: "共创",
    description:
      "我们相信通过AI和人类的协作，能够激发更多创作灵感，创造出更优秀的作品。我们致力于构建一个充满活力的创作社区。",
  },
];

// （原先这里有一份 `team`：四个「成员」张明/李华/王芳/陈杰，履历写着「前Google AI研究员」
// 「斯坦福大学计算机科学博士」「著名作家，出版过多部畅销小说」，头像指向
// `/images/team/*.jpg`——而这个仓库里连 `frontend-web/public/` 都不存在，四张图必然破图。
// v4.2 按用户决定**整段撤掉**：这不只是坏图，是**对外虚构事实**（编造的人与履历挂在官网上）。
// 真要做团队页，需要的是真实姓名与真实经历，那不是我该替你写的东西。）

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-[#0d0d0f] text-ink-primary">
      {/* Hero */}
      <section className="pt-24 pb-20 px-6 text-center relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(99,102,241,0.18),transparent_60%)]" />
        <div className="relative max-w-3xl mx-auto">
          <h1 className="text-hero font-semibold tracking-[-0.02em]">
            关于我们
          </h1>
          <p className="mt-6 text-lg text-ink-secondary leading-relaxed max-w-2xl mx-auto">
            这个项目想做的是用 AI 技术改变创作的方式，
            让每个人都能更容易地把心里的故事写出来。
          </p>
        </div>
      </section>

      {/* Values */}
      <section className="py-16 px-6">
        <div className="max-w-5xl mx-auto">
          <h2 className="text-center text-section font-semibold tracking-[-0.02em] mb-12">
            我们的价值观
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {values.map((value) => (
              <div
                key={value.title}
                className="bg-surface-2 border border-line-1 rounded-apple p-6 transition-all duration-300 hover:-translate-y-1 hover:border-line-2 hover:shadow-apple"
              >
                <div className="w-14 h-14 rounded-full bg-brand-400/15 text-brand-400 flex items-center justify-center mb-4">
                  {value.icon}
                </div>
                <h3 className="text-cardTitle font-semibold mb-2">
                  {value.title}
                </h3>
                <p className="text-sm text-ink-secondary leading-relaxed">
                  {value.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Contact */}
      <section className="py-20 px-6">
        <div className="max-w-md mx-auto text-center">
          <h2 className="text-section font-semibold tracking-[-0.02em]">
            联系我们
          </h2>
          <p className="mt-4 text-ink-secondary leading-relaxed">
            如果您有任何问题或建议，欢迎随时与我们联系。我们期待听到您的声音！
          </p>
          <RouterLink
            to="/contact"
            className="inline-flex items-center mt-8 px-8 py-3.5 rounded-md bg-brand-gradient text-white font-medium transition-opacity hover:opacity-90"
          >
            联系我们
          </RouterLink>
        </div>
      </section>
    </div>
  );
}
