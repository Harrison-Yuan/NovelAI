/**
 * 任务改动卡的判据（纯函数，可单测：`npm run test:lib`）
 *
 * 这个仓的分工是"任何判断都下沉到 lib，JSX 只负责画"。这里尤其重要，因为
 * 界面要说的话决定了作者点下去之前看见什么：
 *
 * 1. **快照存的是"被覆盖掉的那一版"**，所以"退到 v3"不等于"退到第 3 版写完之后"。
 *    措辞必须说"退到那一版"，不能说"撤销第 N 次写入"，后者会误导。
 * 2. `note` 非空 = 没退干净。把它当成功提示画出来，就等于系统骗了一次。
 * 3. 需要确认的章（期间有无法归属的改动）必须点名，且不点明确认就不许发请求。
 *
 * 数据形状的唯一权威在后端 `app/services/chapter/change_task.py`（ChapterImpact /
 * TaskReport / RollbackResult），字段改一处两边要一起动。
 */
import type {
  TaskChangeReport,
  TaskChapterImpact,
  TaskRollbackResult,
  ChapterChange,
} from '@/api/project.api'
import type { TurnView } from '@/types/transcript.types'

/**
 * 会改动稿件正文的工具。
 *
 * 只有这三种碰得到的才在"整体撤回"的射程里：其余工具（读、检索、记账、
 * 改大纲/设定）产生的变化不在章节正文上，这张卡不承诺能退它们。
 * 宁可少画一张卡，也不能画一张"看起来什么都能撤回"的卡。
 */
export const DRAFT_TOOLS: ReadonlySet<string> = new Set([
  'write_file',
  'edit_file',
  'create_chapter',
])

/** 这一轮有没有可能动过稿子（用来决定要不要出现这张卡，不发请求） */
export function turnMayTouchDrafts(turn: TurnView): boolean {
  return turn.nodes.some(
    (n) => n.node_type === 'tool' && DRAFT_TOOLS.has(n.name) && n.state === 'ok'
  )
}

/** 撤回这一章到底是"删掉"还是"退回某一版" —— 只有后端那一个分支判据说得准 */
export function chapterActionLine(chapter: TaskChapterImpact): string {
  const title = `第${chapter.order}章《${chapter.title}》`
  if (chapter.action === 'delete') {
    // 本轮新建的章：它在本轮之前根本不存在，恢复任何一版都还是留着 AI 的稿子
    return `${title} —— 本轮新建，撤回 = 删除整章`
  }
  if (chapter.action === 'restore') {
    if (chapter.already_at_landing) return `${title} —— 已经在这一版上了，不重复写`
    if (!chapter.landing_readable) return `${title} —— 落点快照已丢失，退不了`
    return `${title} —— 退回到 v${chapter.landing_version}（这一轮动手之前那一版）`
  }
  if (chapter.action === 'pending_only') {
    return `${title} —— 磁盘未动，丢弃 ${chapter.pending_proposals.length} 处待审改动`
  }
  return `${title} —— 无影响`
}

/** 需要作者先看清楚的那句话：期间有证不了归属的改动 ⇒ 撤回会连它一起移出正文 */
export function chapterWarningLines(chapter: TaskChapterImpact): string[] {
  const out: string[] = []
  if (chapter.unowned_after_landing.length) {
    out.push(
      `⚠ ${chapter.order} 章在 AI 之后还有无法归属的改动（多半是你自己改的 v${chapter.unowned_after_landing.join('、v')}），退回去会把它们移出正文`
    )
  }
  if (chapter.foreign_after_landing.length) {
    out.push(
      `⚠ ${chapter.order} 章之上还叠着另一次任务的改动（v${chapter.foreign_after_landing.join('、v')}），一起退掉`
    )
  }
  return out
}

/** 确认弹窗的正文：会退掉哪几章、落点在第几版、期间有没有手改 */
export function planText(report: TaskChangeReport): string {
  const touched = report.chapters.filter((c) => c.action !== 'none')
  const lines = touched.map(chapterActionLine)
  const warnings = touched.flatMap(chapterWarningLines)
  const pinned = touched.filter((c) => c.pinned_after_landing.length)
  if (pinned.length) {
    lines.push(
      `（其中 ${pinned.map((c) => c.order).join('、')} 章在这期间定过稿，定稿那几版退回后仍在版本历史里读得回来）`
    )
  }
  const head = `这次任务一共触及 ${touched.length} 章：`
  // 事前告知，而不是事后才说：作者点的是"撤回这次任务"，他有权知道这一按
  // 连 AI 的那段记忆一起清掉 —— 那部分是不可补救的（稿子还能从版本历史捞回来，
  // 模型忘掉的东西捞不回来）。这里不写清，等于把三层里最隐蔽的一层藏进按钮里。
  const voidNote =
    `\n\n同时，第 ${report.turn_seqs.join('、')} 轮的对话会从 AI 的上下文里作废：` +
    '聊天记录一字不动、只是画成已撤回，但 AI 下一轮不再记得这轮说过什么。'
  return [head, ...lines, ...(warnings.length ? ['', '需要先确认：', ...warnings] : [])].join('\n') + voidNote
}

/** 只有"需要确认"的章存在时才该问第二遍 */
export function planNeedsConfirmation(report: TaskChangeReport): boolean {
  return report.summary.needs_confirmation
}

/**
 * 撤回结果怎么说。
 *
 * 规则只有一条：**只要还有东西没退，就不许出现"已撤回"这种完整的成功话**。
 * 判据 6 要防的就是"点了但没退、界面回报成功"。
 */
export function outcomeText(result: TaskRollbackResult): string {
  const parts: string[] = []
  if (result.deleted.length) parts.push(`删除新建章节 ${result.deleted.length} 章`)
  if (result.restored.length) parts.push(`退回 ${result.restored.length} 章`)
  if (result.dropped_proposals.length)
    parts.push(`丢弃待审改动 ${result.dropped_proposals.length} 处`)
  if (result.skipped_unchanged.length)
    parts.push(`${result.skipped_unchanged.length} 章本来就在落点上，未重复写`)

  if (!result.note) {
    return parts.length ? `已撤回：${parts.join('，')}。` : '这次任务没有可撤回的落盘改动。'
  }
  return parts.length
    ? `部分撤回：${parts.join('，')}。\n${result.note}`
    : `没有退回任何一章。\n${result.note}`
}

/**
 * 对话层这一次做了什么 —— 必须单独说，不能混进上面那句计数里。
 *
 * 混在一起会说错两种话：
 *  • 只报"退回 2 章"⇒ 作者以为 AI 还记得这段讨论，接着说"照刚才那个思路"，
 *    而它其实已经把那一轮忘干净了；
 *  • 说成"聊天记录已清除"⇒ 作者以为找不回来了，而记录其实一字未少、只是被划掉。
 * 两种都是"状态错位"，也正是这个功能要解决的那个问题。
 *
 * `later_turns` 只报不猜：不自动连带作废（多删一轮是静默丢东西），
 * 但必须点名 —— 那几轮是写在已经退回的稿子上的，作者要退它们，去那一轮的卡上点。
 *
 * 返回空串 = 这一层什么都没发生，界面不该为它画任何东西。
 */
export function voidText(result: TaskRollbackResult): string {
  const parts: string[] = []
  if (result.voided_turns.length) {
    const which = result.voided_turns.join('、')
    parts.push(
      `第 ${which} 轮已从 AI 的记忆里作废：聊天记录还在（画成已撤回），` +
        '但它下一轮不再记得那轮说过什么'
    )
  }
  if (result.later_turns.length) {
    parts.push(
      `第 ${result.later_turns.join('、')} 轮是写在刚才退掉的那篇稿子上的，` +
        '这次没有一并作废 —— 要连它们一起退回，去那几轮下方的「整体撤回」'
    )
  }
  // 稿子退了、对话却没作废 ⇒ 必须讲。作者的心智模型现在是"撤回=AI 不记得了"，
  // 这时不吭声，他就会接着说"照刚才那个思路"，而 AI 手上那份对话里全是旧稿。
  const landed =
    result.deleted.length + result.restored.length + result.dropped_proposals.length > 0
  if (landed && !result.voided_turns.length) {
    parts.push('这段对话没有作废，AI 下一轮仍然记得它（只有稿子退回了）')
  }
  return parts.join('。\n')
}

/** 结果里还有没退干净的东西吗？有就不能画成一次成功 */
export function outcomeIncomplete(result: TaskRollbackResult): boolean {
  return (
    !!result.note ||
    result.unconfirmed.length > 0 ||
    result.blocked.length > 0 ||
    result.projection_refresh_failed.length > 0
  )
}

// ==================== 变更流视图（§6.8：查看"改了什么"） ====================
//
// 数据源是 `ChapterChange`（后端 task_change_detail 现算的净改动）。这里的判据
// 决定"不点开时那一行说什么"——与撤回计划同一族纪律：空 diff 必须带原因，
// "没有净改动"与"无从比较"与"还没加载"是三种事实，画成同一句话就是撒谎。

/** 一行概要：这一章的净改动怎么说 */
export function flowRowLine(change: ChapterChange): string {
  if (change.kind === 'pending') {
    return `${change.pending_count} 处待审 · 磁盘未动，逐段对比在正文里`
  }
  if (change.kind === 'new_chapter') {
    return `整章新建 · ${change.stats.added} 行`
  }
  if (change.reason === 'baseline_missing') {
    return '动手之前那一版已被淘汰，无从比较'
  }
  if (change.reason === 'unchanged') {
    return '没有净改动（现在就是它动手之前那一版）'
  }
  return `+${change.stats.added} −${change.stats.removed} 行`
}

/** 这一行有没有可展开的内容（没有就别画 affordance——点了开不出东西比没有按钮更糟） */
export function flowRowExpandable(change: ChapterChange): boolean {
  if (change.kind === 'new_chapter') return change.content.trim().length > 0
  if (change.kind === 'pending') return false
  return change.diff.trim().length > 0
}

/**
 * "改动混着你的字"那句话要不要说。
 *
 * 落点之后有过别的写入（手改或别的任务）时，净改动 diff 里必然混着不属这次任务的
 * 改动——判据与撤回确认框同源（overwritten_after = unowned∪foreign）。
 * 不说，作者会把自己的手改当成 AI 写的然后一起退掉；这就是 §6.2 那条"不许静默
 * 抹掉作者手改"在读侧的对应物。
 */
export function flowMixedNote(change: ChapterChange): string {
  if (!change.overwritten_after.length) return ''
  return (
    `⚠ 这次任务之后还有别的写入（v${change.overwritten_after.join('、v')}，` +
    '你的修改或另一次任务）——下面的对比把它们也算进来了'
  )
}

/** 展开区的抬头：三种事实各数各的，不合并成"改动 N 处"这种含糊话 */
export function flowSummary(changes: ChapterChange[]): string {
  const modified = changes.filter((c) => c.kind === 'modified').length
  const created = changes.filter((c) => c.kind === 'new_chapter').length
  const pending = changes.filter((c) => c.kind === 'pending').length
  const parts: string[] = []
  if (modified) parts.push(`改掉 ${modified} 章`)
  if (created) parts.push(`新建 ${created} 章`)
  if (pending) parts.push(`${pending} 章只压着待审`)
  return parts.length ? `这次任务：${parts.join('、')}。` : '这次任务没有触及稿件。'
}
