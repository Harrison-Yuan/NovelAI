/**
 * 思考过程卡片
 *
 * 接收推理过程文本（来自独立 thought 通道，协议层已与正文分离），
 * 展示为可折叠的 🧠 思考过程卡片。
 *
 * 按轮次组织（对齐 Trae/Claude Code Think-Act 节奏）：
 * - round > 0 时标题显示「第 N 轮思考」
 * - actions 为该轮动作决策（阶段性结论）：思考后调用的工具
 * - 该轮阶段回复（reply）由外层直接渲染在卡片下方（可见正文），不折叠
 *
 * 流式生成中自动展开，完成后自动折叠。
 */

import React, { useState, useEffect } from 'react'
import { ChevronRight } from 'lucide-react'
import { cn } from '@/lib/utils'

interface ThoughtStepAction {
  name: string
  summary?: string
}

interface ThoughtBlockProps {
  text: string
  isStreaming: boolean
  round?: number
  actions?: ThoughtStepAction[]
  isLastStep?: boolean
}

export const ThoughtBlock: React.FC<ThoughtBlockProps> = ({
  text,
  isStreaming,
  round,
  actions,
  isLastStep,
}) => {
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    if (isStreaming) {
      setExpanded(true)
    } else if (!isStreaming && expanded) {
      const timer = setTimeout(() => setExpanded(false), 300)
      return () => clearTimeout(timer)
    }
  }, [isStreaming])

  const hasContent = !!(text || (actions && actions.length > 0))
  if (!hasContent && !isStreaming) return null

  const title = round ? `第 ${round} 轮思考` : '思考过程'

  return (
    <div className="border border-purple-200/50 dark:border-purple-800/50 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-purple-600 dark:text-purple-400 hover:bg-purple-50/50 dark:hover:bg-purple-950/30 transition-colors"
      >
        <ChevronRight className={cn('h-3 w-3 transition-transform', expanded && 'rotate-90')} />
        <span>{title}</span>
        {isStreaming && (
          <span className="flex gap-1 ml-1">
            <span
              className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce"
              style={{ animationDelay: '0ms' }}
            />
            <span
              className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce"
              style={{ animationDelay: '150ms' }}
            />
            <span
              className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce"
              style={{ animationDelay: '300ms' }}
            />
          </span>
        )}
      </button>
      {expanded && (
        <div className="px-3 py-2 text-xs text-purple-700 dark:text-purple-300 bg-purple-50/30 dark:bg-purple-950/20 whitespace-pre-wrap break-words leading-relaxed space-y-2">
          {text ? (
            <div>{text}</div>
          ) : (
            <span className="text-purple-400 italic">分析中...</span>
          )}
          {isStreaming && text && (
            <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-purple-400 rounded-sm animate-pulse align-middle" />
          )}

          {/* 🔥 阶段性结论：该轮思考后的动作决策 */}
          {actions && actions.length > 0 && (
            <div className="border-t border-purple-200/50 dark:border-purple-700/50 pt-1.5 mt-1.5 space-y-0.5">
              <div className="text-purple-400/80">阶段性结论</div>
              {actions.map((a, i) => (
                <div key={i} className="flex items-start gap-1">
                  <span className="text-purple-500 dark:text-purple-400 font-medium">
                    → {a.name}
                  </span>
                  {a.summary && (
                    <span className="text-purple-400/80">: {a.summary}</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {/* 折叠状态下也提示该轮结论（非流式最后一步展示） */}
      {!expanded && !isStreaming && actions && actions.length > 0 && (
        <div className="px-3 pb-1.5 -mt-0.5 text-[11px] text-purple-400/90">
          {actions.map(a => a.name).join(' · ')}
        </div>
      )}
      {isLastStep && !expanded && !isStreaming && text && (
        <div className="px-3 pb-1.5 -mt-0.5 text-[11px] text-purple-400/70">已结束</div>
      )}
    </div>
  )
}

export default ThoughtBlock
