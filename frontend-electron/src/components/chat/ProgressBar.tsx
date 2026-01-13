/**
 * 进度条组件 - 展示 Agent 执行进度
 */

interface ProgressBarProps {
    current: number
    total: number
    percentage: number
    message?: string
    phase?: string
}

export function ProgressBar({ current, total, percentage, message, phase }: ProgressBarProps) {
    return (
        <div className="px-3 py-2 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800">
            {/* 进度信息 */}
            <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="text-blue-700 dark:text-blue-300 font-medium">
                    {phase || '执行中'}
                </span>
                <span className="text-blue-600 dark:text-blue-400">
                    {current}/{total} ({percentage}%)
                </span>
            </div>

            {/* 进度条 */}
            <div className="w-full h-1.5 bg-blue-200 dark:bg-blue-800 rounded-full overflow-hidden">
                <div
                    className="h-full bg-blue-500 dark:bg-blue-400 rounded-full transition-all duration-300"
                    style={{ width: `${percentage}%` }}
                />
            </div>

            {/* 消息 */}
            {message && (
                <div className="mt-1.5 text-xs text-blue-600 dark:text-blue-400">
                    {message}
                </div>
            )}
        </div>
    )
}
