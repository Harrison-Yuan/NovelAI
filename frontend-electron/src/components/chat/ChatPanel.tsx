import { useEffect, useRef, useState, useCallback, startTransition } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useChatStream } from '@/hooks/useChatStream'
import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { AgentMessageCard } from '@/components/agent/AgentMessageCard'
import { SessionHistoryDialog } from './SessionHistoryDialog'
import { SessionForkDialog } from './SessionForkDialog'
import { JobsDialog } from './JobsDialog'
import type { ChatMessage } from '@/types/chat.types'
import { getChatHistory, getChatSessions, chatApi, type ChatHistoryMessage } from '@/api/chat.api'
import {
  Send,
  Plus,
  Loader2,
  Sparkles,
  History,
  StopCircle,
  Clock,
  Lightbulb,
  Wand2,
  Users,
  Bug,
  ListTodo,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useToast } from '@/hooks/use-toast'
import './chat-panel.css'

/**
 * 历史消息 → ChatMessage
 * 🔥 思考过程在协议层走独立 thought 通道，后端按 tool loop 轮次保存为 reasoning_steps
 * （每轮：思考 + 阶段回复 + 动作决策=阶段性结论），这里直接映射到 thinkingSteps。
 */
function toChatMessage(msg: ChatHistoryMessage, sessionId: string, index: number): ChatMessage {
  const thinkingSteps =
    msg.reasoning_steps && msg.reasoning_steps.length > 0
      ? msg.reasoning_steps.map((s) => ({
          round: s.round,
          content: s.thought || '',
          reply: s.reply,
          conclusion: s.conclusion,
          actions: s.actions,
        }))
      : undefined
  return {
    id: `${sessionId}_${index}`,
    role: msg.role,
    content: msg.content,
    timestamp: msg.timestamp,
    metadata: msg.metadata,
    logs: msg.logs,
    debug: msg.debug,
    inline_results: msg.inline_results,
    taskReviewRequest: msg.taskReviewRequest,
    thinkingSteps,
    isStreaming: false,
  }
}

export function ChatPanel() {
  const {
    currentInput,
    setCurrentInput,
    createSession,
    currentSessionId,
    selectedModel,
    setSelectedModel,
  } = useChatStore()

  const { currentNovel, currentChapter } = useNovelStore()
  const { toast } = useToast()

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionHistoryOpen, setSessionHistoryOpen] = useState(false)
  const [forkDialogOpen, setForkDialogOpen] = useState(false)
  const [jobsOpen, setJobsOpen] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)

  const {
    currentMessage,
    isStreaming,
    send,
    cancel: cancelStream,
  } = useChatStream({
    onMessageComplete: async (completedMessage) => {
      // 消息完成后，添加到消息列表
      console.log('✅ 消息流式传输完成, content长度:', completedMessage?.content?.length)

      if (completedMessage) {
        setMessages((prev) => [...prev, completedMessage])
      }
    },
    onError: (error) => {
      console.error('Chat error:', error)
      toast({
        title: '错误',
        description: error.message || '发送消息失败',
        variant: 'destructive',
      })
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
  }, [messages, currentMessage, autoScroll])

  // 🔥 组件挂载时，如果有 currentSessionId 且 messages 为空，重新加载历史
  useEffect(() => {
    const loadHistoryOnMount = async () => {
      // 如果没有会话ID，跳过
      if (!currentSessionId) {
        return
      }

      // 如果已经加载过这个会话，跳过
      if (lastLoadedSessionRef.current === currentSessionId) {
        return
      }

      // 如果 messages 不为空且是当前会话的消息，标记为已加载并跳过
      if (messages.length > 0 && messages[0]?.id?.startsWith(currentSessionId)) {
        lastLoadedSessionRef.current = currentSessionId
        return
      }

      console.log('🔄 组件重新挂载，恢复会话历史:', currentSessionId)
      try {
        const historyResponse = await getChatHistory(currentSessionId)
        if (historyResponse.success && historyResponse.data.messages.length > 0) {
          const historyMessages: ChatMessage[] = historyResponse.data.messages.map((msg, index) =>
            toChatMessage(msg, currentSessionId, index)
          )
          startTransition(() => {
            setMessages(historyMessages)
          })
          lastLoadedSessionRef.current = currentSessionId
          console.log('✅ 已恢复会话历史:', historyMessages.length, '条消息')
        }
      } catch (error) {
        console.error('恢复会话历史失败:', error)
      }
    }

    loadHistoryOnMount()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentSessionId])

  // 初始化会话 - 自动加载最后一次会话
  useEffect(() => {
    const initializeSession = async () => {
      // 如果没有打开项目,不初始化
      if (!currentNovel?.id) return

      try {
        // 🔥 如果已经有 currentSessionId（页面刷新恢复），跳过初始化（由上面的 useEffect 处理）
        if (currentSessionId) {
          return
        }

        // 如果没有 currentSessionId，获取最后一次会话
        const response = await getChatSessions()
        if (response.success && response.data.sessions.length > 0) {
          // 获取最后一次会话(已按updated_at倒序排列)
          const lastSession = response.data.sessions[0]
          console.log('📂 自动加载最后会话:', lastSession.session_id, lastSession.title)

          // 设置为当前会话
          const { setCurrentSession } = useChatStore.getState()
          setCurrentSession(lastSession.session_id)

          // 加载该会话的历史
          const historyResponse = await getChatHistory(lastSession.session_id)
          if (historyResponse.success && historyResponse.data.messages.length > 0) {
            const historyMessages: ChatMessage[] = historyResponse.data.messages.map((msg, index) =>
              toChatMessage(msg, lastSession.session_id, index)
            )
            startTransition(() => {
              setMessages(historyMessages)
            })
            console.log('✅ 加载最后会话历史:', historyMessages.length, '条消息')
          }
        } else {
          // 如果没有历史会话,创建新会话
          console.log('🆕 没有历史会话,创建新会话')
          createSession()
        }
      } catch (error) {
        console.error('初始化会话失败:', error)
        // 出错时创建新会话
        createSession()
      }
    }

    initializeSession()
  }, [currentNovel?.id, createSession])

  // 🔥 移除这个 useEffect，因为历史加载已经在 initializeSession 中处理
  // 避免重复加载和依赖循环问题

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
      // 添加系统提示消息
      setMessages((prev) => [
        ...prev,
        {
          id: `system_${Date.now()}`,
          role: 'assistant',
          content: '请先在左侧选择一部作品，然后我才能帮助您进行创作。',
          timestamp: new Date().toISOString(),
        },
      ])
      return
    }

    const userMessage = currentInput
    setCurrentInput('')

    // 添加用户消息
    setMessages((prev) => [
      ...prev,
      {
        id: `user_${Date.now()}`,
        role: 'user',
        content: userMessage,
        timestamp: new Date().toISOString(),
      },
    ])

    // 🔥 发送到 Agent，包含 session_id
    await send(userMessage, {
      session_id: currentSessionId, // 传递当前会话ID
      work_id: currentNovel.id,
      current_chapter: currentChapter?.id,
      model: selectedModel,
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
    // 清空当前消息
    setMessages([])
    // 重置加载标记
    lastLoadedSessionRef.current = null
    // 创建新会话
    createSession()
  }

  const handleSessionChange = async (sessionId: string | null) => {
    console.log('🔄 切换会话:', sessionId)

    // ✅ 更新 store 中的 currentSessionId
    if (sessionId) {
      const { setCurrentSession } = useChatStore.getState()
      setCurrentSession(sessionId)
    }

    // 清空当前消息
    setMessages([])
    // 重置加载标记
    lastLoadedSessionRef.current = null

    // 如果选择了会话，加载该会话的历史
    if (sessionId) {
      try {
        const response = await getChatHistory(sessionId)
        if (response.success && response.data.messages.length > 0) {
          const historyMessages: ChatMessage[] = response.data.messages.map((msg, index) =>
            toChatMessage(msg, sessionId, index)
          )
          startTransition(() => {
            setMessages(historyMessages)
          })
          lastLoadedSessionRef.current = sessionId
          console.log('✅ 加载会话历史:', historyMessages.length, '条消息')
        }
      } catch (error) {
        console.error('加载会话历史失败:', error)
      }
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
          {/* 🔥 会话分叉按钮：管的是会话事件流，与稿件版本无关 —— 所以标题绝不写"版本历史" */}
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="会话分叉（从此前的某条对话继续出新会话）"
            onClick={() => setForkDialogOpen(true)}
            disabled={!currentSessionId}
          >
            <Clock className="h-4 w-4" />
          </Button>
          {/* 📋 任务队列按钮 */}
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="任务队列（后台长任务进度）"
            onClick={() => setJobsOpen(true)}
          >
            <ListTodo className="h-4 w-4" />
          </Button>
          {/* 🔧 开发者模式开关 */}
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="开发者模式（显示工具调用时间线）"
            onClick={() =>
              import('@/stores/devMode.store').then((m) => m.useDevModeStore.getState().toggle())
            }
          >
            <Bug className="h-4 w-4" />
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

      {/* 🔥 会话分叉对话框（不是稿件版本：这里的"历史"是会话事件流） */}
      <SessionForkDialog
        open={forkDialogOpen}
        onOpenChange={setForkDialogOpen}
        sessionId={currentSessionId}
        onForked={handleSessionChange}
      />

      {/* 📋 任务队列对话框 */}
      <JobsDialog open={jobsOpen} onOpenChange={setJobsOpen} />

      {/* 消息列表 - Cursor 风格 */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto overflow-x-hidden chat-scrollbar"
      >
        {messages.length === 0 && !isStreaming ? (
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
            {messages.map((message) => (
              <div
                key={message.id}
                className={cn(message.role === 'user' ? 'flex justify-end px-4' : '')}
              >
                {message.role === 'user' ? (
                  /* 用户消息 - Cursor 风格 */
                  <div className="max-w-[85%] bg-brand text-white rounded-2xl px-4 py-2.5 shadow-sm message-animate-user">
                    <div className="text-[13px] leading-relaxed whitespace-pre-wrap break-words">
                      {message.content}
                    </div>
                  </div>
                ) : (
                  /* 🔥 AI 消息 - 使用统一的 AgentMessageCard 组件 */
                  <AgentMessageCard message={message} />
                )}
              </div>
            ))}

            {/* 当前流式消息 */}
            {currentMessage && <AgentMessageCard message={currentMessage} />}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* 输入框 - Cursor 风格 */}
      <div className="border-t border-line-1 p-3">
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
        <div className="mt-2 flex items-center justify-between text-[10px] text-ink-tertiary">
          <span>⇧⏎ for new line</span>
          <div className="flex items-center gap-2">
            <span className="text-[10px]">Model:</span>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value as 'deepseek' | 'gpt-4o')}
              className="text-[10px] bg-surface-1 border border-line-1 rounded px-2 py-0.5 cursor-pointer hover:bg-surface-2 transition-colors"
              disabled={isStreaming}
            >
              <option value="deepseek">DeepSeek</option>
              <option value="gpt-4o">GPT-4o</option>
            </select>
          </div>
        </div>
      </div>
    </div>
  )
}
