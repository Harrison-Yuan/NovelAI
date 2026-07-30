/**
 * Agent 消息卡片 — 精简版
 *
 * 设计哲学：只展示纯 Markdown 内容流，不展示工具调用细节。
 * 所有工具调用信息已由后端退化为底层事件。
 */

import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ChatMessage } from '@/types/chat.types'

interface AgentMessageCardProps {
  message: ChatMessage
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  return (
    <div className="max-w-none">
      <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>
          {message.content || ''}
        </ReactMarkdown>
      </div>
    </div>
  )
}

export default AgentMessageCard
