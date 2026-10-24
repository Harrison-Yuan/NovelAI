/**
 * 输入框那一排。它独立成一个文件，只有一个理由：**打字不该牵动会话投影那棵树**。
 *
 * 以前的形状：`ChatPanel` 用 `useChatStore()` 整份订阅（没有 selector），输入框的
 * `value` 与 `onChange` 都挂在它身上。于是每敲一个字，实际发生的是
 * ChatPanel re-render → 每一轮的卡片、每一个工具格、每一张任务改动卡全部跟着
 * reconcile 一遍 → 自适应高度那次 `height='auto'` 再读 `scrollHeight` 与
 * 「滚到底」那次 `scrollIntoView` 各来一回**强制同步布局**。
 * 会话一长（几十轮、几百格）手感就发黏 —— 而那几棵树跟这几个字没有任何关系。
 *
 * 「作者正在打的这句话」从来不是会话投影的一部分：它既不在事件流里，也不由投影
 * 决定它长成什么样。所以它住在这一格，用细粒度 selector 只订阅自己那一个字段。
 *
 * 事实源**没有**换地方：还是那份 store 里的 `currentInput`。因为写手不止这里 ——
 * 「一条没送出去」要把原文退回输入框（判据在 `lib/unsentInput`），
 * 悬句那张卡片也要把那句话放回输入框。两处都写同一个字段，才谈得上"输入框里
 * 此刻是什么"只有一个答案。
 */
import { useEffect, useRef } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { selectInlineHunks, useProposalStore } from '@/stores/proposal.store'
import {
  approveLandPendingLabel,
  approveLandPendingNotice,
  showApproveLandPending,
} from '@/lib/approveLandPending'
import { Button } from '@/components/ui/button'
import { Send, StopCircle, Loader2 } from 'lucide-react'
import { openModelKeyDialog } from '@/stores/modelKeyDialog.store'
import type { ModelPicker } from '@/lib/modelCatalog'
import { cn } from '@/lib/utils'
import './chat-panel.css'

interface ChatInputBarProps {
  /**
   * 作者按下发送（或 ⏎）。返回 true = 这一句真的发出去了，输入框随之清空。
   *
   * 为什么由调用方回答"发没发"而不是这里自己清：能不能发是 `ChatPanel` 的判断
   * （有没有选作品、本机有没有可用模型），而那些判据不许在这里长出第二份。
   * 作者被挡下来那一次，字得留在框里 —— 他已经打的东西不该因为一次拒绝消失。
   */
  onSend: (text: string) => boolean
  onCancel: () => void
  /** 一轮在跑：textarea 与发送键禁用，那颗按钮换成「取消」 */
  isStreaming: boolean
  /** 取消已经在路上（断流 + 通知后端 + 读回权威，中间不该让人再点一次） */
  isCancelling: boolean
  /** 模型清单的界面形状：判据与措辞都在 `lib/modelCatalog`，这里只排版 */
  picker: ModelPicker
  /** 那一行说明旁边要不要给「去配置」入口（同一块判据，不自己判） */
  needsKey: boolean
  onModelChange: (alias: string) => void
  /** 点开下拉就重新问一次清单（读本机那份配置，不花钱、不出网） */
  onRecheckModels: () => void
  /** 排在输入框**上面**的那一排（今天是任务队列 `JobsStrip`）。
   *  用 children 而不是把它搬到别的容器里：那根分隔线与那点内边距属于"输入这一区"，
   *  挪出去就是改版式 —— 这一刀只该改"谁订阅那几个字"。 */
  children?: React.ReactNode
}

export function ChatInputBar({
  onSend,
  onCancel,
  isStreaming,
  isCancelling,
  picker,
  needsKey,
  onModelChange,
  onRecheckModels,
  children,
}: ChatInputBarProps) {
  const currentInput = useChatStore((s) => s.currentInput)
  const setCurrentInput = useChatStore((s) => s.setCurrentInput)
  const approveLandPending = useChatStore((s) => s.approveLandPending)
  const setApproveLandPending = useChatStore((s) => s.setApproveLandPending)
  const proposals = useProposalStore((s) => s.proposals)
  const proposalChapterId = useProposalStore((s) => s.chapterId)

  /**
   * 本章摊开着的待审处数。
   *
   * 数法只有 `selectInlineHunks` 这一份（与顶栏那条操作条上的「AI 改动 N 处待审」
   * 同一个来源）：这里若自己按 proposals 再累加一遍 hunk 数，两处迟早各说一套 ——
   * 而这个数字是作者点头的对象，它说错一次，他批的就不是他看见的那一批。
   */
  const pendingHunks = selectInlineHunks(proposals, proposalChapterId).length

  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // 自适应高度：只跟着这几个字走，所以它待在这个组件里
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px'
    }
  }, [currentInput])

  // 有待审项才存在这枚开关，所以本章被处理完（或换了章）时它跟着消失。
  // 消失时留着勾选就是**一个看不见却仍然生效**的授权开关 —— 立刻归零。
  // 值本身仍是"一次一投"，由 `ChatPanel` 在按下发送那一刻花掉（两者各挡一头）。
  useEffect(() => {
    if (approveLandPending && !showApproveLandPending(pendingHunks)) setApproveLandPending(false)
  }, [approveLandPending, pendingHunks, setApproveLandPending])

  const submit = () => {
    const text = currentInput
    if (!text.trim() || isStreaming) return
    if (onSend(text)) setCurrentInput('')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    // 🔥 IME 组合态（拼音/五笔候选词上屏）按 Enter 是"确认候选词"，不能触发发送。
    // isComposing=true 时 keydown 依旧触发且 key='Enter'，必须显式排除，否则候选词会被直接发出去。
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <div className="border-t border-line-1 p-3">
      {children}
      {/* §E5 第二半：作者"这一句顺带把本章摊开的待审改动落了"的那次显式授权。
          没有待审项就整块不渲染（不给一个点了没反应的灰开关），也不记住上次勾没勾。
          勾选只对本轮生效：值由 `ChatPanel` 在发送那一刻读走并写回 false。 */}
      {showApproveLandPending(pendingHunks) && (
        <label
          className="mb-2 flex cursor-pointer items-start gap-1.5 text-[10px] leading-snug text-ink-secondary"
          title={approveLandPendingNotice(pendingHunks)}
        >
          <input
            type="checkbox"
            checked={approveLandPending}
            onChange={(e) => setApproveLandPending(e.target.checked)}
            className="mt-0.5 h-3 w-3 flex-shrink-0 accent-brand"
          />
          <span>{approveLandPendingLabel(pendingHunks)}</span>
        </label>
      )}
      <div className="flex items-center gap-2">
        <textarea
          ref={textareaRef}
          value={currentInput}
          onChange={(e) => setCurrentInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask AI anything... (⏎ to send)"
          className="flex-1 min-h-[44px] max-h-[200px] resize-none rounded-xl border border-line-1 bg-surface-1 px-4 py-3 text-[13px] placeholder:text-ink-tertiary focus:outline-none focus:ring-2 focus:ring-brand/40 focus:border-transparent transition-all chat-textarea"
          disabled={isStreaming}
          rows={1}
        />
        {/* 🔥 根据状态切换发送/取消按钮 - 使用 flex 布局自动居中 */}
        {isStreaming ? (
          <Button
            onClick={onCancel}
            disabled={isCancelling}
            size="icon"
            className="h-10 w-10 rounded-lg transition-all bg-transparent hover:bg-error/10 text-error flex-shrink-0"
            title="取消"
          >
            {isCancelling ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <StopCircle className="h-5 w-5" />
            )}
          </Button>
        ) : (
          <Button
            onClick={submit}
            disabled={!currentInput.trim()}
            size="icon"
            className={cn(
              'h-10 w-10 rounded-lg transition-all chat-button flex-shrink-0',
              currentInput.trim()
                ? 'bg-transparent hover:bg-brand/10 text-brand'
                : 'bg-transparent text-ink-tertiary'
            )}
            title="发送"
          >
            <Send className="h-5 w-5" />
          </Button>
        )}
      </div>
      {/* b1 + 第 6 格：模型不可用时，那一行话必须出现在界面上——
          "模型全灰而没人解释"就是这一格存在的理由。措辞由 `pickerFor` 组装，
          这里不再自己判"能不能用、为什么不能用"。
          b2 补的是后半句：那句解释旁边直接给下一步，而不是让作者自己去菜单里找入口。 */}
      {picker.notice && (
        <div className="mt-1 flex items-start gap-2 text-[10px] leading-snug text-warning">
          <span className="flex-1">{picker.notice}</span>
          {needsKey && (
            <button
              onClick={openModelKeyDialog}
              className="shrink-0 rounded border border-warning/40 px-1.5 py-0.5 text-[10px] transition-colors hover:bg-warning/10"
            >
              去配置
            </button>
          )}
        </div>
      )}
      <div className="mt-2 flex items-center justify-between text-[10px] text-ink-tertiary">
        <span>⇧⏎ for new line</span>
        <div className="flex items-center gap-2">
          <span className="text-[10px]">Model:</span>
          <select
            value={picker.selected ?? ''}
            onChange={(e) => onModelChange(e.target.value)}
            onClick={() => void onRecheckModels()}
            className="text-[10px] bg-surface-1 border border-line-1 rounded px-2 py-0.5 cursor-pointer hover:bg-surface-2 transition-colors disabled:cursor-not-allowed disabled:opacity-60"
            // 只有一轮在跑时才禁用。清单不可用时**不许**连着禁用一起上：那正好把
            // "点一下重新问一次"这个动作在最需要它的时候关掉（灰着也没法点）。
            disabled={isStreaming}
          >
            {picker.options.length === 0 ? (
              <option value="">（无可用模型）</option>
            ) : (
              <>
                {picker.selected === null && <option value="">请选择模型</option>}
                {picker.options.map((model) => (
                  <option key={model.alias} value={model.alias}>
                    {model.alias}
                  </option>
                ))}
              </>
            )}
          </select>
        </div>
      </div>
    </div>
  )
}
