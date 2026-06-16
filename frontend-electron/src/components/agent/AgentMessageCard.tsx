/**
 * Agent 消息卡片 - 2026 最佳实践
 * 
 * 分层信息披露：
 * - L0: 核心内容（默认展示）
 * - L1: 元数据（底部折叠）
 * - L2: 执行日志（可选展开）
 * - L3: 调试信息（开发者模式）
 */

import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { TokenStats } from '../chat/TokenStats'
import { ResultCardList } from '../chat/ResultCard'
import type { ChatMessage } from '@/types/chat.types'
import { ChevronRight, Bug, Activity } from 'lucide-react'
import { cn } from '@/lib/utils'

interface AgentMessageCardProps {
  message: ChatMessage
}

// 🔥 调试信息项组件（支持折叠）
const DebugItem: React.FC<{ item: any }> = ({ item }) => {
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="text-xs px-2 py-1.5 rounded bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full text-left hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
      >
        <ChevronRight
          className={cn(
            "h-3 w-3 transition-transform shrink-0",
            expanded && "rotate-90"
          )}
        />
        <span className="text-gray-700 dark:text-gray-300 truncate">
          {item.event_type || item.id || 'Debug Info'}
        </span>
      </button>

      {expanded && (
        <pre
          className="mt-1.5 text-[10px] text-gray-700 dark:text-gray-300 whitespace-pre-wrap break-all pl-5 overflow-y-auto"
          style={{ maxHeight: '200px' }}
        >
          {JSON.stringify(item, null, 2)}
        </pre>
      )}
    </div>
  )
}

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const [showLogs, setShowLogs] = useState(false)
  const [showDebug, setShowDebug] = useState(true)  // 🔥 默认展开开发者模式

  const {
    content,
    isStreaming = false,
    isThinking = false,
    timestamp,
    metadata,
    logs = [],
    debug = [],
    inline_results = [],
    taskReviewRequest
  } = message

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">
        {/* 思考过程：流式 reasoning chunks 拼接为一段文本 */}
        {(() => {
          const thoughtLogs = logs.filter(l => l.log_type === 'thought')
          const thoughtText = thoughtLogs.map(l => l.content).join('')
          if (!thoughtText && !isThinking) return null
          return (
            <div className="flex items-start gap-2 text-sm text-purple-600 bg-purple-50 dark:bg-purple-950 border border-purple-200 dark:border-purple-800 rounded-lg px-3 py-2">
              <span className="mt-0.5 text-xs">🧠</span>
              <span className="whitespace-pre-wrap break-words">
                {thoughtText || (
                  <span className="flex items-center gap-1">
                    思考中
                    <span className="flex gap-1">
                      <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '0ms' }} />
                      <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '150ms' }} />
                      <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '300ms' }} />
                    </span>
                  </span>
                )}
                {isThinking && thoughtText && (
                  <span className="inline-block w-1.5 h-4 ml-0.5 bg-purple-500 rounded-sm animate-pulse align-middle" />
                )}
              </span>
            </div>
          )
        })()}

        {/* L0: 核心内容（默认展示） */}
        {content && (
          <div className="text-sm leading-relaxed text-gray-900 dark:text-gray-100 prose prose-sm max-w-none dark:prose-invert break-words [&_pre]:max-h-[200px] [&_pre]:overflow-y-auto">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {content}
            </ReactMarkdown>
            {isStreaming && (
              <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
            )}
          </div>
        )}

        {/* 📄 结果文件链接卡片 */}
        {inline_results.length > 0 && (
          <ResultCardList results={inline_results} />
        )}

        {/* 任务审核请求 */}
        {taskReviewRequest && (
          <div className="border border-amber-200 bg-amber-50 dark:bg-amber-950/20 dark:border-amber-800 rounded-lg p-3">
            <p className="text-sm text-amber-900 dark:text-amber-100 mb-2">
              ⏸️ {taskReviewRequest.reason}
            </p>
            <div className="flex gap-2">
              {taskReviewRequest.options.map(option => (
                <button
                  key={option.id}
                  className="px-3 py-1.5 text-xs font-medium rounded-md bg-white dark:bg-gray-800 border border-amber-300 dark:border-amber-700 hover:bg-amber-50 dark:hover:bg-amber-900/20 transition-colors"
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* L1: 元数据（底部折叠） */}
        {!isStreaming && metadata && Object.keys(metadata).length > 0 && (
          <div className="flex items-center gap-3 text-[10px] text-muted-foreground/60 flex-wrap pt-1">
            <span>{new Date(timestamp).toLocaleTimeString()}</span>
            <TokenStats
              tokens_used={metadata.tokens || 0}
              prompt_tokens={metadata.prompt_tokens}
              completion_tokens={metadata.completion_tokens}
              cache_hit_rate={metadata.cache_hit_rate}
              showCost={true}
            />
            {metadata.duration && (
              <span>⏱️ {metadata.duration.toFixed(1)}s</span>
            )}
            {/* 🔥 [Harness] 章节写入摘要：file_written + word_count + backup_version */}
            {metadata.file_written && (
              <span className="flex items-center gap-1">
                <span>📄 {metadata.file_written}</span>
                {metadata.word_count != null && (
                  <span className="text-muted-foreground/40">({metadata.word_count} 字)</span>
                )}
              </span>
            )}
            {metadata.backup_version != null && (
              <span
                className="flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-amber-50 dark:bg-amber-950/30 text-amber-600 dark:text-amber-400 border border-amber-200/50 dark:border-amber-800/50 cursor-default"
                title={`写入前已自动备份版本 v${metadata.backup_version}`}
              >
                🔒 v{metadata.backup_version}
              </span>
            )}
          </div>
        )}

        {/* L2: 执行日志（可选展开，过滤掉已在上方展示的 thought） */}
        {(() => {
          const nonThoughtLogs = logs.filter(l => l.log_type !== 'thought')
          if (nonThoughtLogs.length === 0) return null
          return (
          <div className="border-t border-gray-200 dark:border-gray-700 pt-2">
            <button
              onClick={() => setShowLogs(!showLogs)}
              className="flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
            >
              <ChevronRight
                className={cn(
                  "h-3 w-3 transition-transform",
                  showLogs && "rotate-90"
                )}
              />
              <Activity className="h-3 w-3" />
              <span>执行日志 ({nonThoughtLogs.length})</span>
            </button>

            {showLogs && (
              <div className="mt-2 space-y-1">
                {nonThoughtLogs.map(log => (
                  <div
                    key={log.id}
                    className={cn(
                      "text-xs px-2 py-1.5 rounded border-l-2",
                      log.log_type === 'dispatch' && "border-blue-400 bg-blue-50/50 dark:bg-blue-950/30",
                      log.log_type === 'tool_call' && "border-green-400 bg-green-50/50 dark:bg-green-950/30",
                      log.log_type === 'phase_change' && "border-amber-400 bg-amber-50/50 dark:bg-amber-950/30"
                    )}
                  >
                    <div className="flex items-start gap-2">
                      <span className="font-medium text-gray-700 dark:text-gray-300 shrink-0">
                        {log.log_type}:
                      </span>
                      {log.internal_agent && (
                        <span className="text-gray-600 dark:text-gray-400 shrink-0">
                          [{log.internal_agent}]
                        </span>
                      )}
                      <span className="text-gray-800 dark:text-gray-200 flex-1">
                        {log.content}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          )
        })()}

        {/* L3: 调试信息（开发者模式） */}
        {debug && debug.length > 0 && (
          <div className="border-t border-gray-200 dark:border-gray-700 pt-2">
            <button
              onClick={() => setShowDebug(!showDebug)}
              className="flex items-center gap-1.5 text-xs text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
            >
              <ChevronRight
                className={cn(
                  "h-3 w-3 transition-transform",
                  showDebug && "rotate-90"
                )}
              />
              <Bug className="h-3 w-3" />
              <span>调试信息 ({debug.length})</span>
            </button>

            {showDebug && (
              <div className="mt-2 space-y-1">
                {debug.map(item => (
                  <DebugItem key={item.id} item={item} />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

export default AgentMessageCard
