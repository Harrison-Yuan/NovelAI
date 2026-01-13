/**
 * 消息卡片组件 - 展示完整的 Agent 回复
 * 包含可折叠的推理过程、按顺序展示的工具执行、最终总结
 */

import { ChevronDown, ChevronRight, Loader2, Brain, ClipboardList, Wrench, CheckCircle2, XCircle, AlertCircle } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { type ChatMessage } from '@/types/chat.types'
import { PhaseCard } from './PhaseCard'
import { TokenIcon } from '../ui/StatusIcons'
import { ArtifactCard } from './ArtifactCard'
import { ThinkingSteps } from './ThinkingSteps'
import { ProgressBar } from './ProgressBar'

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
    tokens_used = 0,  // 🔥 总tokens
    prompt_tokens = 0,  // 🔥 输入tokens
    completion_tokens = 0,  // 🔥 输出tokens
    // 🔥 缓存统计
    cache_hit_tokens = 0,
    cache_hit_rate = 0,
    tokens_saved = 0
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
        {/* 🔥 分步思考过程（新版） */}
        {message.thinkingSteps && message.thinkingSteps.length > 0 && (
          <ThinkingSteps steps={message.thinkingSteps} isStreaming={isStreaming} />
        )}

        {/* 🔥 进度条 */}
        {message.progress && message.progress.total > 0 && (
          <ProgressBar
            current={message.progress.current}
            total={message.progress.total}
            percentage={message.progress.percentage}
            message={message.progress.message}
            phase={message.progress.phase}
          />
        )}

        {/* 意图分析思考过程（旧版，兼容） */}
        {thinkingProcess && (
          <div className="border border-gray-200 dark:border-gray-700 rounded-lg overflow-hidden">
            <button
              onClick={onToggleThinking}
              className="w-full px-3 py-2 bg-gray-50 dark:bg-gray-800 hover:bg-gray-100 dark:hover:bg-gray-700 flex items-center justify-between text-sm font-medium transition-colors"
            >
              <div className="flex items-center gap-2">
                <Brain size={16} className="text-blue-600 dark:text-blue-400" />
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
                <ClipboardList size={16} className="text-green-600 dark:text-green-400" />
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
            className="flex items-start gap-2 px-3 py-2 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800"
          >
            {/* 状态图标 */}
            <div className="flex-shrink-0 mt-0.5">
              {tool.status === 'completed' && <CheckCircle2 size={14} className="text-green-600" />}
              {tool.status === 'failed' && <XCircle size={14} className="text-red-600" />}
              {tool.status === 'failed_then_corrected' && <AlertCircle size={14} className="text-yellow-600" />}
            </div>

            {/* 内容 */}
            <div className="flex-1 min-w-0">
              {/* 第一行：工具名称 + 时间戳 */}
              <div className="flex items-center gap-2 text-xs">
                <span className="font-medium text-blue-700 dark:text-blue-300 flex items-center gap-1">
                  <Wrench size={12} />
                  {tool.tool_display}
                </span>
                {tool.timestamp && (
                  <span className="text-blue-500/70 dark:text-blue-400/70">
                    {new Date(tool.timestamp).toLocaleTimeString()}
                  </span>
                )}
                {tool.duration_ms && (
                  <span className="text-gray-400">
                    {(tool.duration_ms / 1000).toFixed(1)}s
                  </span>
                )}
              </div>

              {/* 第二行：结果摘要 */}
              {tool.observation && (
                <div className="mt-0.5 text-sm text-gray-700 dark:text-gray-300 truncate">
                  {tool.observation}
                </div>
              )}

              {/* 纠正信息（如有） */}
              {tool.correction && (
                <div className="mt-1 p-1.5 bg-yellow-50 dark:bg-yellow-900/20 rounded text-xs border border-yellow-200 dark:border-yellow-800">
                  <span className="font-medium text-yellow-700 dark:text-yellow-300">自动纠正：</span>
                  <span className="text-yellow-600 dark:text-yellow-400">{tool.correction.reasoning}</span>
                </div>
              )}
            </div>
          </div>
        ))}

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
          {tokens_used > 0 && (
            <span className="flex items-center gap-1.5">
              <TokenIcon.Coins size={12} />
              <span className="flex items-center gap-0.5 text-green-500">
                <TokenIcon.Up size={10} />
                {formatTokens(prompt_tokens)}
              </span>
              <span className="flex items-center gap-0.5 text-orange-500">
                <TokenIcon.Down size={10} />
                {formatTokens(completion_tokens)}
              </span>
              <span className="text-gray-400">= {formatTokens(tokens_used)}</span>
              {cache_hit_rate > 0 && (
                <span
                  className="flex items-center gap-0.5 text-purple-500"
                  title={`缓存命中 ${formatTokens(cache_hit_tokens)} tokens，节省 ${formatTokens(tokens_saved)} tokens`}
                >
                  <TokenIcon.Cache size={10} />
                  {cache_hit_rate.toFixed(0)}%
                </span>
              )}
              <span className="text-gray-400">≈ ¥{costRmb.toFixed(4)}</span>
            </span>
          )}
        </div>
      </div>
    </div>
  )
}

