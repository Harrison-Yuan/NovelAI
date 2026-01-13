/**
 * 任务块组件 - Antigravity 风格的 Task Block
 * 
 * 用于分组显示一个任务阶段的思考步骤和结果
 */

import { Loader2, CheckCircle2, Brain, Zap, CheckCircle, AlertCircle } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ThinkingSteps } from './ThinkingSteps'
import type { ThinkingStep } from '@/types/chat.types'

// 模式配置
const MODE_CONFIG = {
    planning: {
        icon: Brain,
        label: '规划中',
        color: 'text-blue-500',
        bgColor: 'bg-blue-50 dark:bg-blue-900/20',
        borderColor: 'border-blue-200 dark:border-blue-800'
    },
    execution: {
        icon: Zap,
        label: '执行中',
        color: 'text-yellow-500',
        bgColor: 'bg-yellow-50 dark:bg-yellow-900/20',
        borderColor: 'border-yellow-200 dark:border-yellow-800'
    },
    verification: {
        icon: CheckCircle,
        label: '验证中',
        color: 'text-green-500',
        bgColor: 'bg-green-50 dark:bg-green-900/20',
        borderColor: 'border-green-200 dark:border-green-800'
    }
} as const

type Mode = keyof typeof MODE_CONFIG

interface TaskBlockProps {
    blockId: string
    title: string
    status: 'running' | 'completed' | 'failed'
    mode?: Mode
    steps?: ThinkingStep[]
    isStreaming?: boolean
    children?: React.ReactNode
}

/**
 * 模式指示器组件
 */
export function ModeIndicator({ mode }: { mode: Mode }) {
    const config = MODE_CONFIG[mode]
    const Icon = config.icon

    return (
        <div className={cn(
            "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium",
            config.bgColor,
            config.color
        )}>
            <Icon size={12} />
            <span>{config.label}</span>
        </div>
    )
}

/**
 * 状态徽章组件
 */
function StatusBadge({ status }: { status: 'running' | 'completed' | 'failed' }) {
    if (status === 'running') {
        return <Loader2 size={14} className="animate-spin text-blue-500" />
    }
    if (status === 'completed') {
        return <CheckCircle2 size={14} className="text-green-500" />
    }
    return <AlertCircle size={14} className="text-red-500" />
}

/**
 * 任务块组件
 */
export function TaskBlock({
    title,
    status,
    mode,
    steps = [],
    isStreaming = false,
    children
}: TaskBlockProps) {
    const modeConfig = mode ? MODE_CONFIG[mode] : null

    return (
        <div className={cn(
            "rounded-lg border transition-all duration-200",
            status === 'running'
                ? modeConfig?.borderColor || 'border-blue-200 dark:border-blue-800'
                : 'border-gray-200 dark:border-gray-700',
            status === 'running' && (modeConfig?.bgColor || 'bg-blue-50/30 dark:bg-blue-900/10')
        )}>
            {/* 标题栏 */}
            <div className="flex items-center justify-between px-3 py-2 border-b border-gray-100 dark:border-gray-800">
                <div className="flex items-center gap-2">
                    {mode && <ModeIndicator mode={mode} />}
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                        {title}
                    </span>
                </div>
                <StatusBadge status={status} />
            </div>

            {/* 内容区 */}
            <div className="p-3">
                {steps.length > 0 ? (
                    <ThinkingSteps steps={steps} isStreaming={isStreaming} />
                ) : children}
            </div>
        </div>
    )
}
