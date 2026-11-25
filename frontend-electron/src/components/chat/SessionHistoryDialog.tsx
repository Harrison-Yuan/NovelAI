import { useState, useEffect } from 'react'
import { chatApi, getChatSessions, type ChatSession } from '@/api/chat.api'
import { MessageSquare, Plus, Clock, Trash2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { confirmDialog } from '@/components/ui/feedback'
import { toast } from '@/stores/toast.store'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'

interface SessionHistoryDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  currentSessionId: string | null
  onSessionChange: (sessionId: string | null) => void
  onNewSession: () => void
  /** 删除成功之后把这次真正删掉的 id 交出去（父组件据此清掉内存里的实时投影） */
  onSessionDeleted: (deletedIds: string[]) => void
}

export function SessionHistoryDialog({
  open,
  onOpenChange,
  currentSessionId,
  onSessionChange,
  onNewSession,
  onSessionDeleted,
}: SessionHistoryDialogProps) {
  const [sessions, setSessions] = useState<ChatSession[]>([])
  const [loading, setLoading] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)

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

  /**
   * 删一条会话（连带它派生出来的子会话）。
   *
   * 删除的是**事实源**（事件流文件），不可恢复；所以先问一句，并把"连带几条"报成
   * 具体数字（`descendant_count` 与删侧同一份血缘），删完再回一句真带走了几条。
   * 正在看的那条被删掉时，自动切到剩下的最近一条；一条都不剩就回"新对话"。
   */
  const handleDelete = async (session: ChatSession) => {
    // 连带几条要说得出数：清单默认不收委派子（那是父某一格的下属），所以作者
    // 眼前只有这一条平级会话，看不见它底下挂了多少。删的是事实源、不可恢复，
    // 只写一句"子对话也一起删"等于让他赌个数目。
    const kids = session.descendant_count
    const ok = await confirmDialog({
      title: '删除这条对话？',
      message: kids
        ? `「${session.title || '新对话'}」连同它派生的 ${kids} 条子对话会被删掉，不能恢复。`
        : `「${session.title || '新对话'}」会被删掉，不能恢复。`,
      confirmText: '删除',
      danger: true,
    })
    if (!ok) return

    setDeletingId(session.session_id)
    try {
      const data = await chatApi.deleteSession(session.session_id)
      const gone = data.deleted_ids?.length ? data.deleted_ids : [session.session_id]
      const remaining = sessions.filter((item) => !gone.includes(item.session_id))
      setSessions(remaining)
      onSessionDeleted(gone)
      // 报实际带走了几条：清单上只少了一行，连带删掉的那几条原本就没露面，
      // 不吭声就等于让作者以为"只删了一条"。
      toast.success(gone.length > 1 ? `已删除 ${gone.length} 条对话记录` : '已删除该对话')
      if (currentSessionId && gone.includes(currentSessionId)) {
        const next = remaining.find((item) => !item.parent_session) ?? remaining[0]
        onSessionChange(next ? next.session_id : null)
      }
    } catch (error) {
      const { getErrorMessage } = await import('@/utils/errorHandler')
      toast.error(getErrorMessage(error))
    } finally {
      setDeletingId(null)
    }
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
              <div className="text-center py-8 text-[13px] text-ink-secondary">加载中...</div>
            ) : sessions.length === 0 ? (
              <div className="text-center py-8 text-[13px] text-ink-secondary">暂无历史对话</div>
            ) : (
              sessions.map((session) => {
                const active = session.session_id === currentSessionId
                const kids = session.descendant_count
                return (
                  <div
                    key={session.session_id}
                    className={cn(
                      'w-full flex items-start gap-1 rounded-lg border transition-all',
                      active
                        ? 'border-brand bg-brand/10'
                        : 'border-line-1 hover:border-line-2 hover:bg-surface-2'
                    )}
                  >
                    {/* 主体：点它切到这条会话。删除是旁边那一枚独立按钮，
                        放进同一只 button 里会变成嵌套按钮（HTML 不允许，也会误触）。 */}
                    <button
                      type="button"
                      onClick={() => handleSessionClick(session.session_id)}
                      className="flex flex-1 items-start gap-3 px-4 py-3 min-w-0 text-left"
                    >
                      {/* 图标 */}
                      <div
                        className={cn(
                          'flex items-center justify-center w-10 h-10 rounded-full flex-shrink-0',
                          active ? 'bg-brand/15' : 'bg-surface-2'
                        )}
                      >
                        <MessageSquare
                          className={cn('h-5 w-5', active ? 'text-brand' : 'text-ink-secondary')}
                        />
                      </div>

                      {/* 内容 */}
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <h3
                            className={cn(
                              'text-sm font-medium truncate',
                              active ? 'text-brand' : 'text-ink-primary'
                            )}
                          >
                            {session.title || '新对话'}
                          </h3>
                          {active && (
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

                    <button
                      type="button"
                      title={
                        kids ? `删除这条对话（连同它派生的 ${kids} 条子对话）` : '删除这条对话'
                      }
                      aria-label="删除这条对话"
                      disabled={deletingId === session.session_id}
                      onClick={(e) => {
                        e.stopPropagation()
                        void handleDelete(session)
                      }}
                      className="mt-2 mr-2 p-1.5 rounded-md text-ink-tertiary hover:text-danger hover:bg-surface-3 transition-colors shrink-0 disabled:opacity-40"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
