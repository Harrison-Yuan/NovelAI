/**
 * 工具调用时间线 — 开发者模式
 *
 * 从 ChatMessage 的 called_tools 字段读取工具调用信息，
 * 以时间线形式展示，不影响主内容区的 Markdown 渲染。
 *
 * 设计哲学：
 * - 不修改对话历史结构，纯前端渲染层
 * - 在内容下方折叠展示
 */

import React, { useState } from 'react'
import { ChevronRight, Bug } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChatMessage } from '@/types/chat.types'

interface ToolTimelineProps {
  message: ChatMessage
}

// ─── 工具图标映射 ───
const TOOL_ICONS: Record<string, string> = {
  read_file: '📖',
  write_file: '✏️',
  edit_file: '✏️',
  glob: '🔍',
  grep: '🔎',
  search: '🧠',
  search_knowledge: '🔍',
  search_web: '🌐',
  ask_user: '💬',
  search_chapters_semantic: '🔍',
  search_entities_events: '👤',
  query_graph: '🕸️',
}

// ─── 工具调用卡片 ───
const ToolCallCard: React.FC<{
  toolName: string
  args: Record<string, string>
  success: boolean
  summary?: string
}> = ({ toolName, args, success, summary }) => {
  const [expanded, setExpanded] = useState(false)
  const icon = TOOL_ICONS[toolName] || '🔧'

  // 提取显示文本
  const displayText = summary || args.file_path || args.query || toolName

  return (
    <div className="border border-green-200/50 dark:border-green-800/50 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-green-700 dark:text-green-400 hover:bg-green-50/50 dark:hover:bg-green-950/30 transition-colors"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform shrink-0", expanded && "rotate-90")}
        />
        <span>{icon}</span>
        <span className="flex-1 text-left truncate">{displayText}</span>
        {!success && <span className="text-red-500">❌</span>}
        {!expanded && displayText.length > 40 && (
          <span className="text-green-500/50 text-[10px]">展开</span>
        )}
      </button>
      {expanded && (
        <div className="px-3 py-2 text-xs text-green-800 dark:text-green-200 bg-green-50/30 dark:bg-green-950/20 space-y-1">
          <div className="font-medium">{toolName}</div>
          {Object.keys(args).length > 0 && (
            <pre className="text-[10px] whitespace-pre-wrap break-all opacity-70">
              {JSON.stringify(args, null, 2)}
            </pre>
          )}
          {summary && (
            <div className="pt-1 border-t border-green-200/20 dark:border-green-800/20">
              {summary}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ─── 主组件 ───
export const ToolTimeline: React.FC<ToolTimelineProps> = ({ message }) => {
  const [expanded, setExpanded] = useState(false)
  const { called_tools = [], metadata, logs } = message

  if (!called_tools.length && !logs?.length && !metadata) return null

  return (
    <div className="border-t border-gray-200 dark:border-gray-700 pt-2 mt-2">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors"
      >
        <ChevronRight
          className={cn("h-3 w-3 transition-transform shrink-0", expanded && "rotate-90")}
        />
        <Bug className="h-3 w-3" />
        <span>
          Dev
          {called_tools.length > 0 && ` · ${called_tools.length} 次调用`}
          {metadata?.tokens != null && ` · ${metadata.tokens} tokens`}
        </span>
      </button>

      {expanded && (
        <div className="mt-2 space-y-1.5">
          {/* 工具调用列表 */}
          {called_tools.map((tc, i) => (
            <ToolCallCard
              key={`tool-${i}`}
              toolName={tc.name}
              args={tc.args}
              success={tc.success}
              summary={tc.summary}
            />
          ))}

          {/* 旧版 logs 兼容 */}
          {logs && logs.length > 0 && (
            <div className="text-[11px] text-gray-400 dark:text-gray-500 px-1 pt-1">
              <span className="font-medium">日志 ({logs.length} 条):</span>
              {logs.map((log, i) => (
                <div key={`log-${i}`} className="truncate opacity-70">
                  [{log.log_type}] {log.content.slice(0, 80)}
                </div>
              ))}
            </div>
          )}

          {/* 元数据 */}
          {metadata && Object.keys(metadata).length > 0 && (
            <div className="text-[11px] text-gray-400 dark:text-gray-500 px-1 pt-1">
              <pre className="text-[10px] whitespace-pre-wrap break-all opacity-60">
                {JSON.stringify(metadata, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default ToolTimeline
