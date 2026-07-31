/**
 * 思考过程卡片
 *
 * 从 Markdown 内容流中解析 `\n*...*\n`（斜体包裹）的思考文本，
 * 展示为可折叠的 🧠 思考过程卡片。
 *
 * 流式生成中自动展开，完成后自动折叠。
 */

import React, { useState, useEffect } from 'react'
import { ChevronRight } from 'lucide-react'
import { cn } from '@/lib/utils'

interface ThoughtBlockProps {
  text: string
  isStreaming: boolean
}

export const ThoughtBlock: React.FC<ThoughtBlockProps> = ({ text, isStreaming }) => {
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    if (isStreaming) {
      setExpanded(true)
    } else if (!isStreaming && expanded) {
      const timer = setTimeout(() => setExpanded(false), 300)
      return () => clearTimeout(timer)
    }
  }, [isStreaming])

  if (!text && !isStreaming) return null

  return (
    <div className="border border-purple-200/50 dark:border-purple-800/50 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-purple-600 dark:text-purple-400 hover:bg-purple-50/50 dark:hover:bg-purple-950/30 transition-colors"
      >
        <ChevronRight className={cn('h-3 w-3 transition-transform', expanded && 'rotate-90')} />
        <span>思考过程</span>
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
        <div className="px-3 py-2 text-xs text-purple-700 dark:text-purple-300 bg-purple-50/30 dark:bg-purple-950/20 whitespace-pre-wrap break-words leading-relaxed">
          {text || <span className="text-purple-400 italic">分析中...</span>}
          {isStreaming && text && (
            <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-purple-400 rounded-sm animate-pulse align-middle" />
          )}
        </div>
      )}
    </div>
  )
}

export default ThoughtBlock
