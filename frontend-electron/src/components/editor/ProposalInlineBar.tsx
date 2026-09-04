/**
 * 审阅操作条 —— 正文里那些红绿块的控制端
 *
 * 改动本身渲染在正文原位（见 proposalDecorations.ts），这里只留控制：
 * 跳转、批量处理、审阅开关。刻意做成状态栏里的一小条而不是弹层：
 * 作者的视线该始终留在文字上，需要按的按钮不该跑到大老远的另一块浮窗里。
 */

import { useCallback } from 'react'
import { Check, ChevronDown, ChevronUp, Loader2, ShieldCheck, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useEditorStore } from '@/stores/editor.store'
import { countPendingHunks, selectInlineHunks, useProposalStore } from '@/stores/proposal.store'
import { proposalKey } from '@/components/editor/proposalDecorations'
import { useShortcut } from '@/shortcuts/useShortcut'

export function ProposalInlineBar() {
    const proposals = useProposalStore((s) => s.proposals)
    const chapterId = useProposalStore((s) => s.chapterId)
    const reviewEnabled = useProposalStore((s) => s.reviewEnabled)
    const busyId = useProposalStore((s) => s.busyId)
    const current = useProposalStore((s) => s.current)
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
        <div className="flex items-center gap-2 text-[11px]">
            <span
                className={cn(
                    'flex items-center gap-1.5 text-ink-secondary',
                    busyId && 'opacity-60'
                )}
            >
                {busyId ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                    <ShieldCheck className="h-3.5 w-3.5" />
                )}
                <span>
                    AI 改动 <span className="font-mono">{total}</span> 处待审
                </span>
            </span>

            {conflicts > 0 && (
                <span className="text-amber-700 dark:text-amber-400" title="这些改动已对不上当前正文，需让 AI 重做">
                    {conflicts} 处已失效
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

            {total > 0 && (
                <>
                    <button
                        disabled={!!busyId}
                        onClick={() => void acceptAll()}
                        className="flex h-6 items-center gap-1 rounded bg-primary px-2 font-medium text-primary-foreground transition-opacity hover:bg-primary/90 disabled:opacity-40"
                    >
                        <Check className="h-3 w-3" />
                        全部采纳
                    </button>
                    <button
                        disabled={!!busyId}
                        onClick={() => void rejectAll()}
                        className="flex h-6 items-center gap-1 rounded border border-line-1 px-2 text-ink-secondary transition-colors hover:bg-surface-3 disabled:opacity-40"
                    >
                        <X className="h-3 w-3" />
                        全部放弃
                    </button>
                </>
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
