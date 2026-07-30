/**
 * Agent 消息卡片 — 精简版
 *
 * 设计哲学：只展示纯 Markdown 内容流，不展示工具调用细节。
 * 所有工具调用信息已由后端退化为底层事件。
 *
 * 开发者模式：启用后可折叠展开工具调用时间线。
 */

import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useDevModeStore } from '@/stores/devMode.store'
import { ToolTimeline } from './ToolTimeline'
import type { ChatMessage } from '@/types/chat.types'

interface AgentMessageCardProps {
  message: ChatMessage
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const isDevMode = useDevModeStore((state) => state.isEnabled)

  return (
    <div className="max-w-none">
      {/* L0: 核心内容 — 纯 Markdown */}
      <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || ''}</ReactMarkdown>
      </div>

      {/* L3: 开发者模式 — 工具调用时间线 */}
      {isDevMode && <ToolTimeline message={message} />}
    </div>
  )
}

export default AgentMessageCard
