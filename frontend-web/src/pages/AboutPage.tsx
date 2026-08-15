import { Link as RouterLink } from 'react-router-dom'
import { Lightbulb, BrainCircuit, ShieldCheck, Users } from 'lucide-react'

/**
 * 关于我们
 * 设计：对齐 DESIGN_STANDARD.md——深色 Apple 玻璃风格（surface/line/ink tokens + 品牌渐变）
 */
const values = [
  {
    icon: <Lightbulb className="w-7 h-7" />,
    title: '创新',
    description:
      '我们不断探索AI技术的前沿，将最新的研究成果应用到产品中，为创作者提供更智能、更高效的写作工具。',
  },
  {
    icon: <BrainCircuit className="w-7 h-7" />,
    title: '专业',
    description:
      '我们的团队由AI专家和文学创作者组成，深入理解创作过程中的需求和痛点，提供专业的解决方案。',
  },
  {
    icon: <ShieldCheck className="w-7 h-7" />,
    title: '安全',
    description:
      '我们重视用户数据的安全和隐私，采用业界领先的加密技术和安全措施，确保您的创作成果得到妥善保护。',
  },
  {
    icon: <Users className="w-7 h-7" />,
    title: '共创',
    description:
      '我们相信通过AI和人类的协作，能够激发更多创作灵感，创造出更优秀的作品。我们致力于构建一个充满活力的创作社区。',
  },
]

const team = [
  {
    name: '张明',
    title: '创始人 & CEO',
    avatar: '/images/team/zhang-ming.jpg',
    description: '前Google AI研究员，拥有10年以上的AI技术研发经验。致力于将AI技术应用于创意写作领域。',
  },
  {
    name: '李华',
    title: '首席技术官',
    avatar: '/images/team/li-hua.jpg',
    description: '斯坦福大学计算机科学博士，专注于自然语言处理和机器学习领域，曾主导多个大型AI项目的研发。',
  },
  {
    name: '王芳',
    title: '产品总监',
    avatar: '/images/team/wang-fang.jpg',
    description: '资深产品经理，有着丰富的用户体验设计经验。曾在多家知名互联网公司担任产品负责人。',
  },
  {
    name: '陈杰',
    title: '内容总监',
    avatar: '/images/team/chen-jie.jpg',
    description: '著名作家，出版过多部畅销小说。对AI辅助创作有着深入的研究和实践经验。',
  },
]

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-[#0d0d0f] text-ink-primary">
      {/* Hero */}
      <section className="pt-24 pb-20 px-6 text-center relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(99,102,241,0.18),transparent_60%)]" />
        <div className="relative max-w-3xl mx-auto">
          <h1 className="text-hero font-semibold tracking-[-0.02em]">关于我们</h1>
          <p className="mt-6 text-lg text-ink-secondary leading-relaxed max-w-2xl mx-auto">
            我们是一群热爱创作的科技极客，致力于用AI技术改变创作的方式，
            让每个人都能轻松创作出优秀的作品。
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
                <h3 className="text-cardTitle font-semibold mb-2">{value.title}</h3>
                <p className="text-sm text-ink-secondary leading-relaxed">{value.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Team */}
      <section className="py-16 px-6">
        <div className="max-w-5xl mx-auto">
          <h2 className="text-center text-section font-semibold tracking-[-0.02em] mb-12">
            核心团队
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {team.map((member) => (
              <div
                key={member.name}
                className="bg-surface-2 border border-line-1 rounded-apple p-6 text-center transition-all duration-300 hover:-translate-y-1 hover:border-line-2 hover:shadow-apple"
              >
                <img
                  src={member.avatar}
                  alt={member.name}
                  className="w-24 h-24 rounded-full object-cover mx-auto mb-4 border border-line-2"
                />
                <h3 className="text-lg font-semibold">{member.name}</h3>
                <p className="text-sm text-brand-400 mt-0.5">{member.title}</p>
                <p className="text-xs text-ink-tertiary leading-relaxed mt-3">{member.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Contact */}
      <section className="py-20 px-6">
        <div className="max-w-md mx-auto text-center">
          <h2 className="text-section font-semibold tracking-[-0.02em]">联系我们</h2>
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
  )
}
