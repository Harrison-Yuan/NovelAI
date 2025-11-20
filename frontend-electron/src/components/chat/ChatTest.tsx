/**
 * 测试组件 - 验证重构后的聊天功能
 */

import { useState } from 'react'
import { useChatStream } from '@/hooks/useChatStream'
import { MessageCard } from './MessageCard'
import { TaskList } from './TaskList'
import type { ChatMessage } from '@/types/chat.types'

export function ChatTest() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')

  const {
    currentMessage,
    tasks,
    streamingChapter,
    isStreaming,
    send,
    toggleThinkingCollapsed,
    togglePlanningCollapsed
  } = useChatStream({
    onMessageComplete: (message) => {
      console.log('✅ Message completed:', message)
      setMessages(prev => [...prev, message])
    },
    onError: (error) => {
      console.error('❌ Chat error:', error)
    }
  })

  const handleSend = async () => {
    if (!input.trim() || isStreaming) return
    
    // 添加用户消息
    const userMessage: ChatMessage = {
      id: `user_${Date.now()}`,
      role: 'user',
      content: input.trim(),
      timestamp: new Date().toISOString()
    }
    setMessages(prev => [...prev, userMessage])
    
    // 发送到 Agent
    await send(input.trim())
    setInput('')
  }

  return (
    <div className="flex flex-col h-screen max-w-4xl mx-auto border border-gray-200 dark:border-gray-700">
      {/* 标题 */}
      <div className="p-4 border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800">
        <h2 className="text-lg font-semibold">Chat 重构测试</h2>
        <p className="text-sm text-gray-600 dark:text-gray-400">
          测试新的消息架构：可折叠推理过程 + 按顺序展示工具执行
        </p>
      </div>

      {/* 消息列表 */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* 历史消息 */}
        {messages.map((message) => (
          <div key={message.id}>
            {message.role === 'user' ? (
              <div className="flex justify-end">
                <div className="max-w-[80%] bg-blue-500 text-white rounded-lg px-4 py-2">
                  <div className="whitespace-pre-wrap break-words">{message.content}</div>
                  <div className="text-xs text-blue-100 mt-1">
                    {new Date(message.timestamp).toLocaleTimeString()}
                  </div>
                </div>
              </div>
            ) : (
              <MessageCard 
                message={message}
                onToggleThinking={() => {
                  // 这里应该更新消息的折叠状态，但为了简化测试，暂时不实现
                  console.log('Toggle thinking for message:', message.id)
                }}
                onTogglePlanning={() => {
                  console.log('Toggle planning for message:', message.id)
                }}
              />
            )}
          </div>
        ))}

        {/* 当前流式消息 */}
        {currentMessage && (
          <MessageCard 
            message={currentMessage}
            onToggleThinking={toggleThinkingCollapsed}
            onTogglePlanning={togglePlanningCollapsed}
          />
        )}

        {/* 章节内容生成进度 */}
        {streamingChapter && (
          <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800">
            <div className="flex items-center gap-2 text-sm text-blue-700 dark:text-blue-300">
              <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
              <span>正在生成《{streamingChapter.title}》内容...</span>
              <span className="text-xs text-blue-600 dark:text-blue-400">
                {streamingChapter.content.length} 字
              </span>
            </div>
          </div>
        )}
      </div>

      {/* 任务列表 */}
      <TaskList tasks={tasks} />

      {/* 输入框 */}
      <div className="p-4 border-t border-gray-200 dark:border-gray-700">
        <div className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSend()}
            placeholder="输入消息测试..."
            className="flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={isStreaming}
          />
          <button
            onClick={handleSend}
            disabled={!input.trim() || isStreaming}
            className="px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isStreaming ? '发送中...' : '发送'}
          </button>
        </div>
      </div>

      {/* 调试信息 */}
      <div className="p-2 bg-gray-100 dark:bg-gray-800 text-xs">
        <div>消息数量: {messages.length}</div>
        <div>当前消息: {currentMessage ? '有' : '无'}</div>
        <div>任务数量: {tasks.length}</div>
        <div>流式状态: {isStreaming ? '进行中' : '空闲'}</div>
      </div>
    </div>
  )
}
