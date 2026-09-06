/**
 * Agent 消息卡片
 *
 * 设计哲学：推理与回复在协议层分离（对齐 Anthropic thinking block 最佳实践）。
 * - message.thinkingSteps：按轮次组织的推理过程（每轮：思考 + 阶段回复 + 动作决策），折叠展示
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

/** notice 主题 → 语气色。后端只存主题（"这是什么"），语气在这里派生：
 *  主题能推出语气，语气推不出主题。 */
const NOTICE_TONE: Record<string, string> = {
  failure: 'text-red-600 dark:text-red-400 font-medium',
  budget: 'text-amber-600 dark:text-amber-400',
  limit: 'text-amber-600 dark:text-amber-400',
  overflow: 'text-gray-500 dark:text-gray-400',
  handoff: 'text-gray-500 dark:text-gray-400',
  quality: 'text-gray-600 dark:text-gray-300 italic',
  info: 'text-gray-500 dark:text-gray-400',
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const isDevMode = useDevModeStore((state) => state.isEnabled)
  const thinkingSteps = message.thinkingSteps
  // 🔥 按轮次排序：called_tools 等事件可能晚于后续轮次到达，保证「第 N 轮」顺序正确
  const sortedSteps = thinkingSteps ? [...thinkingSteps].sort((a, b) => a.round - b.round) : []

  // 🔥 最后一个有阶段回复的步骤：其 reply 即最终结论，由正文区展示，卡片内不重复
  let lastReplyIdx = -1
  sortedSteps.forEach((s, i) => {
    if (s.reply) lastReplyIdx = i
  })

  return (
    <div className="flex px-4">
      <div className="flex-1 min-w-0">
        {/* 消息气泡 */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl space-y-2">
          {/* L0: 思考卡片（独立通道，折叠展示）+ 阶段回复（直接可见，与思考交错）
              对齐 Trae/Claude Code Think-Act 节奏：
              第1轮思考 → 该轮回复 → 第2轮思考 → 该轮回复 → ... → 最终回复(正文区) */}
          {sortedSteps.length > 0 &&
            sortedSteps.map((step, i) => (
              <React.Fragment key={step.round}>
                <ThoughtBlock
                  round={step.round}
                  text={step.content}
                  conclusion={step.conclusion}
                  actions={step.actions}
                  /* 🔥 「本轮是否为流式尾部」而非「整条消息是否在流式」：
                     传消息级标志会让已完成的早轮一起跳动、一起展开，
                     长任务的思维链会瞬间铺满整个屏幕（对齐 harness 的 running props） */
                  isStreaming={(message.isStreaming ?? false) && i === sortedSteps.length - 1}
                  isLastStep={i === sortedSteps.length - 1}
                />
                {/* 🔥 该轮阶段回复：直接渲染为可见正文（非最终回复轮，最终回复由正文区展示） */}
                {i !== lastReplyIdx && step.reply && (
                  <div className="prose prose-sm dark:prose-invert max-w-none whitespace-pre-wrap break-words px-1">
                    {step.reply}
                  </div>
                )}
              </React.Fragment>
            ))}

          {/* 🔥 系统提示车道：说话人是系统，不是模型，所以绝不并进正文渲染。
              精确插进"发生时的位置"要等投影按 seq 归并（docs/transcript-projection.md §7），
              这里先保证两件事：不顶到链首、不与模型回答同色同形。 */}
          {message.notices && message.notices.length > 0 && (
            <div className="space-y-1 py-1">
              {message.notices.map((n, i) => (
                <div
                  key={`${n.timestamp}_${i}`}
                  className={`text-xs leading-relaxed ${NOTICE_TONE[n.kind] || NOTICE_TONE.info}`}
                >
                  {n.text}
                </div>
              ))}
            </div>
          )}

          {message.content && (
            <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold prose-code:before:content-none prose-code:after:content-none">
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
