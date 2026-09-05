/**
 * 审阅操作条 —— 正文里那些红绿块的控制端
 *
 * 位置在**编辑器顶部**、正文之上：改动是一路往下读的，处理到第 20 处时
 * "全保留/全撤回"不该已经滚出屏幕。它平时不渲染（无待审项 = 整条不占位），
 * 有待审项才出现，所以不改变正常写稿时的版式。
 *
 * 只做控制端：改动本身长在正文原位（见 proposalDecorations.ts），逐处的
 * ✓/✕ 也在那里。这一条管的是批量与定位。
 */

import { useCallback } from 'react'
import { Check, ChevronDown, ChevronUp, Loader2, ShieldCheck, Undo2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useEditorStore } from '@/stores/editor.store'
import { countPendingHunks, selectInlineHunks, useProposalStore } from '@/stores/proposal.store'
import { proposalKey } from '@/components/editor/proposalDecorations'
import { toast } from '@/stores/toast.store'
import { useShortcut } from '@/shortcuts/useShortcut'

/**
 * 批量动作的失败出口。
 *
 * 409 在 store 里已经转成"重新审阅"这种正常状态，不会走到这里；到这里的都是
 * 真的没做完（网络断了、后端 500）。不接住就是 unhandled rejection —— 用户点了
 * "全保留"却什么都没发生，也不该靠控制台才知道自己那一批只写进去一半。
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
    const reviewEnabled = useProposalStore((s) => s.reviewEnabled)
    const busyId = useProposalStore((s) => s.busyId)
    const current = useProposalStore((s) => s.current)
    const acceptedHere = useProposalStore((s) => s.acceptedHere)
    const setCurrent = useProposalStore((s) => s.setCurrent)
    const setReviewEnabled = useProposalStore((s) => s.setReviewEnabled)
    const acceptAll = useProposalStore((s) => s.acceptAll)
    const rejectAll = useProposalStore((s) => s.rejectAll)
    const editor = useEditorStore((s) => s.editor)

    const hunks = selectInlineHunks(proposals, chapterId)
    const total = hunks.length
    const conflicts = countPendingHunks(proposals.filter((p) => p.conflict))
    const at = hunks.findIndex((h) => h.key === current)

    /**
     * 撤回按钮的射程说明。
     *
     * "全部"是个太容易让人以为覆盖整轮的词，而它只管这些还没点头的：已保留的那些
     * 已经写进正文、提案记录也随之删除，这里既看不见也没有凭据去逆。所以边界必须
     * 由按钮自己说出来，而不是等用户发现"撤回怎么没把我刚才那处退掉"。
     */
    const rejectTip =
        (total === 0
            ? '这些改动已经对不上当前正文，撤回只是把待审记录清掉，正文一个字都不会变'
            : `撤回这 ${total} 处未保留的改动，正文一个字都不会变`) +
        (total > 0 && conflicts > 0 ? `；另外 ${conflicts} 处已失效的一并丢弃` : '') +
        (acceptedHere > 0
            ? `。已保留的 ${acceptedHere} 处已经写进正文，不在撤回范围内 —— ` +
              '要回退请在下方「版本历史」里挑保留前的那一版'
            : '')

    /**
     * 按**文档位置**决定"下一处"。
     *
     * 提案数组的顺序是产生时间，而用户读文章是从上往下 —— 顺着时间跳会让人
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
            const scroller = editor.view.dom.closest(
                '[data-diag="editor-scroll"]'
            ) as HTMLElement | null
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

    if (total === 0 && conflicts === 0 && !busyId) return null

    return (
        // 底色刻意不设：外层容器已是 #f5f5f5（NovelEditor 根节点），这一条只是压在
        // 稿纸上方的一道同色家具。自己再写一个 bg-* 只会多出一个对不上的灰阶。
        <div className="flex items-center gap-2 border-b border-line-1 px-6 py-1.5 text-[11px]">
            <span
                className={cn(
                    'flex items-center gap-1.5 text-ink-secondary',
                    busyId && 'opacity-60'
                )}
            >
                {busyId ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                    <ShieldCheck className="h-3.5 w-3.5 text-amber-600" />
                )}
                <span>
                    AI 改动 <span className="font-mono">{total}</span> 处待审
                </span>
            </span>

            {conflicts > 0 && (
                <span className="text-amber-700 dark:text-amber-400" title="这些改动已对不上当前正文：可让 AI 重做，或用右侧的撤回按钮一并丢弃">
                    {conflicts} 处已失效
                </span>
            )}

            {acceptedHere > 0 && (
                // 摆在"待审 N 处"旁边而不是批量按钮旁边：它是状态，不是操作。
                // 这一格的作用是给左边那个数划清分母 —— 全撤回管的是这 N 处，
                // 已保留的 K 处不在其中。
                <span
                    className="text-ink-tertiary"
                    title={
                        '这些已经写进正文了，不再是待确认状态。' +
                        '「全撤回」不会动它们 —— 要退回去请在下方「版本历史」里' +
                        '挑改动前的那一版（每次保留都会先落一版快照）。' +
                        '这个数统计的是本次打开本章以来的保留量。'
                    }
                >
                    已保留 <span className="font-mono">{acceptedHere}</span> 处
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
                <button
                    disabled={!!busyId}
                    onClick={runBatch('全保留', acceptAll)}
                    className="flex h-6 items-center gap-1 rounded bg-primary px-2 font-medium text-primary-foreground transition-opacity hover:bg-primary/90 disabled:opacity-40"
                    title={`保留全部 ${total} 处改动（已保留的不在内，它们无需再确认）`}
                >
                    <Check className="h-3 w-3" />
                    全保留
                </button>
            )}

            {/* 撤回的门槛比保留宽：失效的那些没有正文可写（全保留对它无用），
                但待审记录还挂在章上 —— 总得有个地方能把它们清掉。正文里也不会有 ✓/✕
                画在失效提案上（位置已经对不上了），所以这里是它们唯一的出口。 */}
            {total + conflicts > 0 && (
                <button
                    disabled={!!busyId}
                    // rejectAll 不吃 reject：单份失败它自己吞掉并继续清，最后 refresh。
                    // 没清掉的那些会以"还在待审"的形式摆在同一条栏上，不需要再弹一次。
                    onClick={() => void rejectAll()}
                    className="flex h-6 items-center gap-1 rounded border border-line-1 px-2 text-ink-secondary transition-colors hover:bg-surface-3 disabled:opacity-40"
                    title={rejectTip}
                >
                    <Undo2 className="h-3 w-3" />
                    {total > 0 ? `全撤回（${total}）` : `清掉失效（${conflicts}）`}
                </button>
            )}

            <label
                className="flex cursor-pointer items-center gap-1 text-ink-tertiary"
                title="开启后 AI 改已有章节会先标在正文里等你确认；关闭则直接写入"
            >
                <input
                    type="checkbox"
                    className="h-3 w-3"
                    checked={reviewEnabled}
                    onChange={(e) => void setReviewEnabled(e.target.checked)}
                />
                审阅
            </label>
        </div>
    )
}

export default ProposalInlineBar
