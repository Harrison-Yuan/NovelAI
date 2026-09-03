/**
 * Unified Diff 查看器（R3 消费端）
 *
 * 将 unified diff 文本按行渲染：
 * - @@ hunk 头  → 蓝色
 * - + 新增行    → 绿色
 * - - 删除行    → 红色
 * - +++/--- 文件头 → 灰色加粗
 * - 上下文行    → 灰色
 *
 * 空差异必须说清是哪一种事实：以前不管来由一律写"该版本为初始版本"，
 * 于是"上一版已被清理"和"这一版什么都没改"都长得像"第一版"，
 * 与面板标题（v3 vs v2）自相矛盾。
 */

import type { VersionDiffResult } from '@/api/project.api'

interface DiffViewerProps {
    diffText: string
    title?: string
    /** 后端 reason：null = 确有差异可看 */
    reason?: VersionDiffResult['reason']
    /** 改动规模（后端现算）：只有这里读它，后端才不至于又产出一份没人看的统计 */
    stats?: VersionDiffResult['stats']
    onClose?: () => void
}

const EMPTY_HINTS: Record<NonNullable<VersionDiffResult['reason']>, string> = {
    initial: '这是第一个版本，没有可比的上一版',
    baseline_missing: '上一版已被版本库清理（每章只保留最近的若干版），无从比较',
    unchanged: '这一版与上一版一字不差，没有任何改动',
    same_as_version: '当前正文与这一版一字不差，没有未保存的改动',
}

export function DiffViewer({
    diffText,
    title,
    reason = null,
    stats,
    onClose,
}: DiffViewerProps) {
    const hasDiff = diffText.trim().length > 0
    const lines = diffText.split('\n')

    const renderLine = (line: string, index: number) => {
        if (line.startsWith('@@')) {
            return (
                <div
                    key={index}
                    className="px-3 py-0.5 text-xs bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300 font-mono break-all"
                >
                    {line}
                </div>
            )
        }
        if (line.startsWith('+++') || line.startsWith('---')) {
            return (
                <div
                    key={index}
                    className="px-3 py-0.5 text-xs font-semibold text-ink-tertiary font-mono break-all"
                >
                    {line}
                </div>
            )
        }
        if (line.startsWith('+')) {
            return (
                <div
                    key={index}
                    className="px-3 py-0.5 text-xs bg-green-50 dark:bg-green-900/20 text-green-800 dark:text-green-300 font-mono break-all"
                >
                    {line}
                </div>
            )
        }
        if (line.startsWith('-')) {
            return (
                <div
                    key={index}
                    className="px-3 py-0.5 text-xs bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 font-mono break-all"
                >
                    {line}
                </div>
            )
        }
        return (
            <div
                key={index}
                className="px-3 py-0.5 text-xs text-ink-tertiary font-mono break-all"
            >
                {line}
            </div>
        )
    }

    return (
        <div className="absolute bottom-full left-0 z-50 mb-2 w-[520px] overflow-hidden rounded-lg border border-line-1 bg-surface-1 shadow-apple">
            {/* 头部 */}
            <div className="flex items-center justify-between border-b border-line-1 bg-surface-2 px-3 py-2">
                <span className="text-xs font-medium text-ink-secondary">{title || '版本差异'}</span>
                <span className="flex items-center gap-2">
                    {hasDiff && stats && (
                        <span className="text-[11px] font-mono">
                            <span className="text-green-700 dark:text-green-400">+{stats.added}</span>
                            <span className="ml-1 text-red-700 dark:text-red-400">-{stats.removed}</span>
                        </span>
                    )}
                    {onClose && (
                        <button
                            onClick={onClose}
                            className="text-xs text-ink-tertiary hover:text-ink-primary transition-colors"
                        >
                            ✕
                        </button>
                    )}
                </span>
            </div>
            {/* 差异内容 */}
            <div className="overflow-y-auto py-1" style={{ maxHeight: '360px' }}>
                {hasDiff ? (
                    lines.map(renderLine)
                ) : (
                    <div className="px-3 py-6 text-center text-xs text-ink-tertiary">
                        {reason
                            ? EMPTY_HINTS[reason]
                            : '两份内容一字不差——没有可展示的改动'}
                    </div>
                )}
            </div>
        </div>
    )
}
