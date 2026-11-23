/**
 * 对外法律标识的**唯一产地**（v4.4）。
 *
 * 为什么要单独一个文件：这两串字以前只在 `MainLayout.tsx` 的页脚里硬写一次，
 * 而 `RegisterPage.tsx:144` 那句"注册即表示同意 用户协议 和 隐私政策"指向的 `/terms`、
 * `/privacy` **既没有页面也没有路由**——一句对外承诺连着两个没有产地的标识，
 * 是本项目反复清的那一类东西（对外说出去的话，必须能指出它住在哪、谁在维护）。
 *
 * 备案号取自同主体的另一处已公开使用（cosvast 官网页脚 `src/components/Footer/index.jsx:75,83`），
 * 两处一致 ⇒ 有产地。**故意没有照抄它旁边那条公安备案链接**：那条的
 * `recordcode=11000002002068` 是别人的备案号、图标来自字节跳动官网的 CDN，
 * 那是从第三方站点复制留下的痕迹；照抄等于对外写进一个不属于我们的编号。
 * 要补公安备案，得拿我们自己那份号来。
 */
export const LEGAL_ENTITY = {
  /** 页脚署名，与 cosvast 官网页脚的主体一致 */
  name: "星图无疆",
  /** 页脚版权年份区间（沿用现有页脚的形状，不是承诺服务年限） */
  copyrightYears: "2024-2028",
  icp: {
    /** ICP 备案号 */
    number: "蜀ICP备2024080778号-1",
    /** 工信部备案查询页 */
    queryUrl: "https://beian.miit.gov.cn/",
  },
  /**
   * 这两份文本的更新日期。写它是因为政策里"当前版本会怎样"这一节是**实测**出来的，
   * 代码一变这一节就该重写——没有日期的政策没人知道它讲的是哪一天的系统。
   * ⚠️ 改这两份正文**必须同时改这一行**，且有判据钉着（日期不许落后于最后一次改动）：
   *    v4.5 撤掉找回密码入口、v4.6 删掉追踪通路，两次都改了正文，所以它跟着走了两次。
   */
  lastUpdated: "2026-11-23",
} as const;

/** 两份文本的站内路径（封条拿它跟路由表对账：承诺连着的路由必须真存在） */
export const LEGAL_ROUTES = {
  privacy: "/privacy",
  terms: "/terms",
} as const;

/**
 * 对外**可用性状态**的唯一产地（v4.7）。
 *
 * "今天能不能用上这款产品"是一句对外承诺，而它原先在四页里各写各的：
 * 下载页自己写着"桌面端尚未公开发布"（v4.2 那次撤掉三个 404 下载按钮留下的），
 * Features 页却写"免费注册，即刻体验完整的 AI 创作工作流"，Home 页写"立即注册，体验
 * AI 辅助创作的魅力"、"离线开箱即用"——实测：网页端没有任何作品功能（`HomePage.tsx`
 * 那句注释自己承认），桌面端没有任何安装包（`public/` 不存在、版本库 0 个
 * `.dmg/.exe/.zip`）。⇒ 同一件事两种说法，正是门禁抓的那类互相打脸。
 *
 * 形状沿用下载页已有的那份：`available: false` 是事实位，文案是它的展示。
 * ⚠️ 开放注册以外的形态（网页端工作区、可下载的包）时改这一处，各页跟着走；
 *    有判据钉着：`test_release_gate.py::test_the_availability_story_has_exactly_one_origin`。
 */
const GITHUB_REPO = "Harrison-Yuan/NovelAI-public";

export const RELEASE_STATUS = {
  /**
   * 官网**自助托管**的安装包（`public/downloads/`）有没有。
   *
   * 今天是 false：安装包由 GitHub Releases 分发，下载页给的是外链（`downloadUrl`）。
   * 这两件事刻意分开记 —— 「官网有没有包可下载」与「包在不在我们的服务器上」不是同一件事。
   * 翻成 true 之前必须先有 `public/downloads/` 里的包与签名，判据钉着
   * （`test_release_gate.py::test_the_availability_story_has_exactly_one_origin`）。
   */
  available: false,
  /** GitHub 仓库：发布页与 API 的唯一产地（下载页按平台从这里挑资产） */
  repo: GITHUB_REPO,
  /** 安装包的对外分发地址：GitHub Releases 的最新一版（四平台资产都在那一页） */
  downloadUrl: `https://github.com/${GITHUB_REPO}/releases/latest`,
  /** 下载页：安装包这一件事 */
  downloadNote: "安装包在 GitHub Releases 发布，可按系统直接下载",
  /** 各页 CTA：注册这一步现在真能完成，创作要等安装包交付 */
  createNote: "账号现在就能注册；创作在桌面端进行，安装包可从 GitHub Releases 获取",
} as const;
