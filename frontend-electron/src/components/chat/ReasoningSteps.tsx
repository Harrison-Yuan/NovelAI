/**
 * 推理步骤组件
 * 展示 ReAct 模式的推理过程
 */

import React from 'react'
import { ReasoningStep } from '@/types/chat.types'
import { StatusIcon } from '../ui/StatusIcons'
import { MessageCircle } from 'lucide-react'

interface ReasoningStepsProps {
  steps: ReasoningStep[]
}

export const ReasoningSteps: React.FC<ReasoningStepsProps> = ({ steps }: any) => {
  if (steps.length === 0) return null

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1 text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">
        <MessageCircle size={14} className="text-purple-500" />
        推理过程:
      </div>

      {steps.map((step: any, index: any) => (
        <div
          key={step.step}
          className="pl-4 border-l-2 border-gray-300 dark:border-gray-600"
        >
          {/* 思考 */}
          <div className="flex items-start gap-2 mb-1">
            <span className="text-xs font-semibold text-gray-500 dark:text-gray-400 mt-0.5">
              {step.step}.
            </span>
            <div className="flex-1">
              <div className="text-sm text-gray-700 dark:text-gray-300">
                {step.thought}
              </div>

              {/* 动作 */}
              {step.action && (
                <div className="mt-1 text-xs text-gray-600 dark:text-gray-400">
                  → 动作: <span className="font-mono">{step.action_display || step.action}</span>
                </div>
              )}

              {/* 观察结果 */}
              {step.observation && (
                <div className="mt-1 flex items-start gap-1">
                  <StatusIcon status={step.status || 'pending'} size="xs" />
                  <span className="text-xs text-gray-600 dark:text-gray-400">
                    {step.observation}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
