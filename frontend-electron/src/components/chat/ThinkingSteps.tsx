/**
 * 思考步骤组件 - Antigravity 风格的 Progress Updates
 * 带编号、可展开/收起
 */

import { Loader2, CheckCircle2, XCircle, ChevronDown, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { type ThinkingStep } from '@/types/chat.types'

interface ThinkingStepsProps {
    steps: ThinkingStep[]
    isStreaming?: boolean
}

export function ThinkingSteps({ steps, isStreaming = false }: ThinkingStepsProps) {
    const [isCollapsed, setIsCollapsed] = useState(false)

    if (!steps || steps.length === 0) return null

    return (
        <div className="space-y-1">
            {/* 标题栏 - Progress Updates 风格 */}
            <div className="flex items-center justify-between text-sm">
                <button
                    onClick={() => setIsCollapsed(!isCollapsed)}
                    className="flex items-center gap-2 text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors"
                >
                    <span className="font-medium">Progress Updates</span>
                    {isStreaming && (
                        <Loader2 className="w-3 h-3 animate-spin text-blue-500" />
                    )}
                    {isCollapsed ? (
                        <ChevronRight className="w-4 h-4" />
                    ) : (
                        <ChevronDown className="w-4 h-4" />
                    )}
                </button>
                {!isCollapsed && (
                    <button
                        className="text-xs text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
                        onClick={() => setIsCollapsed(true)}
                    >
                        Collapse
                    </button>
                )}
            </div>

            {/* 步骤列表 - 带编号 */}
            {!isCollapsed && (
                <div className="space-y-1.5">
                    {steps.map((step, index) => (
                        <div
                            key={step.step_id || index}
                            className="flex items-start gap-3 py-1 message-fade-in"
                            style={{ animationDelay: `${index * 50}ms` }}
                        >
                            {/* 编号 */}
                            <span className="flex-shrink-0 w-5 text-sm text-gray-400 dark:text-gray-500 text-right">
                                {index + 1}
                            </span>

                            {/* 内容 */}
                            <div className="flex-1 min-w-0 flex items-center gap-2">
                                <span className={`text-sm ${step.status === 'running'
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
                        </div>
                    ))}
                </div>
            )}
        </div>
    )
}
