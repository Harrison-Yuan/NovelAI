/**
 * 未处置改动的操作条 —— 正文里那些高亮块的控制端
 *
 * 位置在**编辑器顶部**、正文之上：改动是一路往下读的，处理到第 20 处时
 * "全部收下/全部退回"不该已经滚出屏幕。它平时不渲染（账上是空的 = 整条不占位），
 * 有未处置项才出现，所以不改变正常写稿时的版式。
 *
 * 只做控制端：改动本身长在正文原位（见 proposalDecorations.ts），逐处的
 * 收下/退回图标也在那里。这一条管的是批量与定位。
 *
 * 状态那句写的是「AI 改了 N 处 · 尚未处置」：那几处**已经写进正文了**。旧那句"N 处待审"
 * 把这件事说反了 —— "待审"读起来像"你不点它就不会发生"，而今天不点它照样在稿子里待着。
 * 两个批量把手的名字分别说清各自的落点 —— 「全部收下」只销账（一个字都不写），
 * 「全部退回」要写盘（把那几处换回原文）。
 *
 * 这里刻意**不放"审阅模式"开关**（原先是栏尾一个写着"审阅"的勾选框）。它既看不懂
 * 也摸不到：两个字说不出作用范围与后果，而这一条栏只在有未处置项时才渲染 —— 作者把
 * 改动处理完、想"以后别拦我"的时候，恰恰没有任何地方能点。何况它管的是整本书的未来，
 * 摆在"这一批改动"的计数旁边本身就是误导。批量出口这一条栏上就有两个，
 * 不该拿"AI 会不会静默改掉我写好的正文"去换点击数。
 */

import { useCallback } from 'react'
import { Check, ChevronDown, ChevronUp, Loader2, ShieldCheck, Undo2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useEditorStore } from '@/stores/editor.store'
import { selectInlineHunks, useProposalStore } from '@/stores/proposal.store'
import { proposalKey } from '@/components/editor/proposalDecorations'
import { toast } from '@/stores/toast.store'
import { useShortcut } from '@/shortcuts/useShortcut'

/**
 * 批量动作的失败出口。
 *
 * 409 在 store 里已经转成"重新看一遍账目"这种正常状态，不会走到这里；到这里的都是
 * 真的没做完（网络断了、后端 500）。不接住就是 unhandled rejection —— 用户点了
 * "全部退回"却什么都没发生，也不该靠控制台才知道自己那一批只退回去一半。
 */
function runBatch(label: string, fn: () => Promise<void>) {
  return () => {
    fn().catch((e: unknown) =>
      toast.error(`${label}失败：${e instanceof Error ? e.message : String(e)}`)
    )
  }
}

export function ProposalInlineBar() {
  const proposals = useProposalStore((s) => s.proposals)
  const chapterId = useProposalStore((s) => s.chapterId)
  const busyId = useProposalStore((s) => s.busyId)
  const current = useProposalStore((s) => s.current)
  const settledHere = useProposalStore((s) => s.settledHere)
  const setCurrent = useProposalStore((s) => s.setCurrent)
  const settleAll = useProposalStore((s) => s.settleAll)
  const revertAll = useProposalStore((s) => s.revertAll)
  const editor = useEditorStore((s) => s.editor)

  const hunks = selectInlineHunks(proposals, chapterId)
  const total = hunks.length
  const at = hunks.findIndex((h) => h.key === current)

  /**
   * 「全部退回」的射程，以及退不回去时那半句实话。
   *
   * "全部"是个太容易让人以为覆盖整轮的词，而它只管这些还挂在账上的：已收下的那些
   * 销了账，这里既看不见也没有凭据去逆 —— 想反悔只能去版本历史挑 AI 落盘之前的那一版。
   *
   * 更要紧的是章级整批**不是一个大事务**：每一份账各自原子，某一份里有一处退不回去
   * 就整份一字不写、账也原样留着（`blocked` 数的是这种份数）。所以按完按钮必须把
   * 这两个数一起报出来 —— 只说"已退回"，作者会以为整章都回到了原文，
   * 而那几段里 AI 那一版还挂在稿子里，等着下一次 ⌘S 把它钉死。
   */
  const handleRevertAll = useCallback(() => {
    void revertAll()
      .then(({ reverted, blocked }) => {
        if (blocked > 0) {
          toast.warning(
            `已退回 ${reverted} 处；另有 ${blocked} 份退不回去，它们的账仍未处置 —— ` +
              '那几份里 AI 改的字还在正文里，重读这一章再逐处处理',
            6000
          )
        } else if (reverted > 0) {
          toast.success(`已退回 ${reverted} 处，正文已换回原文`)
        }
      })
      .catch((e: unknown) =>
        toast.error(`全部退回失败：${e instanceof Error ? e.message : String(e)}`)
      )
  }, [revertAll])

  const rejectTip =
    `把这 ${total} 处未处置的改动换回原文（会写盘）` +
    (settledHere > 0
      ? `。已收下的 ${settledHere} 处已经销账，不在这一次的射程里 —— ` +
        '收下的字留在稿子里，想反悔只能在下方「版本历史」里挑 AI 落盘之前的那一版'
      : '')

  /**
   * 按**文档位置**决定"下一处"。
   *
   * 账目数组的顺序是产生时间，而用户读文章是从上往下 —— 顺着时间跳会让人
   * 在文中间反复来回。位置只有编辑器解析完才知道，所以现取插件状态里的 ranges。
   */
  const goto = useCallback(
    (delta: number) => {
      if (!editor || total === 0) return
      const ranges = proposalKey.getState(editor.state)?.ranges ?? {}
      const ordered = hunks
        .filter((h) => ranges[h.key])
        .sort((a, b) => ranges[a.key].from - ranges[b.key].from)
      if (ordered.length === 0) return
      const now = ordered.findIndex((h) => h.key === current)
      const next = ordered[(now + delta + ordered.length) % ordered.length]
      setCurrent(next.key)
      const pos = ranges[next.key].from
      const top = editor.view.coordsAtPos(pos).top
      const box = editor.view.dom.getBoundingClientRect()
      // 滚动容器认的是 data-diag="editor-scroll"（NovelEditor 上挂的标记，
      // 开发期 layoutDiag() 也靠它）—— 比再补一层 class 更不易走偏。
      const scroller = editor.view.dom.closest('[data-diag="editor-scroll"]') as HTMLElement | null
      if (scroller) scroller.scrollTop += top - box.top - 120
    },
    [editor, hunks, current, total, setCurrent]
  )

  // 逐处跳转走快捷键：手停在正文里时，"跳到下一处"不该要求先移动鼠标去够按钮。
  // 不加 skipWhenTyping —— 这一套就在编辑器里用，⌘⇧ 组合不会和任何输入冲突。
  useShortcut({
    id: 'editor.proposal-prev',
    combo: 'cmd+shift+[',
    handler: (e) => {
      e.preventDefault()
      goto(-1)
    },
  })
  useShortcut({
    id: 'editor.proposal-next',
    combo: 'cmd+shift+]',
    handler: (e) => {
      e.preventDefault()
      goto(1)
    },
  })

  // 退不回去的改动在这里根本不出现：拉取时后端已把"现文被作者改掉"的那一处摘走
  // （见 GET /chapter/proposals）。作者不需要知道"改动会退不回去"这件事，
  // 更不需要一个按钮去清理自己看不见的东西。
  if (total === 0 && !busyId) return null

  return (
    // 底色刻意不设：外层容器已是 `paper-page`（NovelEditor 根节点），这一条只是压在
    // 稿纸上方的一道同色家具。自己再写一个 bg-* 只会多出一个对不上的灰阶。
    <div className="flex items-center gap-2 border-b border-line-1 px-6 py-1.5 text-[11px]">
      <span className={cn('flex items-center gap-1.5 text-ink-secondary', busyId && 'opacity-60')}>
        {busyId ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
        ) : (
          <ShieldCheck className="h-3.5 w-3.5 text-warning" />
        )}
        <span>
          AI 改了 <span className="font-mono">{total}</span> 处 · 尚未处置
        </span>
      </span>

      {settledHere > 0 && (
        // 摆在"N 处尚未处置"旁边而不是批量按钮旁边：它是状态，不是操作。
        // 这一格的作用是给左边那个数划清分母 —— 「全部退回」管的是这 N 处，
        // 已收下的 K 处不在其中。
        <span
          className="text-ink-tertiary"
          title={
            '这几处你已经点了「收下」：账销了，字留在正文里（「收下」一个字的正文都不写）。' +
            '「全部退回」不再管它们 —— 想反悔请在下方「版本历史」里挑 AI 落盘之前的那一版，' +
            '那一版就是这些字进稿子之前的整章。' +
            '这个数统计的是本次打开本章以来的收存量。'
          }
        >
          已收下 <span className="font-mono">{settledHere}</span> 处
        </span>
      )}

      {total > 0 && (
        <span className="flex items-center gap-0.5">
          <button
            onClick={() => goto(-1)}
            className="rounded p-0.5 text-ink-tertiary transition-colors hover:bg-surface-3 hover:text-ink-primary"
            title="上一处（⌘⇧[）"
          >
            <ChevronUp className="h-3.5 w-3.5" />
          </button>
          <span className="min-w-[3.5rem] text-center font-mono text-ink-tertiary">
            {at >= 0 ? `${at + 1}/${total}` : `—/${total}`}
          </span>
          <button
            onClick={() => goto(1)}
            className="rounded p-0.5 text-ink-tertiary transition-colors hover:bg-surface-3 hover:text-ink-primary"
            title="下一处（⌘⇧]）"
          >
            <ChevronDown className="h-3.5 w-3.5" />
          </button>
        </span>
      )}

      <span className="flex-1" />

      {total > 0 && (
        <>
          <button
            disabled={!!busyId}
            onClick={runBatch('全部收下', settleAll)}
            className="flex h-6 items-center gap-1 rounded bg-primary px-2 font-medium text-primary-foreground transition-opacity hover:bg-primary/90 disabled:opacity-40"
            title={`逐份销掉这 ${total} 处的账（正文一个字都不改）。已收下的不在内 —— 它们早就销过账了`}
          >
            <Check className="h-3 w-3" />
            全部收下
          </button>
          {/* 两个按钮的射程完全一样：都是这 total 处。区别只在落点 ——
              收下只销账，退回要把那几处换回原文（写盘）。落不了地的那一类不会走到
              这里 —— 拉取时后端已经摘走了，作者手上没有需要清理的东西。 */}
          <button
            disabled={!!busyId}
            // 一次请求打完本章节全部未处置项（不逐份循环：回告是按章发的）。
            // 盘上此刻有什么就退什么，所以那份可能已被别处处理掉的也不必在这儿兜 ——
            // 失败会抛出来弹一次提示，成功后一律把退不回去的份数如实报出来。
            onClick={handleRevertAll}
            className="flex h-6 items-center gap-1 rounded border border-line-1 px-2 text-ink-secondary transition-colors hover:bg-surface-3 disabled:opacity-40"
            title={rejectTip}
          >
            <Undo2 className="h-3 w-3" />
            全部退回（{total}）
          </button>
        </>
      )}
    </div>
  )
}

export default ProposalInlineBar
