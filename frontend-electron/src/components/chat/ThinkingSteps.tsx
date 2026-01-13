/**
 * 思考步骤组件 - 分步展示 Agent 思考过程
 */

import { Loader2, CheckCircle2, XCircle, ChevronDown, ChevronRight, Brain } from 'lucide-react'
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
        <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
            <button
                onClick={() => setIsCollapsed(!isCollapsed)}
                className="w-full px-3 py-2 bg-gray-50 dark:bg-gray-800 hover:bg-gray-100 dark:hover:bg-gray-700 flex items-center justify-between text-sm font-medium transition-colors"
            >
                <div className="flex items-center gap-2">
                    <Brain size={16} className="text-purple-600 dark:text-purple-400" />
                    <span>思考过程</span>
                    {isStreaming && (
                        <Loader2 className="w-3 h-3 animate-spin text-purple-500" />
                    )}
                </div>
                {isCollapsed ? (
                    <ChevronRight className="w-4 h-4" />
                ) : (
                    <ChevronDown className="w-4 h-4" />
                )}
            </button>

            {!isCollapsed && (
                <div className="px-3 py-2 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700 space-y-2">
                    {steps.map((step, index) => (
                        <div
                            key={step.step_id || index}
                            className="flex items-start gap-2 text-sm"
                        >
                            {/* 状态图标 */}
                            <div className="flex-shrink-0 mt-0.5">
                                {step.status === 'running' && (
                                    <Loader2 size={14} className="animate-spin text-blue-500" />
                                )}
                                {step.status === 'completed' && (
                                    <CheckCircle2 size={14} className="text-green-500" />
                                )}
                                {step.status === 'failed' && (
                                    <XCircle size={14} className="text-red-500" />
                                )}
                            </div>

                            {/* 内容 */}
                            <div className="flex-1 min-w-0">
                                <div className="font-medium text-gray-700 dark:text-gray-300">
                                    {step.step_name}
                                </div>
                                {step.detail && (
                                    <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                                        {step.detail}
                                    </div>
                                )}
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    )
}
