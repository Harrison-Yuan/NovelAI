/**
 * 思考过程卡片
 *
 * 接收推理过程文本（来自独立 thought 通道，协议层已与正文分离），
 * 展示为可折叠的 🧠 思考过程卡片。
 *
 * 按轮次组织（对齐 Trae/Claude Code Think-Act 节奏）：
 * - round > 0 时标题显示「第 N 轮思考」
 * - 每轮底部展示「阶段性结论」：优先展示 LLM 输出的结论（查了什么 → 得到什么
 *   → 进展到哪 → 下一步做什么）；未输出结论时兜底展示该轮工具动作 + 结果摘要；
 *   两者皆无（纯思考轮）则不展示，避免"本轮思考完成"这类无信息占位。
 * - 该轮阶段回复（reply）由外层直接渲染在卡片下方（可见正文），不折叠
 *
 * 流式生成中自动展开，完成后自动折叠；折叠时保留醒目的阶段性结论摘要行。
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
  conclusion?: string // 该轮阶段性结论（LLM 输出）
  actions?: ThoughtStepAction[]
  isLastStep?: boolean
}

export const ThoughtBlock: React.FC<ThoughtBlockProps> = ({
  text,
  isStreaming,
  round,
  conclusion,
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

  const hasConclusion = !!(conclusion && conclusion.trim())
  const hasActions = !!(actions && actions.length > 0)
  // 🔥 该轮有实质阶段性结论（LLM 结论或工具动作）才展示；纯思考轮不显示占位
  const showPhase = hasConclusion || hasActions
  const hasContent = !!(text || showPhase)
  if (!hasContent && !isStreaming) return null

  const title = round ? `第 ${round} 轮思考` : '思考过程'

  // 🔥 折叠摘要：优先 LLM 阶段结论，其次工具动作名
  const foldedSummary = hasConclusion
    ? conclusion!.trim()
    : hasActions
      ? actions!.map((a) => a.name).join(' · ')
      : ''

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
          {text ? <div>{text}</div> : <span className="text-purple-400 italic">分析中...</span>}
          {isStreaming && text && (
            <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-purple-400 rounded-sm animate-pulse align-middle" />
          )}

          {/* 🔥 阶段性结论：LLM 结论优先，工具动作+结果兜底 */}
          {showPhase && (
            <div className="border-t border-purple-200/50 dark:border-purple-700/50 pt-1.5 mt-1.5 space-y-1">
              <div className="text-[11px] font-semibold text-purple-500 dark:text-purple-400 tracking-wide">
                阶段性结论
              </div>
              {hasConclusion ? (
                <div className="text-purple-400/80 break-words">{conclusion!.trim()}</div>
              ) : (
                <>
                  {actions!.map((a, i) => (
                    <div key={i} className="flex items-start gap-1">
                      <span className="text-purple-500 dark:text-purple-400 font-medium shrink-0">
                        → {a.name}
                      </span>
                      {a.summary && (
                        <span className="text-purple-400/80 break-words">{a.summary}</span>
                      )}
                    </div>
                  ))}
                  <div className="text-[11px] text-purple-400/70 pt-0.5">
                    {isLastStep ? '任务完成' : `已完成 ${actions!.length} 项操作`}
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {/* 🔥 折叠摘要：阶段性结论醒目展示（带标签 + 内容） */}
      {!expanded && !isStreaming && showPhase && (
        <div className="px-3 py-1.5 -mt-0.5 flex items-center gap-1.5 text-[12px] text-purple-500 dark:text-purple-300 bg-purple-50/60 dark:bg-purple-950/25 border-t border-purple-200/40 dark:border-purple-700/40">
          <span className="font-semibold shrink-0">阶段性结论</span>
          <span className="text-purple-400/80 shrink-0">：</span>
          <span className="truncate">{foldedSummary}</span>
        </div>
      )}
    </div>
  )
}

export default ThoughtBlock
