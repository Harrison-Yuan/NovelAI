/**
 * 思考步骤组件 - Antigravity 风格的 Progress Updates
 * 带编号、可展开/收起、自动滚动、限制高度
 */

import { Loader2, CheckCircle2, XCircle, ChevronDown, ChevronRight, Clock } from 'lucide-react'
import { useState, useEffect, useRef } from 'react'
import { type ThinkingStep } from '@/types/chat.types'

interface ThinkingStepsProps {
    steps: ThinkingStep[]
    isStreaming?: boolean
    startTime?: number  // 开始时间戳
}

export function ThinkingSteps({ steps, isStreaming = false, startTime }: ThinkingStepsProps) {
    const [isCollapsed, setIsCollapsed] = useState(false)
    const [thinkingDuration, setThinkingDuration] = useState(0)
    const scrollContainerRef = useRef<HTMLDivElement>(null)
    const prevIsStreamingRef = useRef<boolean | null>(null)  // 🔥 null 表示首次渲染

    // 🔥 自动滚动到底部
    useEffect(() => {
        if (scrollContainerRef.current && !isCollapsed) {
            scrollContainerRef.current.scrollTop = scrollContainerRef.current.scrollHeight
        }
    }, [steps, isCollapsed])

    // 🔥 计算思考时长
    useEffect(() => {
        if (isStreaming && startTime) {
            const interval = setInterval(() => {
                setThinkingDuration(Math.floor((Date.now() - startTime) / 1000))
            }, 1000)
            return () => clearInterval(interval)
        }
    }, [isStreaming, startTime])

    // 🔥 结束时自动折叠
    useEffect(() => {
        // 只有当 prevIsStreamingRef 不是 null（非首次渲染）
        // 且从 true 变为 false 时才折叠
        if (prevIsStreamingRef.current === true && !isStreaming) {
            setIsCollapsed(true)
        }
        prevIsStreamingRef.current = isStreaming
    }, [isStreaming])

    if (!steps || steps.length === 0) return null

    // 格式化时长显示
    const formatDuration = (seconds: number) => {
        if (seconds < 60) return `${seconds}s`
        const mins = Math.floor(seconds / 60)
        const secs = seconds % 60
        return `${mins}m ${secs}s`
    }

    return (
        <div className="space-y-1">
            {/* 标题栏 - 显示思考时长 */}
            <div className="flex items-center justify-between text-sm">
                <button
                    onClick={() => setIsCollapsed(!isCollapsed)}
                    className="flex items-center gap-2 text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors"
                >
                    {isCollapsed ? (
                        <ChevronRight className="w-4 h-4" />
                    ) : (
                        <ChevronDown className="w-4 h-4" />
                    )}
                    <Clock className="w-3 h-3 text-gray-400" />
                    <span className="font-medium text-gray-400">
                        {isStreaming
                            ? `Thinking...`
                            : `Thought for ${formatDuration(thinkingDuration || Math.floor((Date.now() - (startTime || Date.now())) / 1000))}`
                        }
                    </span>
                </button>
            </div>

            {/* 步骤列表 - 限制高度 + 自动滚动 */}
            {!isCollapsed && (
                <div
                    ref={scrollContainerRef}
                    className="max-h-[200px] overflow-y-auto overflow-x-hidden space-y-2 pr-1 scrollbar-thin scrollbar-thumb-gray-300 dark:scrollbar-thumb-gray-600"
                >
                    {steps.map((step, index) => (
                        <div
                            key={step.step_id || index}
                            className="message-fade-in"
                            style={{ animationDelay: `${index * 50}ms` }}
                        >
                            {/* 步骤行 */}
                            <div className="flex items-center gap-3 py-1">
                                {/* 编号 */}
                                <span className="flex-shrink-0 w-5 text-sm text-gray-400 dark:text-gray-500 text-right">
                                    {index + 1}
                                </span>

                                {/* 步骤名称 */}
                                <span className={`text-sm flex-1 truncate ${step.status === 'running'
                                    ? 'text-gray-700 dark:text-gray-300'
                                    : step.status === 'completed'
                                        ? 'text-gray-600 dark:text-gray-400'
                                        : 'text-red-600 dark:text-red-400'
                                    }`}>
                                    {step.step_name}
                                </span>

                                {/* 状态图标 */}
                                {step.status === 'running' && (
                                    <Loader2 size={12} className="animate-spin text-blue-500 flex-shrink-0" />
                                )}
                                {step.status === 'completed' && (
                                    <CheckCircle2 size={12} className="text-green-500 flex-shrink-0" />
                                )}
                                {step.status === 'failed' && (
                                    <XCircle size={12} className="text-red-500 flex-shrink-0" />
                                )}
                            </div>

                            {/* 🔥 思考内容展示 - 流式和完成状态都显示 */}
                            {step.detail && (
                                <div className={`ml-8 mt-1 text-sm leading-relaxed pl-3 border-l-2 break-words ${step.status === 'running'
                                    ? 'text-gray-600 dark:text-gray-300 border-blue-400 dark:border-blue-500 bg-blue-50/50 dark:bg-blue-900/20 rounded-r-md py-1 pr-2'
                                    : 'text-gray-500 dark:text-gray-400 border-gray-200 dark:border-gray-700'
                                    }`}>
                                    {step.detail}
                                    {/* 🔥 流式状态显示打字机光标 */}
                                    {step.status === 'running' && (
                                        <span className="inline-block w-2 h-4 ml-0.5 bg-blue-500 animate-pulse" />
                                    )}
                                </div>
                            )}
                        </div>
                    ))}
                </div>
            )}
        </div>
    )
}
