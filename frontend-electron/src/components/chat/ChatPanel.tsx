import { useEffect, useRef } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useEditorStore } from '@/stores/editor.store'
import { useChat } from '@/hooks/useChat'
import { Button } from '@/components/ui/button'
import { EditOperationCard } from './EditOperationCard'
import {
  Send,
  X,
  Plus,
  Loader2,
  Sparkles,
  MessagesSquare,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import './chat-panel.css'

export function ChatPanel() {
  const {
    currentInput,
    setCurrentInput,
    chatPanelOpen,
    toggleChatPanel,
    getCurrentSession,
    isLoading,
    wsStatus,
    sseStatus,
    createSession,
    currentSessionId,
  } = useChatStore()

  const { applyEditOperation } = useEditorStore()
  const { handleSendMessage } = useChat()
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const currentSession = getCurrentSession()

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [currentSession?.messages])

  // 初始化会话
  useEffect(() => {
    if (!currentSessionId) {
      createSession()
    }
  }, [currentSessionId, createSession])

  // 自动调整 textarea 高度
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px'
    }
  }, [currentInput])

  const handleSend = async () => {
    if (!currentInput.trim() || !currentSession || isLoading) return

    const userMessage = currentInput
    await handleSendMessage(userMessage)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const getConnectionStatus = () => {
    if (wsStatus === 'connected' && sseStatus === 'connected') {
      return { text: 'Connected', color: 'text-green-500' }
    }
    if (wsStatus === 'connecting' || sseStatus === 'connecting') {
      return { text: 'Connecting...', color: 'text-yellow-500' }
    }
    if (wsStatus === 'error' || sseStatus === 'error') {
      return { text: 'Error', color: 'text-red-500' }
    }
    return { text: 'Disconnected', color: 'text-gray-400' }
  }

  if (!chatPanelOpen) {
    return (
      <div className="fixed right-0 top-0 bottom-0 z-50">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleChatPanel}
          className="h-12 w-12 rounded-l-lg rounded-r-none border-l border-y bg-background shadow-lg hover:w-14 transition-all"
          title="打开 AI 助手"
        >
          <MessagesSquare className="h-5 w-5" />
        </Button>
      </div>
    )
  }

  const status = getConnectionStatus()

  return (
    <div className="w-[400px] border-l bg-background flex flex-col h-full shadow-xl">
      {/* 头部 - Cursor 风格 */}
      <div className="flex items-center justify-between px-4 py-3 border-b bg-muted/30">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-gradient-to-br from-blue-500 to-purple-600">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="text-sm font-semibold">AI Agent</span>
          <div className={cn('text-[10px] font-medium', status.color)}>
            {status.text}
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="新对话"
            onClick={() => createSession()}
          >
            <Plus className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={toggleChatPanel}
            title="关闭助手"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* 消息列表 - Cursor 风格 */}
      <div className="flex-1 overflow-y-auto chat-scrollbar">
        {currentSession?.messages.length === 0 ? (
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
            {currentSession?.messages.map((message, index) => (
              <div
                key={message.id}
                className={cn(
                  'px-4 message-fade-in',
                  message.role === 'user' ? 'flex justify-end' : ''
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
                  /* AI 消息 - Cursor 风格 */
                  <div className="w-full space-y-3 message-animate-assistant">
                    {/* 消息内容 */}
                    {message.content && (
                      <div className="text-[13px] leading-relaxed text-foreground/90 whitespace-pre-wrap break-words">
                        {message.content}
                        {message.streaming && (
                          <span className="inline-block w-1.5 h-3.5 ml-1 bg-blue-600 rounded-sm typing-cursor" />
                        )}
                      </div>
                    )}

                    {/* 编辑操作 - Cursor 风格 */}
                    {message.editOperations && message.editOperations.length > 0 && (
                      <div className="space-y-2">
                        {message.editOperations.map((op, opIndex) => (
                          <EditOperationCard
                            key={opIndex}
                            operation={op}
                            onApply={(operation) => {
                              const success = applyEditOperation(operation)
                              if (success) {
                                console.log('✅ 编辑操作已应用:', operation)
                              } else {
                                console.error('❌ 编辑操作应用失败:', operation)
                              }
                            }}
                            onReject={(operation) => {
                              console.log('拒绝编辑操作:', operation)
                            }}
                          />
                        ))}
                      </div>
                    )}

                    {/* 思考状态 */}
                    {message.metadata?.thinking && (
                      <div className="bg-purple-500/10 border border-purple-500/20 rounded-lg px-3 py-2 text-[12px]">
                        <div className="flex items-center gap-2 text-purple-700 dark:text-purple-300">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          <span className="font-medium">
                            {message.metadata.thinkingNode 
                              ? `思考中 (${message.metadata.thinkingNode})`
                              : '思考中...'}
                          </span>
                        </div>
                        <div className="mt-1 text-purple-600/80 dark:text-purple-400/80">
                          {message.metadata.thinking}
                        </div>
                      </div>
                    )}
                    
                    {/* 状态消息 */}
                    {message.metadata?.statusMessage && !message.metadata?.thinking && (
                      <div className="bg-blue-500/10 border border-blue-500/20 rounded-lg px-3 py-2 text-[12px]">
                        <div className="flex items-center gap-2 text-blue-700 dark:text-blue-300">
                          <div className="h-2 w-2 rounded-full bg-blue-500 animate-pulse" />
                          <span className="font-medium">{message.metadata.status || '处理中'}</span>
                        </div>
                        <div className="mt-1 text-blue-600/80 dark:text-blue-400/80">
                          {message.metadata.statusMessage}
                        </div>
                      </div>
                    )}

                    {/* 工具调用 - Cursor 风格 */}
                    {message.metadata?.toolCalls && message.metadata.toolCalls.length > 0 && (
                      <div className="space-y-2">
                        <div className="text-[11px] text-muted-foreground font-medium">
                          🔧 工具调用
                        </div>
                        <div className="space-y-1.5">
                          {message.metadata.toolCalls.map((call: any, callIndex: number) => (
                            <div
                              key={callIndex}
                              className={cn(
                                'px-3 py-2 rounded-lg text-[12px] border tool-badge',
                                call.status === 'completed'
                                  ? 'bg-green-500/10 text-green-700 dark:text-green-400 border-green-500/20'
                                  : call.status === 'failed'
                                  ? 'bg-red-500/10 text-red-700 dark:text-red-400 border-red-500/20'
                                  : 'bg-yellow-500/10 text-yellow-700 dark:text-yellow-400 border-yellow-500/20'
                              )}
                            >
                              <div className="flex items-center gap-2">
                                {call.status === 'running' && <Loader2 className="h-3 w-3 animate-spin" />}
                                {call.status === 'completed' && <span className="text-green-600">✓</span>}
                                {call.status === 'failed' && <span className="text-red-600">✗</span>}
                                <span className="font-mono font-medium">{call.tool}</span>
                                <span className="text-[10px] opacity-60">
                                  {call.status === 'running' ? '执行中...' : 
                                   call.status === 'completed' ? '已完成' : '失败'}
                                </span>
                              </div>
                              {call.result?.error && (
                                <div className="mt-1 text-[11px] opacity-80">
                                  错误: {call.result.error}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* 错误消息 */}
                    {message.error && (
                      <div className="bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2 text-[13px] text-red-700 dark:text-red-400">
                        ⚠️ 出现错误
                      </div>
                    )}

                    {/* 时间戳 */}
                    <div className="text-[10px] text-muted-foreground/60">
                      {message.timestamp.toLocaleTimeString()}
                    </div>
                  </div>
                )}
              </div>
            ))}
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
            disabled={isLoading}
            rows={1}
          />
          <Button
            onClick={handleSend}
            disabled={!currentInput.trim() || isLoading}
            size="icon"
            className={cn(
              'absolute right-2 bottom-2 h-8 w-8 rounded-lg transition-all chat-button',
              currentInput.trim() && !isLoading
                ? 'bg-blue-600 hover:bg-blue-700 text-white shadow-sm'
                : 'bg-muted hover:bg-muted'
            )}
          >
            {isLoading ? (
              <Loader2 className="h-4 w-4 loading-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </Button>
        </div>
        <div className="mt-2 flex items-center justify-between text-[10px] text-muted-foreground/60">
          <span>⇧⏎ for new line</span>
          <span>Powered by DeepSeek</span>
        </div>
      </div>
    </div>
  )
}
