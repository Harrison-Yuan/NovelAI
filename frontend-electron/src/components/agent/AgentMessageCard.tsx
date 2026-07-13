/**
 * Agent 消息卡片 - 2026 最佳实践 (v2: 时间线渲染)
 * 
 * 按实际执行顺序交错展示思考过程、工具调用、最终回答：
 *   🧠 思考 → 🔧 工具 → 🧠 思考 → 🔧 工具 → 📝 回答
 * 
 * 分层信息披露：
 * - L0: 核心内容（默认展示）
 * - L1: 元数据（底部折叠）
 * - L2: 执行日志（tool_call/push_log 等，时间线展示）
 * - L3: 调试信息（开发者模式）
 */

import React, { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { TokenStats } from '../chat/TokenStats'
import { ResultCardList } from '../chat/ResultCard'
import type { ChatMessage } from '@/types/chat.types'
import { ChevronRight, Bug } from 'lucide-react'
import { cn } from '@/lib/utils'

interface AgentMessageCardProps {
  message: ChatMessage
}

// ─── 工具图标映射 ───
const TOOL_ICONS: Record<string, string> = {
  read_file: '📖',
  write_file: '✏️',
  glob: '🔍',
  grep: '🔎',
  search: '🧠',
  ask_user: '💬',
  search_chapters_semantic: '🔍',
  search_entities_events: '👤',
  query_graph: '🕸️',
}

// ─── 调试信息项（开发者模式） ───
const DebugItem: React.FC<{ item: any }> = ({ item }) => {
  const [expanded, setExpanded] = useState(false)
  return (
    <div className="text-xs px-2 py-1.5 rounded bg-gray-50 dark:bg-gray-900 border border-gray-200 dark:border-gray-700">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full text-left hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform shrink-0", expanded && "rotate-90")}
        />
        <span className="text-gray-700 dark:text-gray-300 truncate">
          {item.event_type || item.id || 'Debug Info'}
        </span>
      </button>
      {expanded && (
        <pre className="mt-1.5 text-[10px] text-gray-700 dark:text-gray-300 whitespace-pre-wrap break-all pl-5 overflow-y-auto" style={{ maxHeight: '200px' }}>
          {JSON.stringify(item, null, 2)}
        </pre>
      )}
    </div>
  )
}

// ─── 思考块组件（可折叠，生成完成后自动折叠） ───
const ThoughtBlock: React.FC<{
  text: string
  isStreaming: boolean
}> = ({ text, isStreaming }) => {
  const [expanded, setExpanded] = useState(false)

  // 🔥 流式生成中自动展开，生成完成后自动折叠
  useEffect(() => {
    if (isStreaming) {
      setExpanded(true)
    } else if (!isStreaming && expanded) {
      // 非流式状态延迟一小段时间再折叠，让用户看到过渡
      const timer = setTimeout(() => setExpanded(false), 300)
      return () => clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStreaming])

  if (!text && !isStreaming) return null
  return (
    <div className="border border-purple-200/50 dark:border-purple-800/50 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-purple-600 dark:text-purple-400 hover:bg-purple-50/50 dark:hover:bg-purple-950/30 transition-colors"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform", expanded && "rotate-90")}
        />
        <span>🧠 思考过程</span>
        {isStreaming && (
          <span className="flex gap-1 ml-1">
            <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '0ms' }} />
            <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '150ms' }} />
            <span className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce" style={{ animationDelay: '300ms' }} />
          </span>
        )}
      </button>
      {expanded && (
        <div className="px-3 py-2 text-xs text-purple-700 dark:text-purple-300 bg-purple-50/30 dark:bg-purple-950/20 whitespace-pre-wrap break-words leading-relaxed">
          {text || (
            <span className="text-purple-400 italic">分析中...</span>
          )}
          {isStreaming && text && (
            <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-purple-400 rounded-sm animate-pulse align-middle" />
          )}
        </div>
      )}
    </div>
  )
}

// ─── 中间回答块（在时间线中） ───
const AnswerBlock: React.FC<{ text: string }> = ({ text }) => (
  <div className="border border-blue-200/50 dark:border-blue-800/50 rounded-lg overflow-hidden">
    <div className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-blue-600 dark:text-blue-400 bg-blue-50/30 dark:bg-blue-950/20">
      <span>💬 回答</span>
    </div>
    <div className="px-3 py-2 text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap break-words leading-relaxed">
      {text}
    </div>
  </div>
)

// ─── 工具调用卡片（可展开） ───
const ToolCallCard: React.FC<{
  toolName: string
  content: string
}> = ({ toolName, content }) => {
  const [expanded, setExpanded] = useState(false)
  const icon = TOOL_ICONS[toolName] || '🔧'
  const display = content.replace(/^[📖✏️🔍🔎🧠💬👤🕸️🔧]\s*/, '')

  return (
    <div className="border border-green-200/50 dark:border-green-800/50 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-green-700 dark:text-green-400 hover:bg-green-50/50 dark:hover:bg-green-950/30 transition-colors"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform", expanded && "rotate-90")}
        />
        <span>{icon}</span>
        <span className="flex-1 text-left">{display}</span>
        {!expanded && content.length > 50 && (
          <span className="text-green-500/50 text-[10px]">展开</span>
        )}
      </button>
      {expanded && (
        <div className="px-3 py-2 text-xs text-green-800 dark:text-green-200 bg-green-50/30 dark:bg-green-950/20 whitespace-pre-wrap break-words leading-relaxed max-h-32 overflow-y-auto">
          {content}
        </div>
      )}
    </div>
  )
}

// ─── 其他日志卡片（dispatch/phase_change 等） ───
const LogCard: React.FC<{
  logType: string
  content: string
}> = ({ logType, content }) => {
  const labels: Record<string, string> = {
    dispatch: '📋 调度',
    phase_change: '🔄 阶段变更',
  }
  return (
    <div className="flex items-start gap-2 text-[11px] text-gray-500 dark:text-gray-400 px-3 py-1">
      <span className="shrink-0">{labels[logType] || logType}</span>
      <span>{content}</span>
    </div>
  )
}


// ═══════════════════════════════════════════════════════
// 主组件
// ═══════════════════════════════════════════════════════

export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  const [showDebug, setShowDebug] = useState(true)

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

  // ─── 时间线：将 logs 按类型分组 ───
  const timelineItems = React.useMemo(() => {
    interface TimelineItem {
      type: 'thought' | 'tool_call' | 'answer' | 'log'
      text: string
      toolName?: string
      logType?: string
    }
    const items: TimelineItem[] = []
    let thoughtBuf: string[] = []

    const flushThought = () => {
      if (thoughtBuf.length > 0) {
        items.push({ type: 'thought', text: thoughtBuf.join('') })
        thoughtBuf = []
      }
    }

    for (const log of logs) {
      if (log.log_type === 'thought') {
        thoughtBuf.push(log.content)
      } else {
        flushThought()
        if (log.log_type === 'tool_call') {
          items.push({ type: 'tool_call', text: log.content, toolName: log.tool_name })
        } else if (log.log_type === 'answer') {
          items.push({ type: 'answer', text: log.content })
        } else {
          items.push({ type: 'log', text: log.content, logType: log.log_type })
        }
      }
    }
    flushThought()

    return items
  }, [logs])

  // ─── 最后一个 thought 是否仍在流式（持续中） ───
  const lastItem = timelineItems[timelineItems.length - 1]
  const lastThoughtStreaming = isThinking && lastItem?.type === 'thought'

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">

        {/* ═══════════ 时间线：思考 → 工具 → 思考 → 工具 ═══════════ */}
        {timelineItems.length > 0 && (
          <div className="space-y-1.5">
            {timelineItems.map((item, i) => {
              const isLast = i === timelineItems.length - 1
              if (item.type === 'thought') {
                return (
                  <ThoughtBlock
                    key={`thought-${i}`}
                    text={item.text}
                    isStreaming={isLast && lastThoughtStreaming}
                  />
                )
              }
              if (item.type === 'tool_call') {
                return (
                  <ToolCallCard
                    key={`tool-${i}`}
                    toolName={item.toolName || ''}
                    content={item.text}
                  />
                )
              }
              if (item.type === 'answer') {
                return (
                  <AnswerBlock
                    key={`answer-${i}`}
                    text={item.text}
                  />
                )
              }
              return (
                <LogCard
                  key={`log-${i}`}
                  logType={item.logType || ''}
                  content={item.text}
                />
              )
            })}
          </div>
        )}

        {/* 无日志但有思考状态（等待首个 SSE 事件前的瞬时状态） */}
        {timelineItems.length === 0 && isThinking && (
          <ThoughtBlock text="" isStreaming={true} />
        )}

        {/* ═══════════ L0: 核心内容 ═══════════ */}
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

        {/* ═══════════ L1: 元数据（底部折叠） ═══════════ */}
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

        {/* ═══════════ L3: 调试信息（开发者模式） ═══════════ */}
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
