import { useState, useEffect } from 'react'
import { getChatSessions, type ChatSession } from '@/api/chat.api'
import { MessageSquare, Plus, Clock } from 'lucide-react'
import { cn } from '@/lib/utils'
import {
    Dialog,
    DialogContent,
    DialogHeader,
    DialogTitle,
} from '@/components/ui/dialog'

interface SessionHistoryDialogProps {
    open: boolean
    onOpenChange: (open: boolean) => void
    currentSessionId: string | null
    onSessionChange: (sessionId: string) => void
    onNewSession: () => void
}

export function SessionHistoryDialog({
    open,
    onOpenChange,
    currentSessionId,
    onSessionChange,
    onNewSession
}: SessionHistoryDialogProps) {
    const [sessions, setSessions] = useState<ChatSession[]>([])
    const [loading, setLoading] = useState(false)

    // 加载会话列表
    useEffect(() => {
        const loadSessions = async () => {
            if (!open) return

            setLoading(true)
            try {
                const response = await getChatSessions()
                if (response.success) {
                    setSessions(response.data.sessions)
                }
            } catch (error) {
                console.error('加载会话列表失败:', error)
            } finally {
                setLoading(false)
            }
        }

        loadSessions()
    }, [open])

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

    const handleSessionClick = (sessionId: string) => {
        onSessionChange(sessionId)
        onOpenChange(false)
    }

    const handleNewSession = () => {
        onNewSession()
        onOpenChange(false)
    }

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="sm:max-w-[500px]">
                <DialogHeader>
                    <DialogTitle className="flex items-center gap-2">
                        <MessageSquare className="h-5 w-5" />
                        对话历史
                    </DialogTitle>
                </DialogHeader>

                <div className="space-y-2">
                    {/* 新建对话按钮 */}
                    <button
                        onClick={handleNewSession}
                        className="w-full flex items-center gap-3 px-4 py-3 rounded-lg border-2 border-dashed border-line-1 hover:border-brand hover:bg-brand/10 transition-colors group"
                    >
                        <div className="flex items-center justify-center w-10 h-10 rounded-full bg-brand/15 group-hover:bg-brand/20 transition-colors">
                            <Plus className="h-5 w-5 text-brand" />
                        </div>
                        <span className="text-sm font-medium text-ink-primary group-hover:text-brand">
                            新建对话
                        </span>
                    </button>

                    {/* 会话列表 */}
                    <div className="max-h-[400px] overflow-y-auto space-y-2">
                        {loading ? (
                            <div className="text-center py-8 text-[13px] text-ink-secondary">
                                加载中...
                            </div>
                        ) : sessions.length === 0 ? (
                            <div className="text-center py-8 text-[13px] text-ink-secondary">
                                暂无历史对话
                            </div>
                        ) : (
                            sessions.map((session) => (
                                <button
                                    key={session.session_id}
                                    onClick={() => handleSessionClick(session.session_id)}
                                    className={cn(
                                        "w-full flex items-start gap-3 px-4 py-3 rounded-lg border transition-all text-left",
                                        session.session_id === currentSessionId
                                            ? "border-brand bg-brand/10"
                                            : "border-line-1 hover:border-line-2 hover:bg-surface-2"
                                    )}
                                >
                                    {/* 图标 */}
                                    <div className={cn(
                                        "flex items-center justify-center w-10 h-10 rounded-full flex-shrink-0",
                                        session.session_id === currentSessionId
                                            ? "bg-brand/15"
                                            : "bg-surface-2"
                                    )}>
                                        <MessageSquare className={cn(
                                            "h-5 w-5",
                                            session.session_id === currentSessionId
                                                ? "text-brand"
                                                : "text-ink-secondary"
                                        )} />
                                    </div>

                                    {/* 内容 */}
                                    <div className="flex-1 min-w-0">
                                        <div className="flex items-center justify-between gap-2 mb-1">
                                            <h3 className={cn(
                                                "text-sm font-medium truncate",
                                                session.session_id === currentSessionId
                                                    ? "text-brand"
                                                    : "text-ink-primary"
                                            )}>
                                                {/* ↳ = 它是从别处另开的一条（沿用原名）。
                                                    不写"分叉"：那是要人先懂一个实现概念。 */}
                                                {session.parent_session && (
                                                    <span className="text-ink-tertiary mr-1">↳</span>
                                                )}
                                                {session.title || "新对话"}
                                            </h3>
                                            {session.session_id === currentSessionId && (
                                                <div className="h-2 w-2 rounded-full bg-brand flex-shrink-0" />
                                            )}
                                        </div>
                                        <div className="flex items-center gap-2 text-xs text-ink-secondary">
                                            <Clock className="h-3 w-3" />
                                            <span>{formatTime(session.updated_at)}</span>
                                            <span>·</span>
                                            <span>{session.message_count} 条消息</span>
                                        </div>
                                    </div>
                                </button>
                            ))
                        )}
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    )
}
