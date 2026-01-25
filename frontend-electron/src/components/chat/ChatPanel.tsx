import { useEffect, useRef, useState } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useAgentChat } from '@/hooks/useAgentChat'
import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { MessageCard } from './MessageCard'
import { SessionHistoryDialog } from './SessionHistoryDialog'
import { PlanCard } from '@/components/agent/PlanCard'
import { SubagentLogViewer } from '@/components/agent/SubagentLogViewer'
import type { ChatMessage } from '@/types/chat.types'
import { getChatHistory, getChatSessions } from '@/api/chat.api'
import {
  Send,
  Plus,
  Loader2,
  Sparkles,
  History,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import './chat-panel.css'

export function ChatPanel() {
  const {
    currentInput,
    setCurrentInput,
    toggleChatPanel,
    createSession,
    currentSessionId,
    selectedModel,
    setSelectedModel,
  } = useChatStore()

  const { currentNovel, currentChapter } = useNovelStore()

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionHistoryOpen, setSessionHistoryOpen] = useState(false)

  // 为历史消息添加折叠状态控制
  const handleToggleThinking = (messageId: string) => {
    setMessages(prev => prev.map(msg =>
      msg.id === messageId
        ? { ...msg, isThinkingCollapsed: !msg.isThinkingCollapsed }
        : msg
    ))
  }

  const handleTogglePlanning = (messageId: string) => {
    setMessages(prev => prev.map(msg =>
      msg.id === messageId
        ? { ...msg, isPlanningCollapsed: !msg.isPlanningCollapsed }
        : msg
    ))
  }

  const {
    state,
    isStreaming,
    send
  } = useAgentChat({
    onMessageComplete: (content, tokenStats) => {
      const newMessage = {
        id: `msg_${Date.now()}`,
        role: 'assistant' as const,
        content,
        timestamp: new Date().toISOString(),
        tokens_used: tokenStats?.tokens_used || 0,
        prompt_tokens: tokenStats?.prompt_tokens || 0,
        completion_tokens: tokenStats?.completion_tokens || 0,
        cache_hit_tokens: tokenStats?.cache_hit_tokens || 0,
        cache_hit_rate: tokenStats?.cache_hit_rate || 0,
        tokens_saved: tokenStats?.tokens_saved || 0,
      };
      
      setMessages(prev => [...prev, newMessage])
    },
    onError: (error) => {
      console.error('Chat error:', error)
    }
  })



  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isStreaming])

  // 初始化会话 - 自动加载最后一次会话
  useEffect(() => {
    const initializeSession = async () => {
      // 如果已经有 currentSessionId,不需要初始化
      if (currentSessionId) return

      // 如果没有打开项目,不初始化
      if (!currentNovel?.id) return

      try {
        // 获取会话列表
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
            const historyMessages: ChatMessage[] = historyResponse.data.messages.map((msg, index) => ({
              id: `${lastSession.session_id}_${index}`,  // 🔥 使用 session_id + index 确保唯一
              role: msg.role,
              content: msg.content,
              timestamp: msg.timestamp,
              // 🔥 Token统计
              tokens_used: msg.tokens_used,
              prompt_tokens: msg.prompt_tokens,
              completion_tokens: msg.completion_tokens,
              cache_hit_tokens: msg.cache_hit_tokens,
              cache_hit_rate: msg.cache_hit_rate,
              tokens_saved: msg.tokens_saved,
              // 🔥 结构化数据（计划、子代理日志、工具调用）
              plan: msg.plan,
              subagent_logs: msg.subagent_logs,
              tool_calls: msg.tool_calls,
              internal_thoughts: msg.internal_thoughts,
              isStreaming: false
            }))
            setMessages(historyMessages)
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
  }, [currentSessionId, currentNovel?.id, createSession])

  // 加载对话历史(当手动切换会话时)
  useEffect(() => {
    const loadHistory = async () => {
      if (!currentSessionId) return

      try {
        const response = await getChatHistory(currentSessionId)
        if (response.success && response.data.messages.length > 0) {
          // 转换历史消息为 ChatMessage 格式
          const historyMessages: ChatMessage[] = response.data.messages.map((msg, index) => ({
            id: `${currentSessionId}_${index}`,  // 🔥 使用 session_id + index 确保唯一
            role: msg.role,
            content: msg.content,
            timestamp: msg.timestamp,
            // 🔥 Token统计
            tokens_used: msg.tokens_used,
            prompt_tokens: msg.prompt_tokens,
            completion_tokens: msg.completion_tokens,
            cache_hit_tokens: msg.cache_hit_tokens,
            cache_hit_rate: msg.cache_hit_rate,
            tokens_saved: msg.tokens_saved,
            // 🔥 结构化数据（计划、子代理日志、工具调用）
            plan: msg.plan,
            subagent_logs: msg.subagent_logs,
            tool_calls: msg.tool_calls,
            internal_thoughts: msg.internal_thoughts,
            isStreaming: false
          }))
          setMessages(historyMessages)
        }
      } catch (error) {
        console.error('加载对话历史失败:', error)
      }
    }

    loadHistory()
  }, [currentSessionId])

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
      setMessages(prev => [...prev, {
        id: `system_${Date.now()}`,
        role: 'assistant',
        content: '💡 请先在左侧选择一部作品，然后我才能帮助您进行创作。',
        timestamp: new Date().toISOString()
      }])
      return
    }

    const userMessage = currentInput
    setCurrentInput('')

    // 添加用户消息
    setMessages(prev => [...prev, {
      id: `user_${Date.now()}`,
      role: 'user',
      content: userMessage,
      timestamp: new Date().toISOString()
    }])

    // 🔥 发送到 Agent，包含 session_id
    await send(userMessage, {
      session_id: currentSessionId,  // 传递当前会话ID
      work_id: currentNovel.id,
      current_chapter: currentChapter?.id,
      model: selectedModel
    })
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleNewSession = () => {
    // 清空当前消息
    setMessages([])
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

    // 如果选择了会话，加载该会话的历史
    if (sessionId) {
      try {
        const response = await getChatHistory(sessionId)
        if (response.success && response.data.messages.length > 0) {
          const historyMessages: ChatMessage[] = response.data.messages.map((msg, index) => ({
            id: `${sessionId}_${index}`,  // 🔥 使用 session_id + index 确保唯一
            role: msg.role,
            content: msg.content,
            timestamp: msg.timestamp,
            // 🔥 Token统计
            tokens_used: msg.tokens_used,
            prompt_tokens: msg.prompt_tokens,
            completion_tokens: msg.completion_tokens,
            cache_hit_tokens: msg.cache_hit_tokens,
            cache_hit_rate: msg.cache_hit_rate,
            tokens_saved: msg.tokens_saved,
            // 🔥 结构化数据（计划、子代理日志、工具调用）
            plan: msg.plan,
            subagent_logs: msg.subagent_logs,
            tool_calls: msg.tool_calls,
            internal_thoughts: msg.internal_thoughts,
            isStreaming: false
          }))
          setMessages(historyMessages)
          console.log('✅ 加载会话历史:', historyMessages.length, '条消息')
        }
      } catch (error) {
        console.error('加载会话历史失败:', error)
      }
    }
  }

  return (
    <div className="w-80 bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 - Cursor 风格 */}
      <div className="flex items-center justify-between px-4 py-3 border-b bg-muted/30">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-gradient-to-br from-blue-500 to-purple-600">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="text-sm font-semibold">妙笔生花</span>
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
          {/* <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={toggleChatPanel}
            title="关闭助手"
          >
            <X className="h-4 w-4" />
          </Button> */}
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
      <div className="flex-1 overflow-y-auto overflow-x-hidden chat-scrollbar">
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
              <button className="px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button">
                💡 帮我优化选中的文本
              </button>
              <button className="px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button">
                ✨ 生成一段场景描写
              </button>
              <button className="px-3 py-2 rounded-lg border bg-muted/50 hover:bg-muted text-left suggestion-button">
                🎭 设计一个角色
              </button>
            </div>
          </div>
        ) : (
          <div className="py-4 space-y-4">
            {messages.map((message) => (
              <div
                key={message.id}
                className={cn(
                  message.role === 'user' ? 'flex justify-end px-4' : ''
                )}
              >
                {message.role === 'user' ? (
                  /* 用户消息 - Cursor 风格 */
                  <div className="max-w-[85%] bg-blue-600 text-white rounded-2xl px-4 py-2.5 shadow-sm message-animate-user">
                    <div className="text-[13px] leading-relaxed whitespace-pre-wrap break-words">
                      {message.content}
                    </div>
                  </div>
                ) : (
                  /* AI 消息 - 使用统一的 MessageCard 组件 */
                  <MessageCard
                    message={message}
                    onToggleThinking={() => handleToggleThinking(message.id)}
                    onTogglePlanning={() => handleTogglePlanning(message.id)}
                  />
                )}
              </div>
            ))}

            {/* 当前流式消息 - 三流架构版本 */}
            {/* 🔥 修复：等待审批的计划即使在非流式状态下也要显示 */}
            {(() => {
              // 如果正在等待审批，即使不在流式状态也要显示
              const shouldRenderPlan = state.waitingForApproval && state.generatedPlan && state.generatedPlan.length > 0;
              
              // 如果在流式状态，显示所有内容
              const shouldRenderStreaming = isStreaming && (
                (state.generatedPlan && state.generatedPlan.length > 0) ||
                state.subagentLogs.length > 0 ||
                state.content
              );

              const shouldRender = shouldRenderPlan || shouldRenderStreaming;

              return shouldRender && (
                <div className="px-4 space-y-3">
                  {/* 计划卡片 */}
                  {state.generatedPlan && state.generatedPlan.length > 0 && (
                    <PlanCard
                      plan={state.generatedPlan}
                      waitingForApproval={state.waitingForApproval}
                    />
                  )}

                  {/* Subagent 执行日志 */}
                  {state.subagentLogs.length > 0 && (
                    <>
                      <SubagentLogViewer 
                        logs={state.subagentLogs} 
                        toolCalls={state.toolCalls}
                      />
                      
                      {/* 进度指示器 */}
                      {state.generatedPlan && state.generatedPlan.length > 0 && (
                        <div className="bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 rounded-lg p-3">
                          <div className="flex items-center gap-3">
                            <div className="flex-1">
                              <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400 mb-2">
                                <span>执行进度</span>
                                <span className="font-medium">
                                  {state.subagentLogs.filter(log => log.status !== 'running').length} / {state.generatedPlan.length}
                                </span>
                              </div>
                              <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                                <div 
                                  className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                                  style={{ 
                                    width: `${(state.subagentLogs.filter(log => log.status !== 'running').length / state.generatedPlan.length) * 100}%` 
                                  }}
                                />
                              </div>
                            </div>
                          </div>
                        </div>
                      )}
                    </>
                  )}

                  {/* 内容输出 - 只有当有实际内容时才显示 */}
                  {state.content && state.content.trim() && (
                    <MessageCard
                      message={{
                        id: 'streaming',
                        role: 'assistant',
                        content: state.content,
                        timestamp: new Date().toISOString(),
                        isStreaming: true
                      }}
                      onToggleThinking={() => { }}
                      onTogglePlanning={() => { }}
                    />
                  )}

                  {/* 错误显示 */}
                  {state.error && (
                    <div className="bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800 rounded-lg p-4">
                      <div className="flex items-start gap-3">
                        <span className="text-red-500 text-lg">⚠️</span>
                        <div className="flex-1">
                          <div className="text-sm font-medium text-red-900 dark:text-red-100 mb-1">
                            执行出错
                          </div>
                          <div className="text-sm text-red-700 dark:text-red-300">
                            {state.error}
                          </div>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )
            })()}

            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* 输入框 - Cursor 风格 */}
      <div className="border-t bg-background p-3">
        <div className="relative">
          <textarea
            ref={textareaRef}
            value={currentInput}
            onChange={(e) => setCurrentInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask AI anything... (⏎ to send)"
            className="w-full min-h-[44px] max-h-[200px] resize-none rounded-xl border bg-muted/30 px-4 py-3 pr-12 text-[13px] placeholder:text-muted-foreground/50 focus:outline-none focus:ring-2 focus:ring-blue-500/50 focus:border-transparent transition-all chat-textarea"
            disabled={isStreaming}
            rows={1}
          />
          <Button
            onClick={handleSend}
            disabled={!currentInput.trim() || isStreaming}
            size="icon"
            className={cn(
              'absolute right-2 bottom-2 h-8 w-8 rounded-lg transition-all chat-button',
              currentInput.trim() && !isStreaming
                ? 'bg-blue-600 hover:bg-blue-700 text-white shadow-sm'
                : 'bg-muted hover:bg-muted'
            )}
          >
            {isStreaming ? (
              <Loader2 className="h-4 w-4 loading-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </Button>
        </div>
        <div className="mt-2 flex items-center justify-between text-[10px] text-muted-foreground/60">
          <span>⇧⏎ for new line</span>
          <div className="flex items-center gap-2">
            <span className="text-[10px]">Model:</span>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value as 'deepseek' | 'gpt-4o')}
              className="text-[10px] bg-muted/50 border border-muted-foreground/20 rounded px-2 py-0.5 cursor-pointer hover:bg-muted transition-colors"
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
