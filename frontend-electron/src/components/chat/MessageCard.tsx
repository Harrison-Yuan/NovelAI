/**
 * 消息卡片组件 - 展示完整的 Agent 回复
 * 包含执行块、进度条、最终总结
 */

import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { type ChatMessage } from '@/types/chat.types'
import { PhaseCard } from './PhaseCard'
import { ArtifactCard } from './ArtifactCard'
import { ProgressBar } from './ProgressBar'
import { ExecutionBlockList } from './ExecutionBlock'
import { TokenStats } from './TokenStats'

interface MessageCardProps {
  message: ChatMessage
  onToggleThinking?: () => void
  onTogglePlanning?: () => void
}

export function MessageCard({ message }: MessageCardProps) {
  const {
    content,
    phases = [],
    isStreaming = false,
    timestamp,
    tokens_used = 0,
    prompt_tokens = 0,
    completion_tokens = 0,
    cache_hit_tokens = 0,
    cache_hit_rate = 0,
    tokens_saved = 0,
    // 🔥 三流架构：结构化数据
    plan,
    subagent_logs,
    tool_calls
  } = message

  // 🔥 如果没有任何可显示的内容，返回 null
  const hasContent = content || 
    (message.taskCard) || 
    (message.executionBlocks && message.executionBlocks.length > 0) ||
    (message.progress && message.progress.total > 0) ||
    (message.artifact) ||
    (phases && phases.length > 0) ||
    (plan && plan.length > 0) ||  // 🔥 计划数据
    (subagent_logs && subagent_logs.length > 0) ||  // 🔥 子代理日志
    (tool_calls && tool_calls.length > 0);  // 🔥 工具调用

  if (!hasContent) {
    return null;
  }

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">
        {/* 🔥 任务卡片（最上方） */}
        {message.taskCard && (
          <div className="bg-gray-800 dark:bg-gray-900 rounded-lg overflow-hidden border border-gray-700">
            <div className="px-4 py-3">
              <div className="font-semibold text-white">{message.taskCard.title}</div>
              <div className="text-sm text-gray-400 mt-1">{message.taskCard.summary}</div>
            </div>
            {message.taskCard.files_edited && message.taskCard.files_edited.length > 0 && (
              <div className="px-4 py-2 bg-gray-900/50 border-t border-gray-700">
                <div className="text-xs text-gray-500 mb-1">Files Edited</div>
                <div className="flex flex-wrap gap-2">
                  {message.taskCard.files_edited.map(file => (
                    <span key={file} className="text-sm text-teal-400 flex items-center gap-1">
                      <span className="text-teal-500">🐍</span>
                      {file}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* 🔥 执行块展示（顺序独立展示） */}
        {message.executionBlocks && message.executionBlocks.length > 0 && (
          <ExecutionBlockList blocks={message.executionBlocks} />
        )}

        {/* 🔥 进度条（在 Progress Updates 下方） */}
        {message.progress && message.progress.total > 0 && (
          <ProgressBar
            current={message.progress.current}
            total={message.progress.total}
            percentage={message.progress.percentage}
            message={message.progress.message}
            phase={message.progress.phase}
          />
        )}

        {/* 🔥 旧版 toolExecutions 已废弃，统一使用 executionBlocks */}

        {/* 🔥 三流架构：历史消息中的计划卡片 */}
        {plan && plan.length > 0 && (
          <div className="border rounded-lg bg-blue-50 dark:bg-blue-950 overflow-hidden">
            <div className="px-3 py-2 border-b border-blue-200 dark:border-blue-800">
              <h4 className="text-sm font-medium text-blue-900 dark:text-blue-100">
                📋 执行计划（{plan.length} 步骤）
              </h4>
            </div>
            <div className="p-2 space-y-1 max-h-48 overflow-y-auto">
              {plan.map((step, index) => (
                <div
                  key={step.step_id}
                  className="flex items-start gap-2 p-2 rounded hover:bg-blue-100 dark:hover:bg-blue-900"
                >
                  <span className="text-blue-400 mt-0.5 flex-shrink-0">○</span>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs text-blue-700 dark:text-blue-300">
                      步骤 {step.step_id}
                    </div>
                    <div className="text-sm text-blue-900 dark:text-blue-100">
                      {step.description}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 🔥 三流架构：历史消息中的子代理执行日志 */}
        {subagent_logs && subagent_logs.length > 0 && (
          <div className="border rounded-lg bg-gray-50 dark:bg-gray-900 overflow-hidden">
            <div className="px-3 py-2 border-b border-gray-200 dark:border-gray-800">
              <h4 className="text-sm font-medium text-gray-900 dark:text-gray-100">
                🤖 执行日志
              </h4>
            </div>
            <div className="p-2 space-y-2 max-h-64 overflow-y-auto">
              {subagent_logs.map((log, index) => (
                <div
                  key={index}
                  className="p-2 rounded bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700"
                >
                  {log.type === 'start' ? (
                    <div className="flex items-center gap-2">
                      <span className="text-blue-500">▶</span>
                      <span className="text-sm font-medium">{log.subagent_display}</span>
                      <span className="text-xs text-gray-500">{log.objective}</span>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <span className={log.success ? "text-green-500" : "text-red-500"}>
                        {log.success ? "✓" : "✗"}
                      </span>
                      <span className="text-sm">{log.summary}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 🔥 三流架构：历史消息中的工具调用记录 */}
        {tool_calls && tool_calls.length > 0 && (
          <div className="border rounded-lg bg-purple-50 dark:bg-purple-950 overflow-hidden">
            <div className="px-3 py-2 border-b border-purple-200 dark:border-purple-800">
              <h4 className="text-sm font-medium text-purple-900 dark:text-purple-100">
                🔧 工具调用
              </h4>
            </div>
            <div className="p-2 space-y-1 max-h-48 overflow-y-auto">
              {tool_calls.map((call, index) => (
                <div
                  key={index}
                  className="p-2 rounded bg-white dark:bg-purple-900 text-xs"
                >
                  {call.type === 'start' ? (
                    <div className="text-purple-700 dark:text-purple-300">
                      ▶ {call.tool_display_name || call.tool_name}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <span className={call.success ? "text-green-500" : "text-red-500"}>
                        {call.success ? "✓" : "✗"}
                      </span>
                      <span className="text-purple-900 dark:text-purple-100">
                        {call.result_summary || '完成'}
                      </span>
                      {call.duration_ms && (
                        <span className="text-purple-500 text-xs">
                          ({call.duration_ms}ms)
                        </span>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 🔥 Artifact 卡片（Planning Mode） */}
        {message.artifact && (
          <ArtifactCard
            artifact={message.artifact}
            isStreaming={isStreaming}
          />
        )}

        {/* 最终总结 - 流式时用纯文本，结束后用 Markdown 渲染 */}
        {content && !message.artifact && (
          <div className="pt-3 border-t border-gray-100 dark:border-gray-800">
            {isStreaming ? (
              /* 流式输出：纯文本渲染，避免频繁 Markdown 解析 */
              <div className="text-sm leading-relaxed text-gray-900 dark:text-gray-100 whitespace-pre-wrap break-words">
                {content}
                <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
              </div>
            ) : (
              /* 流式结束：Markdown 渲染 */
              <div className="prose prose-sm dark:prose-invert max-w-none prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0 prose-headings:font-semibold prose-h1:text-lg prose-h2:text-base prose-h3:text-sm prose-h1:my-2 prose-h2:my-1.5 prose-h3:my-1">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {content}
                </ReactMarkdown>
              </div>
            )}
          </div>
        )}

        {/* 阶段展示 - 移到内容之后，这样加载状态就在消息下方 */}
        {phases.map((phase, index) => (
          <PhaseCard
            key={phase.id || `phase-${index}`}
            phase={phase}
            isActive={isStreaming && index === phases.length - 1}
          />
        ))}

        {/* 🔥 时间戳和Token统计 */}
        <div className="flex items-center gap-3 text-[10px] text-muted-foreground/60 flex-wrap">
          <span>{new Date(timestamp).toLocaleTimeString()}</span>
          <TokenStats
            tokens_used={tokens_used}
            prompt_tokens={prompt_tokens}
            completion_tokens={completion_tokens}
            cache_hit_tokens={cache_hit_tokens}
            cache_hit_rate={cache_hit_rate}
            tokens_saved={tokens_saved}
            showCost={true}
          />
        </div>
      </div>
    </div>
  )
}

