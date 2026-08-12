/**
 * Agent 消息卡片
 *
 * 设计哲学：推理与回复在协议层分离（对齐 Anthropic thinking block 最佳实践）。
 * - message.thinking：模型推理过程（独立 thought 通道），折叠展示
 * - message.content：最终回复正文（纯 Markdown）
 * 工具调用信息通过内嵌字段承载，开发者模式展示时间线。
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

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const isDevMode = useDevModeStore((state) => state.isEnabled)

  return (
    <div className="flex px-4">
      <div className="flex-1 min-w-0">
        {/* 消息气泡 */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl space-y-2">
          {/* L0: 思考卡片（独立通道，折叠展示） + 正文 Markdown */}
          {!!message.thinking && (
            <ThoughtBlock
              text={message.thinking}
              isStreaming={message.isStreaming ?? false}
            />
          )}

          {message.content && (
            <div
              className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold prose-code:before:content-none prose-code:after:content-none"
            >
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
            </div>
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
                context_estimated={message.metadata.context_estimated}
                cost_rmb={message.metadata.cost_rmb}
                showCost={true}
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
