/**
 * Agent 消息卡片
 *
 * 设计哲学：展示纯 Markdown 内容流，工具调用退化为底层事件。
 * 思考过程（\n*...*\n 包裹）自动解析为可折叠的 🧠 思考卡片。
 * 开发者模式：开启后展示工具调用时间线。
 */

import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useDevModeStore } from '@/stores/devMode.store'
import { ToolTimeline } from './ToolTimeline'
import { ThoughtBlock } from './ThoughtBlock'
import { TokenStats } from '../chat/TokenStats'
import type { ChatMessage } from '@/types/chat.types'

interface AgentMessageCardProps {
  message: ChatMessage
}

/**
 * 解析内容中的思考块（\n*...*\n 包裹）和普通文本
 */
function parseContent(content: string, isStreaming: boolean) {
  if (!content) return []

  const segments: Array<{ type: 'thought' | 'markdown'; text: string }> = []
  // 匹配带 [思考] 前缀的思考块（避免误匹配普通 Markdown 斜体）
  const thoughtRegex = /(\n\*\[思考\][^*]+\*\n)/g
  let lastEnd = 0
  let match: RegExpExecArray | null

  while ((match = thoughtRegex.exec(content)) !== null) {
    // 匹配前的普通文本
    if (match.index > lastEnd) {
      const before = content.slice(lastEnd, match.index)
      if (before.trim()) {
        segments.push({ type: 'markdown', text: before })
      }
    }
    // 思考文本：去掉 \n*[思考] 前缀和 *\n 后缀
    const thoughtText = match[1].replace(/^\n\*\[思考\]/, '').replace(/\*\n$/, '')
    if (thoughtText.trim()) {
      // 合并连续思考块（后端按分块推送，应合并为同一卡片）
      const prev = segments[segments.length - 1]
      if (prev && prev.type === 'thought') {
        prev.text += '\n' + thoughtText
      } else {
        segments.push({ type: 'thought', text: thoughtText })
      }
    }
    lastEnd = match.index + match[1].length
  }

  // 剩余的普通文本
  if (lastEnd < content.length) {
    const remaining = content.slice(lastEnd)
    // 流式过程中，末尾可能有不完整的思考块（没有闭合的 *\n）
    if (isStreaming && remaining.startsWith('\n*[思考]')) {
      // 不完整的思考块 → 解析为思考卡片（去掉前缀，保留已收到的文本）
      const inProgressThought = remaining.replace(/^\n\*\[思考\]/, '')
      if (inProgressThought.trim()) {
        const prev = segments[segments.length - 1]
        if (prev && prev.type === 'thought') {
          prev.text += '\n' + inProgressThought
        } else {
          segments.push({ type: 'thought', text: inProgressThought })
        }
      }
    } else if (remaining.trim()) {
      segments.push({ type: 'markdown', text: remaining })
    }
  }

  return segments.length > 0 ? segments : [{ type: 'markdown', text: content }]
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const isDevMode = useDevModeStore((state) => state.isEnabled)
  const segments = parseContent(message.content, message.isStreaming ?? false)

  return (
    <div className="flex px-4">
      <div className="flex-1 min-w-0">
        {/* 消息气泡 */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl space-y-2">
          {/* L0: 核心内容 — 思考卡片 + Markdown */}
          {segments.map((seg, i) =>
            seg.type === 'thought' ? (
              <ThoughtBlock
                key={`thought-${i}`}
                text={seg.text}
                isStreaming={message.isStreaming ?? false}
              />
            ) : (
              <div
                key={`md-${i}`}
                className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold prose-code:before:content-none prose-code:after:content-none"
              >
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{seg.text}</ReactMarkdown>
              </div>
            )
          )}

          {/* Token 统计（metadata 有值才显示，辅助信息小字） */}
          {!!message.metadata?.tokens && (
            <div className="border-t border-gray-200 dark:border-gray-700 mt-2 px-3 py-1.5">
              <TokenStats
                tokens_used={message.metadata.tokens}
                prompt_tokens={message.metadata.prompt_tokens}
                completion_tokens={message.metadata.completion_tokens}
                cache_hit_rate={message.metadata.cache_hit_rate}
                tokens_saved={message.metadata.tokens_saved}
                showCost={false}
              />
            </div>
          )}

          {/* L3: 开发者模式 — 工具调用时间线 */}
          {isDevMode && <ToolTimeline message={message} />}
        </div>
      </div>
    </div>
  )
}

export default AgentMessageCard
