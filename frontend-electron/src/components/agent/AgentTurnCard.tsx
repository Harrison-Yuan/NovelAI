/**
 * 一轮过程的卡片 —— 渲染的是**后端折好的投影节点**，不是这里推出来的结构
 *
 * 取代 `AgentMessageCard`：那份组件自己按 round 分组 thinkingSteps、
 * 找最后一个 reply 当结论、从 called_tools 拼"本轮做了什么"。这里一律没有：
 * 顺序 = 节点的到达顺序，结论 = `turn.answer`（后端判定的那一条），
 * 动作 = `ToolNode`（headline 由工具的 presentation 声明给出）。
 *
 * 四条车道对应到版面上：
 * - `next`   → 顶部目标卡（GoalCard，来自 update_goal 的结构化声明）
 * - `now`    → 状态为 running 的那一格（转圈），以及 `turn.live` 的逐字预览
 * - `done`   → 时间线里每一格 ToolNode
 * - `answer` → 底部正文（Markdown）+ 本轮记账
 * 系统提示（NoticeNode）不单独成区：**按发生位置插在时间线里** —— 它曾是
 * "顶到整条链最前的无轮 content"（P3），根因就是被当成了一个独立的堆。
 */

import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ChevronRight, Target } from 'lucide-react'
import { cn } from '@/lib/utils'
import { TokenStats } from '../chat/TokenStats'
import { useDevModeStore } from '@/stores/devMode.store'
import type {
  AttemptNode,
  GoalCard,
  NoticeNode,
  ToolNode,
  TranscriptNode,
  TurnView,
} from '@/types/transcript.types'

interface AgentTurnCardProps {
  turn: TurnView
  /** 这一轮是否正在流式生成（只有尾部那一格该跳动，不是整卡都跳） */
  streaming: boolean
  /** 打开另一条会话（委派那一格用来跳到子的全过程）。不传就没有那个入口。 */
  onOpenSession?: (sessionId: string) => void
}

/** notice 主题 → 语气。后端只存主题（"这是什么"），语气在这里派生：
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

/** 轮次终态。`lost` / `interrupted` 与 `failed` 的区别必须看得见：
 *  前者是"我们不知道结果"，后者是"我们知道它坏了"。 */
const STATUS_BADGE: Record<string, { text: string; tone: string }> = {
  failed: { text: '本轮失败', tone: 'text-red-600 dark:text-red-400' },
  truncated: { text: '撞到上限，未收尾', tone: 'text-amber-600 dark:text-amber-400' },
  interrupted: { text: '已取消', tone: 'text-gray-500 dark:text-gray-400' },
}

const TOOL_STATE_MARK: Record<string, string> = {
  running: 'text-blue-500',
  ok: 'text-green-600 dark:text-green-400',
  error: 'text-red-500',
  lost: 'text-amber-500',
}

/** 子运行的结局（由子自己那条流的 turn/end 派生，不是这里推的）。
 *  四种分开写是因为作者的下一步动作不同：超时是"改小点或调大闸"，取消是"我不要了"。 */
const DELEGATION_STATE_LABEL: Record<string, string> = {
  completed: '做完了',
  failed: '失败了',
  timeout: '超时被停下',
  cancelled: '被取消',
}

function firstLine(text: string): string {
  const i = text.indexOf('\n')
  return i === -1 ? text : text.slice(0, i)
}

/** 生成态摘要取末行 = 此刻在想什么；结束态取首行 = 这段思考的起点 */
function latestLine(text: string): string {
  const v = text.trimEnd()
  const i = v.lastIndexOf('\n')
  return i === -1 ? v : v.slice(i + 1)
}

function Bouncing() {
  return (
    <span className="flex gap-1 ml-1">
      {[0, 150, 300].map((d) => (
        <span
          key={d}
          className="w-1.5 h-1.5 rounded-full bg-purple-500 animate-bounce"
          style={{ animationDelay: `${d}ms` }}
        />
      ))}
    </span>
  )
}

/** 模型这一轮想的与说的（AttemptNode = 落盘的事实）。
 *  思考默认折叠且不因流式而自动展开：那是给模型自己的草稿，不是交付物。 */
const AttemptRow: React.FC<{ node: AttemptNode }> = ({ node }) => {
  const [expanded, setExpanded] = useState(false)
  if (!node.reasoning && !node.text) return null

  return (
    <div className="space-y-1">
      {node.reasoning && (
        <div className="border border-purple-200/50 dark:border-purple-800/50 rounded-lg overflow-hidden">
          <button
            onClick={() => setExpanded(!expanded)}
            className="flex items-center gap-1.5 w-full px-3 py-1.5 text-xs text-purple-600 dark:text-purple-400 hover:bg-purple-50/50 dark:hover:bg-purple-950/30 transition-colors"
          >
            <ChevronRight className={cn('h-3 w-3 transition-transform', expanded && 'rotate-90')} />
            <span>{node.step ? `第 ${node.step} 步思考` : '思考过程'}</span>
          </button>
          {expanded && (
            <div className="px-3 py-2 text-xs text-purple-700 dark:text-purple-300 bg-purple-50/30 dark:bg-purple-950/20 whitespace-pre-wrap break-words leading-relaxed">
              {node.reasoning}
              {node.reasoning_truncated && (
                <div className="mt-1 text-[11px] italic opacity-70">（推理过长，此处已截断）</div>
              )}
            </div>
          )}
          {!expanded && (
            <div className="px-3 py-1.5 -mt-0.5 flex items-center gap-1.5 text-[12px] text-purple-500 dark:text-purple-300 bg-purple-50/60 dark:bg-purple-950/25 border-t border-purple-200/40 dark:border-purple-700/40">
              <span className="font-semibold shrink-0">思路</span>
              <span className="text-purple-400/80 shrink-0">：</span>
              <span className="truncate">{firstLine(node.reasoning)}</span>
            </div>
          )}
        </div>
      )}

      {/* 模型在这一轮说的过渡话（它不是最终答案，所以不进气泡、也不折叠） */}
      {node.text && (
        <div className="prose prose-sm dark:prose-invert max-w-none whitespace-pre-wrap break-words px-1 text-[13px]">
          {node.text}
          {node.text_truncated && <span className="text-[11px] italic opacity-70">（已截断）</span>}
        </div>
      )}
    </div>
  )
}

/** done 车道的一格：一次工具调用。默认只有一行**作品语言**的 headline，
 *  展开才是工具语言（name / args / result）—— 那层细节给开发者模式。 */
const ToolRow: React.FC<{
  node: ToolNode
  isTail: boolean
  devMode: boolean
  onOpenSession?: (sessionId: string) => void
}> = ({ node, isTail, devMode, onOpenSession }) => {
  const [expanded, setExpanded] = useState(false)
  const running = node.state === 'running'
  const detail = node.error || node.result || ''

  return (
    <div className="border border-gray-200/70 dark:border-gray-700/70 rounded-lg overflow-hidden">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 w-full px-2.5 py-1 text-[12px] text-left hover:bg-gray-50 dark:hover:bg-gray-800/60 transition-colors"
      >
        <ChevronRight
          className={cn('h-3 w-3 shrink-0 transition-transform', expanded && 'rotate-90')}
        />
        <span className={cn('shrink-0', TOOL_STATE_MARK[node.state])}>
          {node.state === 'ok'
            ? '✓'
            : node.state === 'error'
              ? '✗'
              : node.state === 'lost'
                ? '？'
                : '●'}
        </span>
        <span className="flex-1 min-w-0 truncate text-gray-700 dark:text-gray-200">
          {node.headline || node.name}
        </span>
        {/* 旧格式的历史：这一格的"调用↔结果"是按到达顺序猜配的，不藏着 */}
        {node.legacy_pairing && (
          <span
            className="shrink-0 text-[10px] px-1 rounded bg-gray-200/70 dark:bg-gray-700/70 text-gray-500 dark:text-gray-400"
            title="这条会话记于改造之前，事件里没有配对凭据（call_id）。结果按到达顺序、同名配对给这次调用；同一轮并发调用同一个工具时可能配错人。"
          >
            旧格式
          </span>
        )}
        {/* 这一格派生了一个子运行：收着也知道下面还有一整条过程可看 */}
        {node.delegation?.child_session_id && (
          <span
            className="shrink-0 text-[10px] px-1 rounded bg-indigo-100/80 dark:bg-indigo-900/50 text-indigo-600 dark:text-indigo-300"
            title="这一格派生了一个独立上下文的子运行。它的全过程单独存成一条会话，展开可以看。"
          >
            子运行
          </span>
        )}
        {node.count != null && (
          <span className="shrink-0 text-[11px] text-gray-400">
            {node.count_total != null ? `${node.count}/${node.count_total}` : node.count}
          </span>
        )}
        {running && isTail && <Bouncing />}
      </button>
      {expanded && (
        <div className="px-2.5 py-2 text-[11px] space-y-1 bg-gray-50/60 dark:bg-gray-900/40 border-t border-gray-200/60 dark:border-gray-700/60">
          {/* 委派：指针 + 一个入口。子的步数与钱**不在这里重述** ——
              点进去看到的是同一份投影，而不是父侧抄来的第二份。 */}
          {node.delegation?.child_session_id && (
            <div className="flex flex-wrap items-center gap-2 pb-1">
              <span className="font-mono text-[10px] text-gray-400 truncate max-w-[16rem]">
                {node.delegation.child_session_id}
              </span>
              {node.delegation.delegation_depth != null && (
                <span className="text-[10px] text-gray-400">
                  第 {node.delegation.delegation_depth} 层
                </span>
              )}
              {node.delegation.state && (
                <span className="text-[10px] text-gray-500 dark:text-gray-400">
                  {DELEGATION_STATE_LABEL[node.delegation.state] || node.delegation.state}
                </span>
              )}
              {onOpenSession && (
                <button
                  onClick={() => onOpenSession(node.delegation!.child_session_id)}
                  className="text-[11px] text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  看它的全过程
                </button>
              )}
            </div>
          )}
          <div className="font-mono text-gray-500 dark:text-gray-400">{node.name}</div>
          {devMode && Object.keys(node.args || {}).length > 0 && (
            <pre className="whitespace-pre-wrap break-all opacity-70 text-gray-500 dark:text-gray-400">
              {JSON.stringify(node.args, null, 2)}
            </pre>
          )}
          {node.locations && node.locations.length > 0 && (
            <div className="text-gray-500 dark:text-gray-400">
              {node.locations.map((l) => (
                <div key={l} className="truncate font-mono">
                  {l}
                </div>
              ))}
            </div>
          )}
          {detail && (
            <div
              className={cn(
                'whitespace-pre-wrap break-words',
                node.error ? 'text-red-600 dark:text-red-400' : 'text-gray-600 dark:text-gray-300'
              )}
            >
              {detail}
              {(node.result_truncated || node.total_chars != null) && (
                <span className="text-[10px] italic opacity-70">
                  {`（部分结果，共 ${node.total_chars ?? '—'} 字）`}
                </span>
              )}
            </div>
          )}
          {node.synthesized && (
            <div className="text-amber-600 dark:text-amber-400">
              结果未知：这一格是崩溃恢复时补写的收尾，工具当时到底成没成功已经查不到了。
            </div>
          )}
          {node.duration_ms != null && (
            <div className="text-[10px] text-gray-400">{Math.round(node.duration_ms)}ms</div>
          )}
        </div>
      )}
    </div>
  )
}

const NoticeRow: React.FC<{ node: NoticeNode }> = ({ node }) => (
  <div className={cn('text-xs leading-relaxed', NOTICE_TONE[node.kind] || NOTICE_TONE.info)}>
    {node.text}
  </div>
)

const GoalRow: React.FC<{ goal: GoalCard }> = ({ goal }) => (
  <div className="flex items-start gap-1.5 rounded-lg bg-blue-50/70 dark:bg-blue-950/30 border border-blue-200/60 dark:border-blue-800/60 px-2.5 py-1.5">
    <Target className="h-3.5 w-3.5 mt-0.5 shrink-0 text-blue-500" />
    <div className="min-w-0">
      <div className="text-[12px] font-medium text-blue-700 dark:text-blue-300 truncate">
        {goal.title || '（未命名目标）'}
      </div>
      <div className="text-[11px] text-blue-500/80 dark:text-blue-400/80">
        {goal.status}
        {/* 模型自报的进度只当自述文本看，**绝不当进度条分母** */}
        {goal.self_reported_progress != null && ` · 自报 ${goal.self_reported_progress}%`}
        {goal.note && ` · ${goal.note}`}
      </div>
    </div>
  </div>
)

/** 逐字预览中的那一格。事实一落地（answer 或同 step 的 attempt）就被清掉，
 *  所以它只代表"此刻还在生成"，不代表另一套历史。
 *
 *  推理那一种只画**当前这一行**：思维链天然冗长无重点，把整段生成过程摊在屏幕上
 *  正是本次要修的症状（长任务一跑，思维链瞬间铺满整屏）。全文由随后落地的
 *  AttemptNode 承担 —— 它可折叠、可展开，且是同一段话的同一格。 */
const LiveRow: React.FC<{ kind: 'content' | 'thought'; text: string }> = ({ kind, text }) => (
  <div
    className={cn(
      'break-words text-[13px]',
      kind === 'thought'
        ? 'flex items-center gap-1.5 text-[12px] text-purple-500/90 dark:text-purple-300/90'
        : 'whitespace-pre-wrap text-gray-700 dark:text-gray-200'
    )}
  >
    {kind === 'thought' && <span className="shrink-0 font-semibold">思路</span>}
    <span className={cn(kind === 'thought' && 'truncate')}>
      {kind === 'thought' ? latestLine(text) : text}
    </span>
    <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-current rounded-sm animate-pulse align-middle" />
  </div>
)

function nodeKey(n: TranscriptNode): string {
  return n.node_id
}

export const AgentTurnCard: React.FC<AgentTurnCardProps> = ({ turn, streaming, onOpenSession }) => {
  const devMode = useDevModeStore((s) => s.isEnabled)
  const badge = turn.status ? STATUS_BADGE[turn.status] : undefined

  if (turn.nodes.length === 0 && !turn.goal && !turn.answer && !turn.live) {
    return streaming ? (
      <div className="px-4 py-2 text-[12px] text-gray-400">
        正在开始…
        <Bouncing />
      </div>
    ) : null
  }

  return (
    <div className="flex px-4">
      <div className="flex-1 min-w-0">
        <div className="bg-white dark:bg-gray-800 rounded-2xl space-y-2 py-1 px-3">
          {turn.goal && <GoalRow goal={turn.goal} />}

          {turn.nodes.map((node, i) => {
            if (node.node_type === 'attempt') {
              return <AttemptRow key={nodeKey(node)} node={node} />
            }
            if (node.node_type === 'notice') return <NoticeRow key={nodeKey(node)} node={node} />
            return (
              <ToolRow
                key={nodeKey(node)}
                node={node}
                isTail={streaming && i === turn.nodes.length - 1}
                devMode={devMode}
                onOpenSession={onOpenSession}
              />
            )
          })}

          {/* 逐字预览中的那一格。事实（answer / 同步长的 attempt）一落地就被清掉，
              所以它只代表"此刻还在生成"，不会与事实并存成两份。 */}
          {turn.live && <LiveRow kind={turn.live.kind} text={turn.live.text} />}

          {turn.answer && (
            <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-headings:font-semibold prose-code:before:content-none prose-code:after:content-none">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{turn.answer}</ReactMarkdown>
            </div>
          )}

          {badge && <div className={cn('text-xs', badge.tone)}>{badge.text}</div>}

          {!!turn.metadata?.tokens && (
            <div className="border-t border-gray-200 dark:border-gray-700 mt-2 pt-1.5">
              <TokenStats
                tokens_used={turn.metadata.tokens}
                prompt_tokens={turn.metadata.prompt_tokens}
                completion_tokens={turn.metadata.completion_tokens}
                cache_hit_rate={turn.metadata.cache_hit_rate}
                tokens_saved={turn.metadata.tokens_saved}
                context_estimated={turn.metadata.context_estimated}
                cost_rmb={turn.metadata.cost_rmb}
                showCost
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default AgentTurnCard
