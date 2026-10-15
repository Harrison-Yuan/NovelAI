import { useEffect, useRef, useState, useCallback } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useChatStream } from '@/hooks/useChatStream'
import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { AgentTurnCard } from '@/components/agent/AgentTurnCard'
import { TaskChangeCard } from './TaskChangeCard'
import { SessionHistoryDialog } from './SessionHistoryDialog'
import { JobsStrip } from './JobsStrip'
import { getChatSessions, chatApi } from '@/api/chat.api'
import { useModelInventory } from '@/hooks/useModelInventory'
import { openModelKeyDialog } from '@/stores/modelKeyDialog.store'
import {
  Send,
  Plus,
  Loader2,
  Sparkles,
  History,
  StopCircle,
  Lightbulb,
  Wand2,
  Users,
  AlertTriangle,
  CornerDownLeft,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { planUnsentRestore, streamBreakNotice } from '@/lib/unsentInput'
import { useToast } from '@/hooks/use-toast'
import './chat-panel.css'

/** 一轮是否真的结束了（措辞与后端的 `turn/end` 同一份）。
 *  没结束的那轮不给「从这里继续」：它还没有"之后"。 */
const SETTLED = new Set(['completed', 'failed', 'truncated', 'interrupted'])

export function ChatPanel() {
  const {
    currentInput,
    setCurrentInput,
    startNewSession,
    adoptSession,
    setCurrentSession,
    currentSessionId,
    selectedModel,
    setSelectedModel,
  } = useChatStore()

  const { currentNovel, currentChapter } = useNovelStore()
  const { toast } = useToast()

  const [sessionHistoryOpen, setSessionHistoryOpen] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)
  const [continuingTurn, setContinuingTurn] = useState<number | null>(null)
  // 这一次失败已经以**作者读得懂的那句话**喊过了（"没送出去 + 原文已退回"，或"这一轮断了"）。
  // onUnsent / onStreamBreak 都先于 onError 触发，用它把随后那条原始 error.message 压掉，
  // 一次失败只说一次——而 `Failed to fetch` 那句英文正是 onError 里剩下的唯一内容。
  const announcedRef = useRef(false)

  // 模型清单（b1）：可选项、默认选中、"现在能不能发"全部来自后端那一份答复——
  // 而它读的是本机那份用户配置（用户在界面里填的 key）。
  // 取数时序与「去配置」判据在 `hooks/useModelInventory`（第一屏 `EmptyEditor` 用同一个），
  // 这里**不列表也不判可用性**：那两个产地分别在后端的 `desktop_aliases` 与那份文件里。
  const { picker: modelPicker, needsKey, reload: loadInventory } = useModelInventory(selectedModel)

  // 消息列表 = 会话过程投影。历史与实时是同一份形状：切会话时 `open()` 读全量投影，
  // 跑起来之后 SSE 推的补丁往同一份状态上并（见 hooks/useChatStream）。
  const {
    turns,
    diagnostics,
    activeTurn,
    isStreaming,
    childView,
    loadChild,
    send,
    cancel: cancelStream,
    open,
    reset: resetStream,
    hydrate,
  } = useChatStream({
    onError: (error) => {
      console.error('Chat error:', error)
      // 已经用人话喊过一发了（没送出去 / 断流）。这里再叠一条原始 error.message
      // （`Failed to fetch`、`HTTP error! status: 500`）只会把两件事搅成一条天书，
      // 而作者读不懂那句英文。
      if (announcedRef.current) {
        announcedRef.current = false
        return
      }
      toast({
        title: '错误',
        description: error.message || '发送消息失败',
        variant: 'destructive',
      })
    },
    // 收到过帧之后这条连接断了（第 6 格那一半）。它与"没送出去"必须说**两句不同的话**：
    // 这一轮已经进去了、稿子可能已经改了一半，叫他原样重发会让同一句话长出两轮。
    onStreamBreak: () => {
      announcedRef.current = true
      toast({
        title: '这一轮断了',
        description: streamBreakNotice(),
        variant: 'destructive',
      })
    },
    // 一帧都没收到 = 这轮在后端根本没开始处理（连接被拒 / 499 / 重启空窗里挂到超时）。
    // 那句话只存在于作者手里：输入框是发送时就清空的，不退回就是悄悄吞掉一条。
    onUnsent: (message) => {
      announcedRef.current = true
      const plan = planUnsentRestore(useChatStore.getState().currentInput, message)
      if (plan.kind === 'keep') {
        // 作者已经在打下一句：宁可丢上一条，也不能吃掉眼前的字
        toast({
          title: '上一条没有送出',
          description: '后端没有开始处理它。输入框里现在是新的一句，上一条请重发。',
          variant: 'destructive',
        })
        return
      }
      setCurrentInput(plan.text)
      toast({
        title: '这条没送出去',
        description: '后端没有应答（多半正在重启）。原文已退回输入框，稍等一下再发一次。',
        variant: 'destructive',
      })
    },
    // 后端给新会话发的号到了。这里必须同时把"已经读过谁"那格填上：
    // 不填的话下面那个读投影的 useEffect 会因为"会话号变了"去 GET 一次，
    // 而那次 GET 会把正在跑的这条流标成已完成 —— 过程就此停更。
    onSessionAdopted: (sessionId) => {
      lastLoadedSessionRef.current = sessionId
      adoptSession(sessionId)
    },
  })

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const scrollContainerRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const lastLoadedSessionRef = useRef<string | null>(null)

  // 🔥 用户滚动状态：自动滚底 vs 用户主动查看历史
  // 默认自动滚底，用户向上滚动时暂停，滚回底部时恢复
  const [autoScroll, setAutoScroll] = useState(true)

  // 检测滚动位置，决定是否继续自动滚底
  const handleScroll = useCallback(() => {
    const container = scrollContainerRef.current
    if (!container) return

    const { scrollTop, scrollHeight, clientHeight } = container
    // 距底部 100px 以内视为"在底部"
    const isNearBottom = scrollHeight - scrollTop - clientHeight < 100

    if (isNearBottom && !autoScroll) {
      setAutoScroll(true)
    } else if (!isNearBottom && autoScroll) {
      setAutoScroll(false)
    }
  }, [autoScroll])

  // 自动滚动到底部 — 仅在 autoScroll=true 时跟随最新内容
  useEffect(() => {
    if (autoScroll && messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: 'auto' })
    }
  }, [turns, activeTurn, isStreaming, autoScroll])

  // 切会话 / 组件挂载：读那份会话的投影。只有这一个入口 ——
  // 没有"历史那套形状 + 实时那套形状"两回事，所以也没有两者对不上的可能（P12）。
  useEffect(() => {
    if (!currentSessionId) return
    if (lastLoadedSessionRef.current === currentSessionId) return
    lastLoadedSessionRef.current = currentSessionId
    console.log('🔄 恢复会话投影:', currentSessionId)
    open(currentSessionId)
  }, [currentSessionId, open])

  // 进一个作品时自动接上最后一次会话 —— 每个作品只做一次。
  //
  // 它刻意**不**把 currentSessionId 放进依赖：这个 effect 会写它。写成依赖就是
  // "我改了我自己再看着我自己改"，具体坏法是：用户点「新对话」把号清成 null，
  // 这个 effect 立刻重新跑一遍又把"最后一次会话"读回来 —— 新会话永远开不出去。
  // 所以判据取一次性的 ref，读当前值走 getState()（读了不依赖）。
  const autoLoadedWorkRef = useRef<string | null>(null)
  useEffect(() => {
    const workId = currentNovel?.id ? String(currentNovel.id) : null
    if (!workId || autoLoadedWorkRef.current === workId) return
    autoLoadedWorkRef.current = workId

    const initializeSession = async () => {
      if (useChatStore.getState().currentSessionId) {
        // 已经有会话（页面刷新恢复的），上面那个 useEffect 已经把投影读进来了
        return
      }
      try {
        const response = await getChatSessions()
        const sessions = response.success ? response.data.sessions : []
        if (sessions.length > 0) {
          // 已按 updated_at 倒序，第一条就是最近那次
          console.log('📂 自动加载最后会话:', sessions[0].session_id, sessions[0].title)
          setCurrentSession(sessions[0].session_id)
        }
        // 一条会话都没有 → 什么都不做：没有会话就是"新对话"的本来形状，
        // 不需要凭空造一个号来表达它。
      } catch (error) {
        console.error('初始化会话失败:', error)
      }
    }

    void initializeSession()
  }, [currentNovel?.id, setCurrentSession])

  // 自动调整 textarea 高度
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px'
    }
  }, [currentInput])

  const handleSend = async () => {
    if (!currentInput.trim() || isStreaming) return

    // 检查是否选择了作品
    if (!currentNovel?.id) {
      // 这句话没有对应的"一轮运行"，所以它不进投影（投影只折事件流里发生过的事）
      toast({
        title: '请先选择作品',
        description: '选中一部作品之后，我才能帮助您进行创作。',
      })
      return
    }

    // 没有可用模型就不发这一轮。以前这里会把写死的 `'deepseek'` 递出去，而本机可能根本没配 key
    // （3b 之前没人知道）；现在缺的是"这台机器还没粘 key"，那就把那一行话顶出来一次，
    // 而不是发一个必然失败的请求让作者对着"AI 没反应"猜。
    const model = modelPicker.selected
    if (!modelPicker.canSend || model === null) {
      toast({
        title: '模型暂不可用',
        description: modelPicker.notice || '请先在下方选一个可用的模型。',
      })
      return
    }

    const userMessage = currentInput
    setCurrentInput('')

    // 用户那句话由传输层写进事件流，并由投影带回来（`turn.user_text`）——
    // 这里不再自己 push 一条气泡：那会长成"聊了什么"的第二份事实，实时与刷新各画各的。
    await send(userMessage, {
      session_id: currentSessionId, // 传递当前会话ID
      work_id: currentNovel.id,
      current_chapter: currentChapter?.id,
      model,
    })
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    // 🔥 IME 组合态（拼音/五笔候选词上屏）按 Enter 是"确认候选词"，不能触发发送。
    // isComposing=true 时 keydown 依旧触发且 key='Enter'，必须显式排除，否则候选词会被直接发出去。
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleNewSession = () => {
    // 清空投影（新会话还没有事件流，也就没有任何可折的东西）
    resetStream()
    // 重置加载标记
    lastLoadedSessionRef.current = null
    // "新对话"= 还没有会话。号等后端发：第一条消息发出去之后，它随第一帧回来，
    // 由下面的 onSessionAdopted 接住。
    startNewSession()
  }

  const handleSessionChange = async (sessionId: string | null) => {
    console.log('🔄 切换会话:', sessionId)

    // ✅ 更新 store 中的 currentSessionId；投影由 useEffect 去读
    if (sessionId) {
      const { setCurrentSession } = useChatStore.getState()
      setCurrentSession(sessionId)
      lastLoadedSessionRef.current = sessionId
      open(sessionId)
    } else {
      lastLoadedSessionRef.current = null
      resetStream()
    }
  }

  // 「从这里继续」：把到这一轮为止的进展复制成一条新会话，从这里换个方向走。
  // 界面上不问"分叉"、不挑边界、不起标题：这三件事作者都没意见。
  // 边界由后端按轮号算（`SessionEventLog.turn_boundary`），标题沿用现在的名字。
  const handleContinueFromTurn = async (turn: number) => {
    if (!currentSessionId || continuingTurn !== null) return
    setContinuingTurn(turn)
    try {
      const data = await chatApi.continueFromTurn(currentSessionId, turn)
      await handleSessionChange(data.session_id)
      toast({
        title: '已从这里继续',
        description:
          '新会话带上了到这一轮为止的全部进展，原来那条没动（「历史对话」里可以切回去）。',
      })
    } catch (error) {
      console.error('从这里继续失败:', error)
      toast({
        title: '这一轮还开不出去',
        description: '等它跑完（或取消它）之后再试一次。',
        variant: 'destructive',
      })
    } finally {
      setContinuingTurn(null)
    }
  }

  // 🔥 取消当前请求
  const handleCancel = async () => {
    if (!currentSessionId || !isStreaming) return

    setIsCancelling(true)
    try {
      // 1. 断开前端 SSE 连接
      cancelStream()

      // 2. 通知后端取消
      await chatApi.cancelSession(currentSessionId)

      toast({
        title: '已取消',
        description: '当前操作已取消',
      })
      console.log('✅ 请求已取消:', currentSessionId)
    } catch (error) {
      console.error('取消请求失败:', error)
      toast({
        title: '取消失败',
        description: '无法取消当前操作',
        variant: 'destructive',
      })
    } finally {
      setIsCancelling(false)
    }
  }

  return (
    <div className="w-full bg-white dark:bg-[#1c1c1e] border-l border-line-1 flex flex-col h-full">
      {/* 头部 - Cursor 风格 */}
      <div className="flex items-center justify-between px-4 h-12 shrink-0 border-b border-line-1">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-gradient-to-br from-blue-500 to-purple-600">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="text-[13px] font-semibold text-ink-primary">妙笔生花</span>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="新对话"
            onClick={handleNewSession}
          >
            <Plus className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="历史对话"
            onClick={() => setSessionHistoryOpen(true)}
          >
            <History className="h-4 w-4" />
          </Button>
        </div>
      </div>
      {/* 会话历史对话框 */}
      <SessionHistoryDialog
        open={sessionHistoryOpen}
        onOpenChange={setSessionHistoryOpen}
        currentSessionId={currentSessionId}
        onSessionChange={handleSessionChange}
        onNewSession={handleNewSession}
      />

      {/* 消息列表 - Cursor 风格 */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto overflow-x-hidden chat-scrollbar"
      >
        {turns.length === 0 && !isStreaming ? (
          <div className="flex flex-col items-center justify-center h-full text-center px-6 space-y-6">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center">
              <Sparkles className="h-8 w-8 text-white" />
            </div>
            <div>
              <h3 className="text-lg font-semibold mb-2">AI 小说助手</h3>
              <p className="text-sm text-muted-foreground max-w-xs">
                我可以帮你生成内容、优化文本、设计人物、润色语言...
              </p>
            </div>
            <div className="grid grid-cols-1 gap-2 w-full max-w-sm text-xs">
              <button className="px-3 py-2 rounded-lg border border-line-1 bg-surface-1 hover:bg-surface-2 text-left suggestion-button flex items-center gap-2 transition-colors">
                <Lightbulb className="h-3.5 w-3.5 text-warning" />
                帮我优化选中的文本
              </button>
              <button className="px-3 py-2 rounded-lg border border-line-1 bg-surface-1 hover:bg-surface-2 text-left suggestion-button flex items-center gap-2 transition-colors">
                <Wand2 className="h-3.5 w-3.5 text-brand-500" />
                生成一段场景描写
              </button>
              <button className="px-3 py-2 rounded-lg border border-line-1 bg-surface-1 hover:bg-surface-2 text-left suggestion-button flex items-center gap-2 transition-colors">
                <Users className="h-3.5 w-3.5 text-info" />
                设计一个角色
              </button>
            </div>
          </div>
        ) : (
          <div className="py-4 space-y-4">
            {/* 一轮 = 作者那句话 + Agent 干过的一切。二者来自同一份投影，
                所以刷新前后是同一个形状，不需要这里再拼一次。 */}
            {turns.map((turn) => (
              <div key={turn.turn} className={cn('space-y-2', turn.voided && 'opacity-[0.72]')}>
                {/* 作废的一轮：留在原处、画成已撤回。措辞必须同时压住两种误读 ——
                    作者以为记录被删了（其实一字未少），或以为 AI 还记得（其实已经不记得了）。 */}
                {turn.voided && (
                  <div className="px-4 text-[11px] text-ink-tertiary">
                    这一轮已被撤回 —— 记录还在这里，但 AI 不再记得它
                  </div>
                )}
                {turn.user_text && (
                  <div className="flex items-center justify-end gap-2 px-4">
                    {/* 只有真正结束的一轮才给这个动作：还在跑的那一轮没有"之后" */}
                    {currentSessionId && !isStreaming && SETTLED.has(turn.status ?? '') && (
                      <button
                        onClick={() => handleContinueFromTurn(turn.turn)}
                        disabled={continuingTurn !== null}
                        className="shrink-0 flex items-center gap-1 text-[11px] text-ink-tertiary hover:text-brand transition-colors disabled:opacity-50"
                        title="把到这一轮为止的进展复制成一条新会话，从这里换个方向继续；这条会话不动"
                      >
                        {continuingTurn === turn.turn ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <CornerDownLeft className="h-3 w-3" />
                        )}
                        从这里继续
                      </button>
                    )}
                    <div
                      className={cn(
                        'max-w-[85%] bg-brand text-white rounded-2xl px-4 py-2.5 shadow-sm message-animate-user',
                        // 划线只划作者那一问：Agent 的过程格里划线会盖掉工具结果，
                        // 而"这一轮被撤了"上面那行已经说过一次了，不必逐格重复
                        turn.voided && 'line-through decoration-2'
                      )}
                    >
                      <div className="text-[13px] leading-relaxed whitespace-pre-wrap break-words">
                        {turn.user_text}
                      </div>
                    </div>
                  </div>
                )}
                <AgentTurnCard
                  turn={turn}
                  streaming={isStreaming && turn.turn === activeTurn}
                  onOpenSession={handleSessionChange}
                  childView={childView}
                  loadChild={loadChild}
                />
                {/* 任务改动卡：这一轮 AI 动过稿才出现。轮号只在会话内有意义，
                    所以会话 id 必须一路传准 —— 传错等于退掉别人会话的同一轮。 */}
                <TaskChangeCard
                  sessionId={currentSessionId ?? ''}
                  turn={turn}
                  settled={!isStreaming && SETTLED.has(turn.status ?? '')}
                  hydrate={hydrate}
                />
              </div>
            ))}

            {/* 投影没折出这一轮、但流已经在跑（例如第一个补丁还没到）：
                给一个占位，别让人以为点没反应。 */}
            {isStreaming && activeTurn === null && (
              <div className="px-4 py-2 text-[12px] text-gray-400 flex items-center gap-2">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> 正在开始…
              </div>
            )}

            {/* 投影自己在喊"这里少了一点什么"：这是关于事件流的话，不属于任何一轮，
                所以画在过程外面，而且绝不静默吞掉（规格 §7.4）。 */}
            {diagnostics.length > 0 && (
              <div className="mx-4 rounded-lg border border-amber-300/60 dark:border-amber-700/60 bg-amber-50/60 dark:bg-amber-950/25 px-3 py-2 space-y-1">
                <div className="flex items-center gap-1.5 text-[12px] font-medium text-amber-700 dark:text-amber-400">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  事件流有 {diagnostics.length} 处对不上（下面的过程可能有缺格，或某格配错了对象）
                  {diagnostics.length > 5 && (
                    <span className="font-normal opacity-80">只列出最近 5 条</span>
                  )}
                </div>
                {diagnostics.slice(-5).map((d, i) => (
                  <div
                    key={`${d.kind}_${i}`}
                    className="text-[11px] text-amber-700/80 dark:text-amber-400/80"
                  >
                    {d.kind}
                    {d.seq != null && ` #${d.seq}`}：{d.detail}
                  </div>
                ))}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>
      {/* 输入框 - Cursor 风格 */}
      <div className="border-t border-line-1 p-3">
        {/* 任务队列就在输入框上方：有活在跑才出现，没有就整块不占位 */}
        <JobsStrip />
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
              onClick={handleCancel}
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
              onClick={handleSend}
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
        {modelPicker.notice && (
          <div className="mt-1 flex items-start gap-2 text-[10px] leading-snug text-warning">
            <span className="flex-1">{modelPicker.notice}</span>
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
            {/* 点开就重新问一次：这是作者"自己去看能不能用"的动作。
                b1 之后这一问读的是本机那份配置（不花钱、不出网），所以不必再节流。 */}
            <select
              value={modelPicker.selected ?? ''}
              onChange={(e) => setSelectedModel(e.target.value)}
              onClick={() => void loadInventory()}
              className="text-[10px] bg-surface-1 border border-line-1 rounded px-2 py-0.5 cursor-pointer hover:bg-surface-2 transition-colors disabled:cursor-not-allowed disabled:opacity-60"
              // 只有一轮在跑时才禁用。清单不可用时**不许**连着禁用一起上：那正好把
              // "点一下重新问一次"这个动作在最需要它的时候关掉（灰着也没法点）。
              disabled={isStreaming}
            >
              {modelPicker.options.length === 0 ? (
                <option value="">（无可用模型）</option>
              ) : (
                <>
                  {modelPicker.selected === null && <option value="">请选择模型</option>}
                  {modelPicker.options.map((model) => (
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
    </div>
  )
}
