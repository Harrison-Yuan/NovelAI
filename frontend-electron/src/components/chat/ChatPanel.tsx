import { useEffect, useRef, useState, useCallback, useMemo } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useChatStream } from '@/hooks/useChatStream'
import { useNovelStore } from '@/stores/novel.store'
import { SessionHistoryDialog } from './SessionHistoryDialog'
import { JobsStrip } from './JobsStrip'
import { ChatInputBar } from './ChatInputBar'
import { ChatNavRail } from './ChatNavRail'
import { getChatSessions, chatApi } from '@/api/chat.api'
import { useModelInventory } from '@/hooks/useModelInventory'
import {
  Plus,
  Loader2,
  Sparkles,
  History,
  Lightbulb,
  Wand2,
  Users,
  AlertTriangle,
  CornerDownLeft,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { AgentTurnCard } from '@/components/agent/AgentTurnCard'
import { TaskChangeCard } from './TaskChangeCard'
import { AssetChangeCard } from './AssetChangeCard'
import { cn } from '@/lib/utils'
import { planUnsentRestore, streamBreakNotice } from '@/lib/unsentInput'
import { activeNavIndex, buildChatNavItems } from '@/lib/chatNav'
import { useToast } from '@/hooks/use-toast'
import './chat-panel.css'

/** 一轮是否真的结束了（措辞与后端的 `turn/end` 同一份）。 */
const SETTLED = new Set(['completed', 'failed', 'truncated', 'interrupted'])

export function ChatPanel() {
  // **一个字段一条订阅**。以前这里是整份 `useChatStore()`：输入框那几个字因此挂在
  // 这棵树上，每敲一个字就把下面整个会话列表（每一轮的卡片、每一个工具格）重
  // reconcile 一遍，外加自适应高度与滚底各一次强制布局 —— 会话一长就黏。
  // 现在 `currentInput` 归 `ChatInputBar` 自己订阅（它是临时态，不是会话投影的一部分），
  // 这里只留下 `setCurrentInput`：那一条没送出去的原文要退回输入框（见 onUnsent）。
  const currentSessionId = useChatStore((s) => s.currentSessionId)
  const selectedModel = useChatStore((s) => s.selectedModel)
  const setSelectedModel = useChatStore((s) => s.setSelectedModel)
  const setCurrentInput = useChatStore((s) => s.setCurrentInput)
  const startNewSession = useChatStore((s) => s.startNewSession)
  const adoptSession = useChatStore((s) => s.adoptSession)
  const setCurrentSession = useChatStore((s) => s.setCurrentSession)

  const { currentNovel, currentChapter } = useNovelStore()
  const { toast } = useToast()

  const [sessionHistoryOpen, setSessionHistoryOpen] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)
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
    unclaimed,
    activeTurn,
    isStreaming,
    runningSessionId,
    childView,
    loadChild,
    send,
    cancel: cancelStream,
    open,
    reset: resetStream,
    hydrate,
    forgetSession,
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
  const lastLoadedSessionRef = useRef<string | null>(null)

  // 左边缘导航：把"作者说过的每一句"摊成一列刻度。摊平/截断/判位都在
  // `lib/chatNav.ts`（纯函数，测在 `test:lib`），这里只负责量位置与滚动。
  const navItems = useMemo(() => buildChatNavItems(turns, unclaimed), [turns, unclaimed])
  const [navActive, setNavActive] = useState(0)

  /** 每一项锚点在**滚动内容坐标系**里的上沿（与 `scrollTop` 同一把尺子）。 */
  const measureNavOffsets = useCallback((): number[] => {
    const container = scrollContainerRef.current
    if (!container) return []
    const containerTop = container.getBoundingClientRect().top
    const scrollTop = container.scrollTop
    return navItems.map((item) => {
      const el = container.querySelector<HTMLElement>(`[data-chat-nav="${item.key}"]`)
      // 还没渲染出来 / 已被卸载 → NaN，`activeNavIndex` 会跳过这一格
      return el ? el.getBoundingClientRect().top - containerTop + scrollTop : Number.NaN
    })
  }, [navItems])

  /** 落到第 index 项那一轮的开头（留 8px 呼吸，别让上沿贴着视口顶）。 */
  const handleNavJump = useCallback(
    (index: number) => {
      const item = navItems[index]
      const container = scrollContainerRef.current
      if (!item || !container) return
      const el = container.querySelector<HTMLElement>(`[data-chat-nav="${item.key}"]`)
      if (!el) return
      const top =
        el.getBoundingClientRect().top -
        container.getBoundingClientRect().top +
        container.scrollTop -
        8
      container.scrollTo({ top: Math.max(0, top), behavior: 'smooth' })
      setNavActive(index)
    },
    [navItems]
  )

  // 量好的位置放在这里，滚动时**只读缓存**。原先是每个 scroll 事件现量一遍全部锚点：
  // 长会话里那就是每帧 N 次 querySelector + 布局读取，而本文件开头拆订阅治的是同一族病
  // （"会话一长就黏"）—— 导航不该自己把它请回来。
  const navOffsetsRef = useRef<number[]>([])
  const navListRef = useRef<HTMLDivElement>(null)

  // 内容一变就重量：新的一轮、某张过程卡展开都会挪动**后面**那些锚点，
  // 而那些时刻没有滚动事件可依赖。`ResizeObserver` 每帧最多回调一次，
  // 所以流式跑字期间也不会退化成"一帧量好几遍"。
  useEffect(() => {
    const container = scrollContainerRef.current
    if (!container) return
    const remeasure = () => {
      navOffsetsRef.current = measureNavOffsets()
      setNavActive(activeNavIndex(navOffsetsRef.current, container.scrollTop))
    }
    const content = navListRef.current
    if (!content) {
      // 空状态那一屏没有这一层（消息列表被整块换掉了），量一次即可
      remeasure()
      return
    }
    const observer = new ResizeObserver(remeasure)
    observer.observe(content)
    return () => observer.disconnect()
  }, [measureNavOffsets])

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

    // 左边缘刻度跟着滚：读缓存的位置即可，重量交给上面那个观察器
    setNavActive(activeNavIndex(navOffsetsRef.current, scrollTop))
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

  /**
   * 发出去这一句。返回 true = 已受理（输入框随之清空），false = 被挡下、字留在框里。
   *
   * 为什么它是同步的而不是 `async`：作者按一次 ⏎ 只该有一个结果 —— 挡下时那句
   * 拒绝的话已经在屏幕上，而那句已经发出去的话不该因为"等流跑完"而卡在框里。
   * `send` 自己把错误收进 `onError` / `onUnsent` / `onStreamBreak`，不需要这里 await。
   */
  const dispatchMessage = (text: string): boolean => {
    if (!text.trim() || isStreaming) return false

    // 一次只能有一条流：停在别的会话上时，这里再发会把那条正在跑的连接顶掉 ——
    // 旧会话后端还在跑，前端却再也看不见、也取消不了。与其让它悄悄失联，不如先说清楚。
    if (runningSessionId && runningSessionId !== (currentSessionId ?? '')) {
      toast({
        title: '另一条对话正在运行',
        description: '先回到那条对话把它停下，再在这里发送。',
      })
      return false
    }

    // 检查是否选择了作品
    if (!currentNovel?.id) {
      // 这句话没有对应的"一轮运行"，所以它不进投影（投影只折事件流里发生过的事）
      toast({
        title: '请先选择作品',
        description: '选中一部作品之后，我才能帮助您进行创作。',
      })
      return false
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
      return false
    }

    // 用户那句话由传输层写进事件流，并由投影带回来（`turn.user_text`）——
    // 这里不再自己 push 一条气泡：那会长成"聊了什么"的第二份事实，实时与刷新各画各的。
    //
    // 这里曾在这一步读走那枚"顺带把本章改动一次放行"的勾选并一次一投。整个通路拆了：
    // 后端已经不认那个字段，而改动是当场落盘的 —— 界面上没有任何一个勾选能替作者
    // 处置它们，处置的把手只有正文里那对「撤销 / 采纳」和顶栏那两个批量按钮。
    void send(text, {
      session_id: currentSessionId, // 传递当前会话ID
      work_id: currentNovel.id,
      current_chapter: currentChapter?.id,
      model,
    })
    return true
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
      // 没有下一条可切（例如把当前会话删了、一条都不剩）⇒ 回到"新对话"的本来形状：
      // 清投影、清当前号；号仍由后端在第一条消息之后发。
      handleNewSession()
    }
  }

  // 🔥 取消当前请求
  /**
   * 「放回输入框」：把那句当时没人接住的话交还给作者，让他改一改再发。
   *
   * 为什么不一键直接发：那句话值不值得原样再来一次，只有作者知道（他也许早就换了
   * 主意，这条记录只是没有被删掉）。为什么不静默：事实源里那句话确实没有下文，
   * 界面不假装它没发生 —— 但它**不用警报色**：v5.0 那条判据（"真而不值"的提示消耗
   * 所有真警报的可信度）要的是给它一个出口，不是给它音量。
   *
   * 输入框里已经有字时一个字都不盖。判据复用 `planUnsentRestore`：那一条管的是
   * "从未送出去的话"，这一条管的是"送出去了但没被任何轮接住的话"——**两件事实不同，
   * 而"作者正在打的字优先级更高"是同一条尺子**，两处共用一份而不是各写一遍。
   */
  const handlePutBack = (text: string) => {
    const plan = planUnsentRestore(useChatStore.getState().currentInput, text)
    if (plan.kind === 'keep') {
      toast({
        title: '输入框里已经有一句了',
        description: '先把那一句处理掉（发出去或清空），再回来取这一句。',
      })
      return
    }
    setCurrentInput(plan.text)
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
    <div className="w-full bg-paper-card border-l border-line-1 flex flex-col h-full">
      {/* 头部 - Cursor 风格 */}
      <div className="flex items-center justify-between px-4 h-12 shrink-0 border-b border-line-1">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-brand-gradient">
            <Sparkles className="h-4 w-4 text-on-brand" />
          </div>
          <span className="text-[13px] font-semibold text-ink-primary">案头</span>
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
        onSessionDeleted={(ids) => {
          // 删掉的那几条在内存里的实时投影也一并清掉；正在看的那条由对话框自己切走
          for (const id of ids) forgetSession(id)
        }}
      />

      {/* 消息列表 - Cursor 风格。左侧导航是浮在边缘的一层（绝对定位），
          不占横向空间、默认让滚轮与点击穿透，消息照常铺满整个宽度。 */}
      <div className="relative flex-1 min-h-0">
        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="h-full overflow-y-auto overflow-x-hidden chat-scrollbar"
        >
          {turns.length === 0 && !isStreaming ? (
            <div className="flex flex-col items-center justify-center h-full text-center px-6 space-y-6">
              <div className="w-16 h-16 rounded-2xl bg-brand-gradient flex items-center justify-center">
                <Sparkles className="h-8 w-8 text-on-brand" />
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
            <div ref={navListRef} className="py-4 space-y-4">
              {/* 一轮 = 作者那句话 + Agent 干过的一切。二者来自同一份投影，
                所以刷新前后是同一个形状，不需要这里再拼一次。 */}
              {turns.map((turn) => (
                <div
                  key={turn.turn}
                  data-chat-nav={`turn:${turn.turn}`}
                  className={cn('space-y-2', turn.voided && 'opacity-[0.72]')}
                >
                  {/* 作废的一轮：留在原处、画成已撤回。措辞必须同时压住两种误读 ——
                    作者以为记录被删了（其实一字未少），或以为 AI 还记得（其实已经不记得了）。 */}
                  {turn.voided && (
                    <div className="px-4 text-[11px] text-ink-tertiary">
                      这一轮已被撤回 —— 记录还在这里，但 AI 不再记得它
                    </div>
                  )}
                  {turn.user_text && (
                    <div className="flex items-center justify-end gap-2 px-4">
                      <div
                        className={cn(
                          'max-w-[85%] bg-brand text-on-brand rounded-2xl px-4 py-2.5 shadow-sm message-animate-user',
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
                  {/* 作者资产改动卡：这一轮改过大纲/设定才出现（L0-8）。它只回答"改了哪几份、
                    与动手前差在哪"，**没有撤回按钮** —— 回退一次资产覆盖本身是一次覆盖，
                    语义要等刀 3 定形。出现判据读投影现数好的计数，零请求；清单点开才查。 */}
                  <AssetChangeCard
                    sessionId={currentSessionId ?? ''}
                    turn={turn}
                    settled={!isStreaming && SETTLED.has(turn.status ?? '')}
                  />
                </div>
              ))}

              {/* 投影没折出这一轮、但流已经在跑（例如第一个补丁还没到）：
                给一个占位，别让人以为点没反应。 */}
              {isStreaming && activeTurn === null && (
                <div className="px-4 py-2 text-[12px] text-ink-secondary flex items-center gap-2">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> 正在开始…
                </div>
              )}

              {/* 没有任何一轮接住的话：它不属于任何一轮，所以不在轮次列表里。
                这一格**刻意不声称位置**——它列在时间线之后，因此每一格都带着自己的
                seq 与时间，"这句当时没人接住"不会被读成"这是最新的一句"。
                它也**不抢诊断那笔账**（以前它就在下面那条横幅里）：这条作者原地
                能行动，所以给它出口，不给音量 —— 虚线、灰字，不是琥珀色警报。 */}
              {unclaimed.length > 0 && (
                <div className="px-4 space-y-2">
                  <div className="text-[11px] text-ink-tertiary">
                    有 {unclaimed.length} 句话当时没人接住（没开成一轮，也没有失败的原因落进记录里）
                  </div>
                  {unclaimed.map((m) => (
                    <div
                      key={`unclaimed_${m.seq}`}
                      data-chat-nav={`unclaimed:${m.seq}`}
                      className="flex items-start justify-end gap-2"
                    >
                      <button
                        onClick={() => handlePutBack(m.text)}
                        disabled={isStreaming}
                        className="shrink-0 mt-2 flex items-center gap-1 text-[11px] text-ink-tertiary hover:text-brand transition-colors disabled:opacity-50"
                        title="把这句话放回输入框，你可以改一改再发；这条记录本身不改（它当时确实没人接住）"
                      >
                        <CornerDownLeft className="h-3 w-3" />
                        放回输入框
                      </button>
                      <div className="max-w-[85%] rounded-2xl border border-dashed border-line-1 bg-surface-1 px-4 py-2.5">
                        <div className="text-[13px] leading-relaxed whitespace-pre-wrap break-words text-ink-secondary">
                          {m.text}
                        </div>
                        <div className="mt-1 text-[10px] text-ink-tertiary">
                          #{m.seq}
                          {/* 事件流里的 ts 是后端本地时间写的（`datetime.now().isoformat()`），
                            这里只切掉分钟以后的位数，不做时区与本地化的第二套口径 */}
                          {m.ts && ` · ${m.ts.slice(0, 16).replace('T', ' ')}`}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* 投影自己在喊"这里少了一点什么"：这是关于事件流的话，不属于任何一轮，
                所以画在过程外面，而且绝不静默吞掉（规格 §7.4）。 */}
              {diagnostics.length > 0 && (
                <div className="mx-4 rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 space-y-1">
                  <div className="flex items-center gap-1.5 text-[12px] font-medium text-warning">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    事件流有 {diagnostics.length} 处对不上（下面的过程可能有缺格，或某格配错了对象）
                    {diagnostics.length > 5 && (
                      <span className="font-normal opacity-80">只列出最近 5 条</span>
                    )}
                  </div>
                  {diagnostics.slice(-5).map((d, i) => (
                    <div key={`${d.kind}_${i}`} className="text-[11px] text-warning/80">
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
        {/* 空状态那屏不挂导航：它把消息列表整块换掉了，刻度会指向不存在的锚点 */}
        {turns.length > 0 && (
          <ChatNavRail items={navItems} activeIndex={navActive} onJump={handleNavJump} />
        )}
      </div>
      {/* 输入那一排独立成组件（`ChatInputBar`）：打字不该牵动上面那棵投影树。
          任务队列仍排在输入框上方，所以它作为 children 交进去 —— 版式一寸没动，
          变的只有"谁订阅那几个字"。 */}
      <ChatInputBar
        onSend={dispatchMessage}
        onCancel={() => void handleCancel()}
        isStreaming={isStreaming}
        isCancelling={isCancelling}
        picker={modelPicker}
        needsKey={needsKey}
        onModelChange={setSelectedModel}
        onRecheckModels={() => void loadInventory()}
      >
        {/* 任务队列就在输入框上方：有活在跑才出现，没有就整块不占位 */}
        <JobsStrip />
      </ChatInputBar>
    </div>
  )
}
