import { useState, useEffect, useCallback } from 'react'
import { getChatSessions, type ChatSession } from '@/api/chat.api'
import { useNovelStore } from '@/stores/novel.store'
import apiClient from '@/api/client'
import { ChevronDown, MessageSquare, Plus } from 'lucide-react'
import { cn } from '@/lib/utils'

interface SessionSelectorProps {
    currentSessionId: string | null
    onSessionChange: (sessionId: string | null) => void
    onNewSession: () => void
    refreshTrigger?: number  // 用于触发刷新的计数器
}

export function SessionSelector({
    currentSessionId,
    onSessionChange,
    onNewSession,
    refreshTrigger
}: SessionSelectorProps) {
    const [sessions, setSessions] = useState<ChatSession[]>([])
    const [isOpen, setIsOpen] = useState(false)
    const [loading, setLoading] = useState(false)

    // 加载会话列表
    const loadSessions = useCallback(async () => {
        console.log('📡 开始加载会话列表（本地）')
        setLoading(true)
        try {
            // 首先确保后端项目已打开
            await ensureProjectOpen()

            const response = await getChatSessions()
            console.log('📥 API 响应:', response)

            if (response.success) {
                setSessions(response.data.sessions)
                console.log('✅ 会话列表已刷新:', response.data.sessions.length, '个会话')
                console.log('会话详情:', response.data.sessions)
            } else {
                console.error('❌ API 返回失败:', response)
            }
        } catch (error) {
            console.error('❌ 加载会话列表失败:', error)
        } finally {
            setLoading(false)
        }
    }, [])

    // 确保后端项目已打开
    const ensureProjectOpen = async () => {
        const { currentNovel, lastOpenedProjectPath } = useNovelStore.getState()

        // 如果没有当前项目，跳过
        if (!currentNovel && !lastOpenedProjectPath) {
            return
        }

        try {
            // 检查后端项目状态
            const currentResponse = await apiClient.get('/api/project/current')

            // 如果后端项目未打开，但前端有项目，重新打开
            if (!currentResponse.data.project && lastOpenedProjectPath) {
                console.log('🔄 后端项目未打开，自动重新打开:', lastOpenedProjectPath)
                await apiClient.post('/api/project/open', {
                    project_path: lastOpenedProjectPath
                })
                console.log('✅ 项目已重新打开')
            }
        } catch (error) {
            console.error('❌ 检查/打开项目失败:', error)
        }
    }

    // 初始加载
    useEffect(() => {
        loadSessions()
    }, [loadSessions])

    // 监听刷新触发器
    useEffect(() => {
        if (refreshTrigger !== undefined && refreshTrigger > 0) {
            console.log('🔄 触发会话列表刷新')
            loadSessions()
        }
    }, [refreshTrigger, loadSessions])

    // 获取当前会话信息
    const currentSession = sessions.find(s => s.session_id === currentSessionId)

    // 格式化时间
    const formatTime = (timestamp: string) => {
        const date = new Date(timestamp)
        const now = new Date()
        const diff = now.getTime() - date.getTime()
        const minutes = Math.floor(diff / 60000)
        const hours = Math.floor(diff / 3600000)
        const days = Math.floor(diff / 86400000)

        if (minutes < 1) return '刚刚'
        if (minutes < 60) return `${minutes}分钟前`
        if (hours < 24) return `${hours}小时前`
        if (days < 7) return `${days}天前`
        return date.toLocaleDateString('zh-CN')
    }

    return (
        <div className="relative">
            {/* 当前会话显示/选择按钮 */}
            <button
                onClick={() => setIsOpen(!isOpen)}
                className={cn(
                    "w-full flex items-center justify-between px-3 py-2 rounded-lg",
                    "border bg-muted/30 hover:bg-muted/50 transition-colors",
                    "text-sm text-left"
                )}
            >
                <div className="flex items-center gap-2 flex-1 min-w-0">
                    <MessageSquare className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                    <div className="flex-1 min-w-0">
                        {currentSession ? (
                            <div className="flex flex-col">
                                <span className="text-sm font-medium truncate">
                                    {currentSession.title || "新对话"}
                                </span>
                                <span className="text-xs text-muted-foreground">
                                    {formatTime(currentSession.updated_at)} · {currentSession.message_count} 条消息
                                </span>
                            </div>
                        ) : (
                            <span className="text-muted-foreground">新对话</span>
                        )}
                    </div>
                </div>
                <ChevronDown className={cn(
                    "h-4 w-4 text-muted-foreground transition-transform flex-shrink-0",
                    isOpen && "rotate-180"
                )} />
            </button>

            {/* 会话列表下拉菜单 */}
            {isOpen && (
                <div className="absolute top-full left-0 right-0 z-50 mt-1 max-h-64 overflow-y-auto rounded-lg border border-line-1 bg-surface-1 py-1 shadow-apple">
                    {/* 新建会话按钮 */}
                    <button
                        onClick={() => {
                            onNewSession()
                            setIsOpen(false)
                        }}
                        className="w-full flex items-center gap-2 border-b border-line-1 px-3 py-2 text-[13px] text-ink-primary transition-colors hover:bg-surface-2"
                    >
                        <Plus className="h-4 w-4" />
                        <span className="font-medium">新建对话</span>
                    </button>

                    {/* 会话列表 */}
                    {loading ? (
                        <div className="px-3 py-4 text-center text-[13px] text-ink-secondary">
                            加载中...
                        </div>
                    ) : sessions.length === 0 ? (
                        <div className="px-3 py-4 text-center text-[13px] text-ink-secondary">
                            暂无历史会话
                        </div>
                    ) : (
                        sessions.map((session) => (
                            <button
                                key={session.session_id}
                                onClick={() => {
                                    onSessionChange(session.session_id)
                                    setIsOpen(false)
                                }}
                                className={cn(
                                    "w-full flex items-center justify-between px-3 py-2",
                                    "text-left text-[13px] text-ink-primary transition-colors hover:bg-surface-2",
                                    session.session_id === currentSessionId && "bg-surface-2"
                                )}
                            >
                                <div className="flex-1 min-w-0">
                                    <div className="truncate font-medium">
                                        {session.title || "新对话"}
                                    </div>
                                    <div className="text-xs text-ink-tertiary">
                                        {formatTime(session.updated_at)} · {session.message_count} 条消息
                                    </div>
                                </div>
                                {session.session_id === currentSessionId && (
                                    <div className="h-2 w-2 rounded-full bg-brand flex-shrink-0" />
                                )}
                            </button>
                        ))
                    )}
                </div>
            )}
        </div>
    )
}
