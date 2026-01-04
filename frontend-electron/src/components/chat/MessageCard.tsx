/**
 * 消息卡片组件 - 展示完整的 Agent 回复
 * 包含可折叠的推理过程、按顺序展示的工具执行、最终总结
 */

import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react'
import { type ChatMessage } from '@/types/chat.types'
import { PhaseCard } from './PhaseCard'

interface MessageCardProps {
  message: ChatMessage
  onToggleThinking?: () => void
  onTogglePlanning?: () => void
}

export function MessageCard({
  message,
  onToggleThinking,
  onTogglePlanning
}: MessageCardProps) {
  const {
    content,
    phases = [],
    toolExecutions = [],
    thinkingProcess,
    planningProcess,
    isThinkingCollapsed = false,
    isPlanningCollapsed = false,
    isStreaming = false,
    timestamp,
    tokens_used = 0  // 🔥 添加tokens
  } = message

  // 🔥 格式化tokens显示
  const formatTokens = (tokens: number) => {
    if (tokens >= 1000) {
      return `${(tokens / 1000).toFixed(1)}k`
    }
    return tokens.toString()
  }

  // DeepSeek价格：约5元/百万tokens
  const PRICE_PER_MILLION_TOKENS_RMB = 5
  const costRmb = (tokens_used / 1_000_000) * PRICE_PER_MILLION_TOKENS_RMB

  return (
    <div className="px-4 py-3 message-fade-in">
      <div className="w-full space-y-3 message-animate-assistant">
        {/* 意图分析思考过程 */}
        {thinkingProcess && (
          <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
            <button
              onClick={onToggleThinking}
              className="w-full px-3 py-2 bg-gray-50 dark:bg-gray-800 hover:bg-gray-100 dark:hover:bg-gray-700 flex items-center justify-between text-sm font-medium transition-colors"
            >
              <div className="flex items-center gap-2">
                <span className="text-blue-600 dark:text-blue-400">🤔</span>
                <span>意图分析过程</span>
                {isStreaming && !isThinkingCollapsed && (
                  <Loader2 className="w-3 h-3 animate-spin" />
                )}
              </div>
              {isThinkingCollapsed ? (
                <ChevronRight className="w-4 h-4" />
              ) : (
                <ChevronDown className="w-4 h-4" />
              )}
            </button>

            {!isThinkingCollapsed && (
              <div className="px-3 py-2 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
                <pre className="text-xs text-gray-600 dark:text-gray-400 font-mono whitespace-pre-wrap break-words max-h-40 overflow-y-auto">
                  {thinkingProcess}
                  {isStreaming && !isThinkingCollapsed && (
                    <span className="inline-block w-1 h-3 ml-1 bg-blue-500 rounded-sm animate-pulse" />
                  )}
                </pre>
              </div>
            )}
          </div>
        )}

        {/* 任务规划思考过程 */}
        {planningProcess && (
          <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
            <button
              onClick={onTogglePlanning}
              className="w-full px-3 py-2 bg-gray-50 dark:bg-gray-800 hover:bg-gray-100 dark:hover:bg-gray-700 flex items-center justify-between text-sm font-medium transition-colors"
            >
              <div className="flex items-center gap-2">
                <span className="text-green-600 dark:text-green-400">📋</span>
                <span>任务规划过程</span>
                {isStreaming && !isPlanningCollapsed && (
                  <Loader2 className="w-3 h-3 animate-spin" />
                )}
              </div>
              {isPlanningCollapsed ? (
                <ChevronRight className="w-4 h-4" />
              ) : (
                <ChevronDown className="w-4 h-4" />
              )}
            </button>

            {!isPlanningCollapsed && (
              <div className="px-3 py-2 bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700">
                <pre className="text-xs text-gray-600 dark:text-gray-400 font-mono whitespace-pre-wrap break-words max-h-60 overflow-y-auto">
                  {planningProcess}
                  {isStreaming && !isPlanningCollapsed && (
                    <span className="inline-block w-1 h-3 ml-1 bg-green-500 rounded-sm animate-pulse" />
                  )}
                </pre>
              </div>
            )}
          </div>
        )}

        {/* 工具执行列表 - 按顺序展示 */}
        {toolExecutions.map((tool, index) => (
          <div
            key={`${tool.tool_name}-${tool.step}-${index}`}
            className="flex items-start gap-3 p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800"
          >
            <div className="flex-shrink-0 mt-0.5">
              {tool.status === 'completed' && <span className="text-green-600">✅</span>}
              {tool.status === 'failed' && <span className="text-red-600">❌</span>}
              {tool.status === 'failed_then_corrected' && <span className="text-yellow-600">⚠️→✅</span>}
            </div>

            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 text-sm font-medium text-blue-700 dark:text-blue-300">
                <span>🔧</span>
                <span>{tool.tool_display}</span>
                {tool.timestamp && (
                  <span className="text-xs text-blue-600 dark:text-blue-400">
                    {new Date(tool.timestamp).toLocaleTimeString()}
                  </span>
                )}
              </div>

              {tool.observation && (
                <div className="mt-1 text-sm text-gray-700 dark:text-gray-300">
                  {tool.observation}
                </div>
              )}

              {tool.summary && (
                <div className="mt-2 p-2 bg-white dark:bg-gray-800 rounded text-xs">
                  <pre className="whitespace-pre-wrap break-words">
                    {typeof tool.summary === 'string' ? tool.summary : JSON.stringify(tool.summary, null, 2)}
                  </pre>
                </div>
              )}

              {tool.correction && (
                <div className="mt-2 p-2 bg-yellow-50 dark:bg-yellow-900/20 rounded text-xs border border-yellow-200 dark:border-yellow-800">
                  <div className="font-medium text-yellow-700 dark:text-yellow-300 mb-1">自动纠正：</div>
                  <div className="text-yellow-600 dark:text-yellow-400">{tool.correction.reasoning}</div>
                  {tool.correction.new_parameters && (
                    <div className="mt-1">
                      <span className="text-yellow-700 dark:text-yellow-300">新参数：</span>
                      <pre className="mt-1 text-xs">{JSON.stringify(tool.correction.new_parameters, null, 2)}</pre>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}

        {/* 最终总结 */}
        {content && (
          <div className="pt-3 border-t border-gray-100 dark:border-gray-800">
            <div className="text-[15px] leading-relaxed text-gray-900 dark:text-gray-100 whitespace-pre-wrap break-words">
              {content}
              {isStreaming && (
                <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
              )}
            </div>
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
        <div className="flex items-center gap-3 text-[10px] text-muted-foreground/60">
          <span>{new Date(timestamp).toLocaleTimeString()}</span>
          {tokens_used > 0 && (
            <span className="flex items-center gap-1">
              <span className="text-blue-500">💰</span>
              <span>{formatTokens(tokens_used)} tokens</span>
              <span className="text-gray-400">≈ ¥{costRmb.toFixed(4)}</span>
            </span>
          )}
        </div>
      </div>
    </div>
  )
}

