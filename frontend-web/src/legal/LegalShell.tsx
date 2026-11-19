import { Link } from "react-router-dom";
import { LEGAL_ENTITY, LEGAL_ROUTES } from "./siteLegal";

/**
 * 两份对外文本（隐私政策 / 服务条款）共用的外壳。
 *
 * 单独一个组件的理由不是"以后可能有第三份"，而是这两页**必须长得一样**：
 * 顶部那行更新日期与主体署名是承诺的一部分（代码一变、日期就得变），
 * 两处手写迟早漂开——漂开的那一份照样对外生效，而没人看得出是哪一份在说话。
 */
export interface LegalSection {
  heading: string;
  /** 每一项是一段。数组而不是整块字符串：段落间距是版式，不该由正文去拼 `\n\n` */
  paragraphs: string[];
}

interface LegalShellProps {
  title: string;
  /** 一句话说明这页约束什么——出现在标题正下方，避免读者靠猜 */
  lead: string;
  sections: LegalSection[];
  /** 另一份文本的路径（两份互相指，注册页那两个链接才不用各自硬写） */
  other: { route: string; label: string };
}

export function LegalShell({ title, lead, sections, other }: LegalShellProps) {
  return (
    <div className="min-h-screen bg-[#0d0d0f] text-ink-primary">
      <article className="max-w-3xl mx-auto px-6 pt-24 pb-28">
        <header className="pb-8 border-b border-line-1">
          <h1 className="text-3xl md:text-4xl font-semibold tracking-tight">
            {title}
          </h1>
          <p className="mt-4 text-ink-secondary leading-relaxed">{lead}</p>
          <p className="mt-6 text-xs text-ink-tertiary">
            运营主体：{LEGAL_ENTITY.name}　·　更新日期：
            {LEGAL_ENTITY.lastUpdated}　·　
            <Link
              to={other.route}
              className="underline hover:text-ink-secondary"
            >
              {other.label}
            </Link>
          </p>
        </header>

        {sections.map((section) => (
          <section key={section.heading} className="mt-10">
            <h2 className="text-lg font-semibold tracking-tight">
              {section.heading}
            </h2>
            {section.paragraphs.map((paragraph, index) => (
              <p
                key={index}
                className="mt-3 text-sm md:text-[15px] leading-relaxed text-ink-secondary"
              >
                {paragraph}
              </p>
            ))}
          </section>
        ))}

        <footer className="mt-14 pt-8 border-t border-line-1 text-xs text-ink-tertiary leading-relaxed">
          <p>
            本页面与站内其余文本共同构成
            {LEGAL_ENTITY.name}
            对使用者的说明；备案信息：
            <a
              href={LEGAL_ENTITY.icp.queryUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="underline hover:text-ink-secondary"
            >
              {LEGAL_ENTITY.icp.number}
            </a>
            。
          </p>
          <p className="mt-2">
            本页讲的是{`"${title}"`}在当前版本里的实际状况。它跟着代码走：
            系统在变，文本也在变，每次改动都会更新上面的日期。
          </p>
        </footer>
      </article>
    </div>
  );
}

/** 默认的另一页指向（两份文本互为对照） */
export const LEGAL_COUNTERPARTS = {
  privacy: { route: LEGAL_ROUTES.terms, label: "服务条款" },
  terms: { route: LEGAL_ROUTES.privacy, label: "隐私政策" },
} as const;
