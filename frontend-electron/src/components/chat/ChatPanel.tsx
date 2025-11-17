import { useEffect, useRef, useState } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useChatStream } from '@/hooks/useChatStream'
import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { PhaseCard } from './PhaseCard'
import { TaskList } from './TaskList'
import type { ChatMessage } from '@/types/chat.types'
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
    createSession,
    currentSessionId,
  } = useChatStore()

  const { currentNovel, currentChapter, loadVolumesAndChapters, updateChapterContent } = useNovelStore()
  
  const [messages, setMessages] = useState<ChatMessage[]>([])
  
  const {
    isStreaming,
    currentPhase,
    textBuffer,
    phases,
    tasks,
    streamingChapter,
    send,
  } = useChatStream({
    onMessageComplete: (message) => {
      setMessages(prev => [...prev, message])
    },
    onError: (error) => {
      console.error('Chat error:', error)
    },
    onChapterUpdate: () => {
      // Agent 操作了章节，刷新章节树
      console.log('📚 onChapterUpdate triggered, currentNovel:', currentNovel?.id)
      if (currentNovel?.id) {
        console.log('🔄 Loading volumes and chapters for novel:', currentNovel.id)
        loadVolumesAndChapters(currentNovel.id)
      } else {
        console.warn('⚠️ No current novel, cannot refresh chapter tree')
      }
    },
    onContentStream: (chapterId, content, isComplete) => {
      // 实时更新章节内容
      console.log(`📝 Content stream: chapter=${chapterId}, length=${content.length}, complete=${isComplete}`)
      
      // 更新章节内容到 store（会自动同步到编辑器）
      updateChapterContent(chapterId, content)
      
      if (isComplete) {
        console.log('✅ 章节内容生成完成')
        // 刷新章节树（更新字数等信息）
        if (currentNovel?.id) {
          loadVolumesAndChapters(currentNovel.id)
        }
      }
    }
  })
  
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isStreaming])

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
    if (!currentInput.trim() || isStreaming) return

    const userMessage = currentInput
    setCurrentInput('')
    
    // 添加用户消息
    setMessages(prev => [...prev, {
      id: `user_${Date.now()}`,
      role: 'user',
      content: userMessage,
      timestamp: new Date().toISOString()
    }])
    
    // 发送到 Agent
    await send(userMessage, {
      work_id: currentNovel?.id,
      current_chapter: currentChapter?.id
    })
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
                  /* AI 消息 - 新的结构化展示 */
                  <div className="w-full space-y-3 message-animate-assistant">
                    {/* 阶段卡片 */}
                    {message.phases?.map((phase, index) => (
                      <PhaseCard 
                        key={phase?.id || `msg-${message.id}-phase-${index}-${phase?.name || 'unknown'}`} 
                        phase={phase} 
                      />
                    ))}
                    
                    {/* 最终文本内容 */}
                    {message.content && (
                      <div className="text-[13px] leading-relaxed text-foreground/90 whitespace-pre-wrap break-words">
                        {message.content}
                      </div>
                    )}
                    
                    {/* 耗时 */}
                    {(message.duration_ms ?? 0) > 0 && (
                      <div className="text-[10px] text-muted-foreground/60">
                        总耗时: {Math.round(message.duration_ms! / 1000)}s
                      </div>
                    )}

                    {/* 时间戳 */}
                    <div className="text-[10px] text-muted-foreground/60">
                      {new Date(message.timestamp).toLocaleTimeString()}
                    </div>
                  </div>
                )}
              </div>
            ))}
            
            {/* 当前流式消息 */}
            {isStreaming && (
              <div className="px-4 py-3 message-fade-in">
                <div className="w-full space-y-1 message-animate-assistant">
                  {/* 已完成的阶段 */}
                  {phases.map((phase, index) => {
                    // 确保 key 唯一：使用 id，如果没有则用 index + name + startTime + status
                    const key = phase?.id || `phase-${index}-${phase?.name || 'unknown'}-${phase?.startTime || Date.now()}-${phase?.status || 'unknown'}`
                    return phase ? <PhaseCard key={key} phase={phase} /> : null
                  })}
                  
                  {/* 当前阶段 - 使用特殊的 key 前缀避免与已完成阶段冲突 */}
                  {currentPhase && (
                    <PhaseCard key={`current-${currentPhase.id || currentPhase.name}`} phase={currentPhase} isActive />
                  )}
                  
                  {/* 章节内容生成进度 */}
                  {streamingChapter && (
                    <div className="mt-3 p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800">
                      <div className="flex items-center gap-2 text-sm text-blue-700 dark:text-blue-300">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>正在生成《{streamingChapter.title}》内容...</span>
                        <span className="text-xs text-blue-600 dark:text-blue-400">
                          {streamingChapter.content.length} 字
                        </span>
                      </div>
                    </div>
                  )}
                  
                  {/* 文本缓冲区 - 总结内容 */}
                  {textBuffer && (
                    <div className="mt-3 pt-3 border-t border-gray-100 dark:border-gray-800">
                      <div className="text-[15px] leading-relaxed text-gray-900 dark:text-gray-100 whitespace-pre-wrap break-words">
                        {textBuffer}
                        <span className="inline-block w-1.5 h-4 ml-1 bg-blue-500 rounded-sm animate-pulse" />
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
            
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* 任务列表 - 固定在输入框上方 */}
      <TaskList tasks={tasks} />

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
          <span>Powered by DeepSeek</span>
        </div>
      </div>
    </div>
  )
}
