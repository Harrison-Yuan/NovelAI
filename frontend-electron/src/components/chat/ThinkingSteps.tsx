/**
 * 思考步骤组件 - 分步展示 Agent 思考过程
 * 每个步骤独立显示，有入场动画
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
        <div className="space-y-2">
            {/* 标题栏 */}
            <button
                onClick={() => setIsCollapsed(!isCollapsed)}
                className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 transition-colors"
            >
                <Brain size={16} className="text-purple-600 dark:text-purple-400" />
                <span className="font-medium">思考过程</span>
                {isStreaming && (
                    <Loader2 className="w-3 h-3 animate-spin text-purple-500" />
                )}
                {isCollapsed ? (
                    <ChevronRight className="w-4 h-4" />
                ) : (
                    <ChevronDown className="w-4 h-4" />
                )}
            </button>

            {/* 步骤列表 - 每个步骤独立显示 */}
            {!isCollapsed && (
                <div className="space-y-2 pl-2 border-l-2 border-purple-200 dark:border-purple-800">
                    {steps.map((step, index) => (
                        <div
                            key={step.step_id || index}
                            className="flex items-start gap-3 py-1.5 message-fade-in"
                            style={{ animationDelay: `${index * 50}ms` }}
                        >
                            {/* 状态图标 */}
                            <div className="flex-shrink-0 mt-0.5">
                                {step.status === 'running' && (
                                    <div className="relative">
                                        <div className="w-5 h-5 rounded-full bg-blue-100 dark:bg-blue-900/50 flex items-center justify-center">
                                            <Loader2 size={12} className="animate-spin text-blue-600 dark:text-blue-400" />
                                        </div>
                                        {/* 脉冲动画 */}
                                        <div className="absolute inset-0 w-5 h-5 rounded-full bg-blue-400 animate-ping opacity-20" />
                                    </div>
                                )}
                                {step.status === 'completed' && (
                                    <div className="w-5 h-5 rounded-full bg-green-100 dark:bg-green-900/50 flex items-center justify-center">
                                        <CheckCircle2 size={12} className="text-green-600 dark:text-green-400" />
                                    </div>
                                )}
                                {step.status === 'failed' && (
                                    <div className="w-5 h-5 rounded-full bg-red-100 dark:bg-red-900/50 flex items-center justify-center">
                                        <XCircle size={12} className="text-red-600 dark:text-red-400" />
                                    </div>
                                )}
                            </div>

                            {/* 内容 */}
                            <div className="flex-1 min-w-0">
                                <div className={`text-sm font-medium ${step.status === 'running'
                                    ? 'text-blue-700 dark:text-blue-300'
                                    : step.status === 'completed'
                                        ? 'text-gray-700 dark:text-gray-300'
                                        : 'text-red-700 dark:text-red-300'
                                    }`}>
                                    {step.step_name}
                                </div>
                                {step.detail && (
                                    <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 leading-relaxed">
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
