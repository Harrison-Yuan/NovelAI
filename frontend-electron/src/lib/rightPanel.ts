/**
 * 右侧工具的**形态分类**与开关判据（纯函数，可单测：`npm run test:lib`）
 *
 * 右侧原先是一种形态服务所有内容：推挤面板里塞了 7 个工具，而它们的内容性质差得很远。
 * 于是长出三类形式缺陷（都不是"空间够不够"的问题）：
 *   1. 关闭动作在最远处 —— 面板里 5/6 没有 X，只能跑回最右那条 64px 工具条再点一次；
 *   2. 互斥 + 切换即卸载 —— 切走再切回，搜索词/选中项/滚动位置全丢（分钟级编辑器最痛）；
 *   3. 开关状态不持久 —— 宽度记住了，"开着哪个"没记住。
 * 这里把"用哪种形态"写成一条可复述的规则，而不是逐个面板拍脑袋：
 *
 * | 形态 | 判据 | 成员 |
 * |---|---|---|
 * | `docked` 驻留推挤 | 要与正文**并读**，且是分钟级编辑 | 案头 / 大纲 / 角色 / 伏笔 / 设定 / 矛盾 |
 * | `float` 覆盖浮层 | **用完就关**：查阅、挑选，不需要并读 | 圈子 / 模版 |
 * | `modal` 居中弹窗 | 需要独占空间的**独立任务** | 关系图谱 |
 *
 * ⚠️ 「案头」这一档原先对外叫**妙笔**（面板标题甚至写着「妙笔生花」）——那是别人已在公开使用的
 * 功能名（阅文作家助手的「妙笔 AI」）与第三方工具名（「妙笔生花」）。对外借一个看起来像别人机制的
 * 名字，读者会以为我们接的是那家的模型，与 v4.7 撤掉的那批"引用看起来存在的机制"同族。⇒ v4.9 改名。
 *
 * 矛盾与角色/伏笔/设定同为「圣经列表↔详情」，作者是边写边对照着改的，
 * 属于并读型，所以它跟那三个一起驻留。此处曾把它误判为浮层，见 `DESIGN_STANDARD.md` §10.5。
 *
 * 由此派生的两条规矩，都写在下面的纯函数里：
 *   · **只有驻留面板值得被记住**（`persistedActive`）—— 浮层与弹窗是一次性动作，
 *     重启后自己弹出来是惊吓，不是记忆。
 *   · **点同一个图标 = 收起来**（`nextActive`）—— 这条对所有形态一致，它讲的是作者的心智。
 *
 * ⚠️ 工具栏上还有一个「取名」，它**不在**这张表里：那个入口直接开一个轻弹窗，
 * 从不占用右侧面板，所以它根本不出现在开关状态里（见 `App.handleToolSelect`）。
 */
/** 右侧内容的三种容器形态。判断依据见文件头那张表。 */
export type PanelForm = 'docked' | 'float' | 'modal'

/** 要与正文并读、且会被持续编辑的工具 —— 只有它们保持推挤式驻留 */
export const DOCKED_TOOLS = [
  'ai-assistant',
  'outline',
  'characters',
  'foreshadowing',
  'worldbuilding',
  'conflicts',
] as const

/** 用完就关的工具：查阅与挑选，不需要与正文并读 */
export const FLOAT_TOOLS = ['templates', 'community'] as const

/** 需要独占空间的独立任务 */
export const MODAL_TOOLS = ['relationship'] as const

const DOCKED: readonly string[] = DOCKED_TOOLS
const FLOAT: readonly string[] = FLOAT_TOOLS
const MODAL: readonly string[] = MODAL_TOOLS

/**
 * 这个工具该用哪种容器。`null` = 它不是一个右侧工具（没开任何面板）。
 *
 * 返回 `null` 而不是抛：开关状态是**可持久化的用户数据**，历史版本里可能存着
 * 一个今天已经不存在的 id（某个工具被删掉/改过名）。那种情况下什么都不画是对的 ——
 * 为了一个陈旧的 id 让整个应用崩掉，比"那个面板没开"糟得多。
 * 但"今天在工具栏上的工具必须有归属"这件事**不能靠自觉**，由
 * `rightPanel.test.ts` 里那条封条盯着（它直接读 `RightToolbar.tsx` 的 id 清单）。
 */
export function panelForm(toolId: string | null | undefined): PanelForm | null {
  if (!toolId) return null
  if (DOCKED.includes(toolId)) return 'docked'
  if (FLOAT.includes(toolId)) return 'float'
  if (MODAL.includes(toolId)) return 'modal'
  return null
}

/**
 * 点一下工具图标之后，右侧应该开着哪个。
 *
 * 点的是当前这一个 ⇒ 收起来（null）。这是"再点一下收回"的心智，与顶层开关同一套。
 */
export function nextActive(current: string | null, clicked: string): string | null {
  return current === clicked ? null : clicked
}

/**
 * 这个开关状态值不值得写进 localStorage。
 *
 * **只有驻留面板值得**：浮层（圈子/矛盾/模版）与弹窗（关系图谱）都是一次性动作，
 * 隔一次重启再把它们弹回作者眼前，是打断而不是体贴。宽度早就持久化了
 * （`novel.rightPanelWidth`）—— 那份记住的是"作者把这块版面调成了多宽"，
 * 与"上次开着谁"是两件事，不该一起忘、也不该一起记。
 */
export function persistedActive(active: string | null): string | null {
  return panelForm(active) === 'docked' ? active : null
}
