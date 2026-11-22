/**
 * 工具入口的**去处**（纯函数，可单测：`npm run test:lib`）
 *
 * 版面调整（v5.0）：最右侧那条 64px 工具条撤掉，工具入口收进标题栏头像左边的一枚
 * 「工具」图标；点开后**编辑区整块换成工具工作台**（左侧纵向 tab + 右侧详情页）。
 * 于是"工具打开在哪"从三档容器变成了三种去处：
 *
 * | 去处 | 判据 | 成员 |
 * |---|---|---|
 * | `docked` 右侧侧栏 | 要与正文**并读**、边写边看的 AI 对话 | 案头 |
 * | `workspace` 工作台页 | 一屏只做一件事的**详情页**（列表↔详情），看的时候人不在正文里 | 大纲 / 角色 / 伏笔 / 设定 / 矛盾 / 模版 / 圈子 |
 * | `dialog` 弹窗 | 独立的**一次性任务**，不需要占任何版面 | 取名 / 关系图谱 |
 *
 * 两条由此派生的规矩：
 *   · **案头与工作台各自独立开关**。工作台是"离开正文去看资料"，案头是"边写边问"，
 *     两件事可以同时成立（开着案头看工作台），所以状态里是两个字段而不是一个"当前工具"。
 *   · **只有工作台自己记 tab**。案头的开合在重启后恢复（作者调好的编辑环境）；
 *     工作台展开与否不恢复 —— 它顶掉的是正文，重启后应该先看见稿子。
 *
 * ⚠️ 「案头」原先对外叫**妙笔**（面板标题甚至写着「妙笔生花」）——那是别人已在公开使用的
 * 功能名与第三方工具名。对外借一个看起来像别人机制的名字，读者会以为我们接的是那家的模型。
 * ⇒ v4.9 改名，本节列表里的 id `ai-assistant` 保持不变（它是历史数据里存着的键）。
 *
 * 新增工具时**必须先在这里定去处**：`toolPanel.test.ts` 的封条直接读
 * `components/layout/ToolWorkspace.tsx` 的 id 清单，漏了定档会被挡下。
 */
/** 工具打开在哪种容器里。 */
export type ToolHome = 'docked' | 'workspace' | 'dialog'

/** 右侧侧栏：与正文并读的常驻内容（当前只有案头） */
export const DOCKED_TOOLS = ['ai-assistant'] as const

/** 工具工作台里的整页详情（纵向 tab 的成员） */
export const WORKSPACE_TOOLS = [
  'outline',
  'characters',
  'foreshadowing',
  'worldbuilding',
  'conflicts',
  'templates',
  'community',
] as const

/** 点一下只开弹窗、不占 tab 也不占版面的一次性任务 */
export const DIALOG_TOOLS = ['quick-name', 'relationship'] as const

const DOCKED: readonly string[] = DOCKED_TOOLS
const WORKSPACE: readonly string[] = WORKSPACE_TOOLS
const DIALOG: readonly string[] = DIALOG_TOOLS

/** 工作台第一次展开时停在哪个 tab。大纲是"看这本书的骨架"，最像进门第一眼。 */
export const DEFAULT_WORKSPACE_TOOL = 'outline'

/**
 * 这个工具该落在哪种容器里。`null` = 它不是一个工具（没开任何东西）。
 *
 * 返回 `null` 而不是抛：开关状态是**可持久化的用户数据**，历史版本里可能存着
 * 一个今天已经不存在的 id。那种情况下什么都不画是对的 —— 为了一个陈旧的 id
 * 让整个应用崩掉，比"那个面板没开"糟得多。
 */
export function toolHome(toolId: string | null | undefined): ToolHome | null {
  if (!toolId) return null
  if (DOCKED.includes(toolId)) return 'docked'
  if (WORKSPACE.includes(toolId)) return 'workspace'
  if (DIALOG.includes(toolId)) return 'dialog'
  return null
}

/** 这个 id 是不是工作台里的一页（决定它能不能当 tab 记住） */
export function isWorkspaceTool(toolId: string | null | undefined): boolean {
  return !!toolId && WORKSPACE.includes(toolId)
}
