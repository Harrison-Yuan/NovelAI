import { useEffect, useCallback, useRef } from 'react'
import { useChatStore } from '@/stores/chat.store'
import { useEditorStore } from '@/stores/editor.store'
import { useAuthStore } from '@/stores/auth.store'
import { sendMessage, connectWebSocket, type SSEEvent, type ChatContext } from '@/api/chat.api'
import { useNovelStore } from '@/stores/novel.store'

export function useChat() {
  const {
    getCurrentSession,
    currentSessionId,
    addMessage,
    appendToMessage,
    setMessageStreaming,
    addEditOperation,
    updateMessageMetadata,
    setIsLoading,
    setStreamingMessageId,
    setWSStatus,
    setSSEStatus,
    setCurrentInput,
  } = useChatStore()

  const { currentNovel, currentChapter } = useNovelStore()
  const { selectedText, cursorPosition } = useEditorStore()
  const { token } = useAuthStore()
  const wsRef = useRef<any>(null)
  const currentSessionIdRef = useRef<string | null>(null)

  // 初始化 WebSocket 连接
  useEffect(() => {
    const session = getCurrentSession()
    if (!session) {
      console.log('没有活跃会话，跳过 WebSocket 连接')
      return
    }

    if (!token) {
      console.warn('⚠️  No auth token found')
      return
    }

    // 如果已经连接到同一个 session，不重新连接
    if (wsRef.current && currentSessionIdRef.current === session.id) {
      console.log('WebSocket 已连接到当前会话，跳过重连')
      return
    }

    // 断开旧连接
    if (wsRef.current) {
      console.log('断开旧的 WebSocket 连接')
      wsRef.current.close()
    }

    console.log('🔌 建立 WebSocket 连接:', session.id)
    currentSessionIdRef.current = session.id
    setWSStatus('connecting')
    
    wsRef.current = connectWebSocket(
      session.id,
      token,
      (data) => {
        // 处理 WebSocket 消息
        console.log('🔌 WebSocket 消息:', data.type, data)
        
        if (data.type === 'status') {
          console.log('🔌 WS 状态更新:', data.status, data.message)
        } else if (data.type === 'notification') {
          console.log('🔌 WS 通知:', data.message)
        } else if (data.type === 'edit') {
          console.log('🔌 WS 编辑操作:', data.operation)
        } else if (data.type === 'tool_call') {
          console.log('🔌 WS 工具调用:', data.tool, data.status)
        } else if (data.type === 'tool_result') {
          // 处理工具执行结果
          console.log('🔌 WS 工具结果:', data.content?.tool, data.content?.success)
          
          const { tool, success } = data.content || {}
          
          if (success) {
            // 章节相关工具：刷新章节列表
            const chapterTools = [
              'create_volume',
              'create_chapter',
              'create_volumes_and_chapters',
              'update_chapter_content'
            ]
            
            if (chapterTools.includes(tool)) {
              const { currentNovel } = useNovelStore.getState()
              if (currentNovel) {
                console.log('🔄 刷新章节列表...')
                useNovelStore.getState().loadVolumesAndChapters(currentNovel.id)
              }
            }
          }
        } else if (data.type === 'chunk') {
          console.log('🔌 WS 文本块:', data.content?.substring(0, 50))
        }
      },
      () => {
        setWSStatus('connected')
        console.log('✅ WebSocket 已连接')
      },
      () => {
        setWSStatus('disconnected')
        console.log('⚠️  WebSocket 已断开')
        // 清空引用
        currentSessionIdRef.current = null
      },
      (error) => {
        console.error('❌ WebSocket 错误:', error)
        setWSStatus('error')
      }
    )

    return () => {
      console.log('清理 WebSocket 连接')
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
      currentSessionIdRef.current = null
    }
  }, [currentSessionId, token, setWSStatus]) // 只依赖 sessionId 和 token

  // 发送消息
  const handleSendMessage = useCallback(async (message: string) => {
    const session = getCurrentSession()
    if (!session) return

    // 添加用户消息
    addMessage(session.id, {
      role: 'user',
      content: message,
    })

    // 清空输入
    setCurrentInput('')
    setIsLoading(true)
    setSSEStatus('connecting')

    // 创建 AI 响应消息
    const assistantMessageId = addMessage(session.id, {
      role: 'assistant',
      content: '',
      streaming: true,
    })

    setStreamingMessageId(assistantMessageId)

    // 构建上下文 (包含编辑器的选中文本和光标位置)
    const context: ChatContext = {
      work_id: currentNovel?.id?.toString(),
      current_chapter: currentChapter?.id,
      selected_text: selectedText,
      current_position: cursorPosition || undefined,
      writing_style: currentNovel?.writing_style,
      novel_genre: currentNovel?.genre,
    }

    try {
      // 发送消息并处理 SSE 流式响应
      await sendMessage(
        message,
        {
          ...context,
          sessionId: session.id,
        },
        // onEvent - 处理所有 SSE 事件
        (event: SSEEvent) => {
          console.log('📡 处理 SSE 事件:', event.type, event)
          
          switch (event.type) {
            case 'start':
              console.log('📡 SSE 开始')
              setSSEStatus('connected')
              break

            case 'chunk':
            case 'text':
              // 追加文本块（普通文本）
              if (typeof event.content === 'string') {
                console.log('📡 SSE text:', event.content.substring(0, 50))
                appendToMessage(session.id, assistantMessageId, event.content)
              }
              break
            
            case 'final_summary':
              // 最终总结（在所有工具执行完成后显示）
              if (typeof event.content === 'string') {
                console.log('✅ 最终总结:', event.content.substring(0, 50))
                appendToMessage(session.id, assistantMessageId, event.content)
              }
              break

            case 'tool_call':
              // 工具调用信息 - 不再累积到 metadata，而是直接显示在文本中
              console.log('工具调用:', event.tool, event.parameters)
              // 工具调用状态会通过 text 事件的 output_chunks 来显示
              // 这里不需要额外处理
              break

            case 'edit':
              // 编辑操作建议
              console.log('编辑操作:', event.operation)
              if (event.operation) {
                addEditOperation(session.id, assistantMessageId, event.operation)
              }
              break

            case 'tool_result':
              // 工具执行结果
              if (typeof event.content === 'object' && event.content !== null) {
                const { tool, success } = event.content
                console.log('🔧 工具结果:', tool, success)
                
                if (success && tool) {
                  // 章节相关工具：刷新章节列表
                  const chapterTools = [
                    'create_volume',
                    'create_chapter',
                    'create_volumes_and_chapters',
                    'delete_volumes_and_chapters',
                    'update_chapter_content',
                    'get_chapter_tree'
                  ]
                  
                  if (chapterTools.includes(tool)) {
                    if (currentNovel) {
                      console.log('🔄 刷新章节列表...')
                      useNovelStore.getState().loadVolumesAndChapters(currentNovel.id)
                    }
                  }
                }
              }
              break

            case 'status':
              // 状态更新 (显示思考过程)
              console.log('状态:', event.status, event.message, event.data)
              
              // 如果是 thinking 状态，显示思考过程
              if (event.status === 'thinking') {
                updateMessageMetadata(session.id, assistantMessageId, {
                  thinking: event.message,
                  thinkingNode: event.data?.node,
                })
              } else {
                // 其他状态更新
                updateMessageMetadata(session.id, assistantMessageId, {
                  status: event.status,
                  statusMessage: event.message,
                })
              }
              break

            case 'error':
              // 错误
              console.error('SSE 错误:', event.error)
              appendToMessage(
                session.id,
                assistantMessageId,
                '\n\n[错误: ' + event.error + ']'
              )
              setSSEStatus('error')
              break

            case 'complete':
              // 完成 - 清除思考状态
              console.log('📡 SSE 完成，清除思考状态')
              updateMessageMetadata(session.id, assistantMessageId, {
                thinking: undefined,
                thinkingNode: undefined,
                status: undefined,
                statusMessage: undefined,
              })
              setMessageStreaming(session.id, assistantMessageId, false)
              setIsLoading(false)
              setStreamingMessageId(null)
              setSSEStatus('disconnected')
              break
          }
        },
        // onComplete
        () => {
          console.log('📡 SSE onComplete，清除所有状态')
          updateMessageMetadata(session.id, assistantMessageId, {
            thinking: undefined,
            thinkingNode: undefined,
            status: undefined,
            statusMessage: undefined,
          })
          setMessageStreaming(session.id, assistantMessageId, false)
          setIsLoading(false)
          setStreamingMessageId(null)
          setSSEStatus('disconnected')
        },
        // onError
        (error) => {
          console.error('消息发送失败:', error)
          addMessage(session.id, {
            role: 'assistant',
            content: '抱歉，消息发送失败。请稍后重试。\n\n错误: ' + (error?.message || error),
            error: true,
          })
          setMessageStreaming(session.id, assistantMessageId, false)
          setIsLoading(false)
          setStreamingMessageId(null)
          setSSEStatus('error')
        }
      )
    } catch (error) {
      console.error('发送消息失败:', error)
      setIsLoading(false)
      setStreamingMessageId(null)
      setSSEStatus('error')
    }
  }, [
    getCurrentSession,
    addMessage,
    appendToMessage,
    setMessageStreaming,
    addEditOperation,
    updateMessageMetadata,
    setIsLoading,
    setStreamingMessageId,
    setSSEStatus,
    currentNovel,
    currentChapter,
    setCurrentInput,
  ])

  // 发送 WebSocket 消息
  const sendWSMessage = useCallback((data: any) => {
    wsRef.current?.send(data)
  }, [])

  return {
    handleSendMessage,
    sendWSMessage,
  }
}
