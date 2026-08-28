/**
 * Unified Diff 查看器（R3 消费端）
 *
 * 将 unified diff 文本按行渲染：
 * - @@ hunk 头  → 蓝色
 * - + 新增行    → 绿色
 * - - 删除行    → 红色
 * - +++/--- 文件头 → 灰色加粗
 * - 上下文行    → 灰色
 */

interface DiffViewerProps {
    diffText: string
    title?: string
    onClose?: () => void
}

export function DiffViewer({ diffText, title, onClose }: DiffViewerProps) {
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
                {onClose && (
                    <button
                        onClick={onClose}
                        className="text-xs text-ink-tertiary hover:text-ink-primary transition-colors"
                    >
                        ✕
                    </button>
                )}
            </div>
            {/* 差异内容 */}
            <div className="overflow-y-auto py-1" style={{ maxHeight: '360px' }}>
                {hasDiff ? (
                    lines.map(renderLine)
                ) : (
                    <div className="px-3 py-6 text-center text-xs text-ink-tertiary">
                        该版本为初始版本，无增量差异
                    </div>
                )}
            </div>
        </div>
    )
}
