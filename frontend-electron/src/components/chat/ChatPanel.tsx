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
} from 'lucide-react'
import { cn } from '@/lib/utils'
import './chat-panel.css'

export function ChatPanel() {
  const {
    currentInput,
    setCurrentInput,
    toggleChatPanel,
    getCurrentSession,
    isLoading,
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

  return (
    <div className="w-80 bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 - Cursor 风格 */}
      <div className="flex items-center justify-between px-4 py-3 border-b bg-muted/30">
        <div className="flex items-center gap-2">
          <div className="flex items-center justify-center w-6 h-6 rounded bg-gradient-to-br from-blue-500 to-purple-600">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="text-sm font-semibold">DeepSeek-R1</span>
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
            {currentSession?.messages.map((message) => (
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
                      <div className="space-y-2">
                        {/* 分离工具执行块和其他内容 */}
                        {(() => {
                          const content = message.content
                          const elements: Array<{type: 'text' | 'tool', content: string}> = []
                          
                          // 使用正则匹配工具执行块（从 🔧 到下一个 🔧 或到 ✅/❌ 状态结束）
                          const toolPattern = /🔧 执行工具:.*?\n📝 任务:.*?\n[✅❌] 状态:.*?(?:\n❌ 错误:.*?)?(?=\n🔧 执行工具:|$)/gs
                          
                          let lastIndex = 0
                          let match
                          
                          // 提取所有工具执行块
                          while ((match = toolPattern.exec(content)) !== null) {
                            // 添加工具块之前的文本
                            if (match.index > lastIndex) {
                              const textBefore = content.substring(lastIndex, match.index).trim()
                              if (textBefore) {
                                elements.push({ type: 'text', content: textBefore })
                              }
                            }
                            
                            // 添加工具执行块
                            elements.push({ type: 'tool', content: match[0] })
                            lastIndex = match.index + match[0].length
                          }
                          
                          // 添加最后剩余的文本
                          if (lastIndex < content.length) {
                            const textAfter = content.substring(lastIndex).trim()
                            if (textAfter) {
                              elements.push({ type: 'text', content: textAfter })
                            }
                          }
                          
                          return (
                            <>
                              {elements.map((element, idx) => {
                                if (element.type === 'text') {
                                  return (
                                    <div key={`text-${idx}`} className="text-[13px] leading-relaxed text-foreground/90 whitespace-pre-wrap break-words">
                                      {element.content}
                                    </div>
                                  )
                                } else {
                                  // 工具执行卡片
                                  const lines = element.content.trim().split('\n')
                                  const toolLine = lines.find(l => l.includes('🔧 执行工具:'))
                                  const taskLine = lines.find(l => l.includes('📝 任务:'))
                                  const statusLine = lines.find(l => l.includes('状态:'))
                                  const errorLine = lines.find(l => l.includes('❌ 错误:'))
                                  
                                  const isSuccess = statusLine?.includes('✅')
                                  const isFailed = statusLine?.includes('❌')
                                  
                                  return (
                                    <div
                                      key={`tool-${idx}`}
                                      className={cn(
                                        'rounded-lg px-3 py-2 text-[12px] border',
                                        isSuccess && 'bg-green-500/10 border-green-500/20',
                                        isFailed && 'bg-red-500/10 border-red-500/20',
                                        !isSuccess && !isFailed && 'bg-blue-500/10 border-blue-500/20'
                                      )}
                                    >
                                      {toolLine && (
                                        <div className={cn(
                                          'flex items-center gap-2 font-medium',
                                          isSuccess && 'text-green-700 dark:text-green-300',
                                          isFailed && 'text-red-700 dark:text-red-300',
                                          !isSuccess && !isFailed && 'text-blue-700 dark:text-blue-300'
                                        )}>
                                          {toolLine.replace(/\*\*/g, '')}
                                        </div>
                                      )}
                                      {taskLine && (
                                        <div className={cn(
                                          'mt-1',
                                          isSuccess && 'text-green-600/80 dark:text-green-400/80',
                                          isFailed && 'text-red-600/80 dark:text-red-400/80',
                                          !isSuccess && !isFailed && 'text-blue-600/80 dark:text-blue-400/80'
                                        )}>
                                          {taskLine}
                                        </div>
                                      )}
                                      {statusLine && (
                                        <div className={cn(
                                          'mt-1 font-medium',
                                          isSuccess && 'text-green-600 dark:text-green-400',
                                          isFailed && 'text-red-600 dark:text-red-400'
                                        )}>
                                          {statusLine}
                                        </div>
                                      )}
                                      {errorLine && (
                                        <div className="mt-2 text-[11px] text-red-600/90 dark:text-red-400/90 bg-red-500/5 rounded px-2 py-1">
                                          {errorLine}
                                        </div>
                                      )}
                                    </div>
                                  )
                                }
                              })}
                              
                              {/* 流式输入光标 */}
                              {message.streaming && (
                                <span className="inline-block w-1.5 h-3.5 ml-1 bg-blue-600 rounded-sm typing-cursor" />
                              )}
                            </>
                          )
                        })()}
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

                    {/* 工具调用状态已经通过文本流显示，不需要在这里重复显示 */}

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
