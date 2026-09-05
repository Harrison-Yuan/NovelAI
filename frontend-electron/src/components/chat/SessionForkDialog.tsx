/**
 * 会话分叉对话框 —— 挑一条对话事件当边界，复制出新会话继续聊。
 *
 * 它以前叫 VersionHistoryDialog，按钮标题也是"版本历史"：那是把一个与稿件毫无关系的
 * 入口放上了"版本历史"这个名字。这里管的是聊天会话的事件流，不是章节快照；作品里
 * "版本历史"只能指稿子（见 components/editor/VersionHistoryBar），两个入口同名，
 * 作者点开必然找错地方。
 */

import { useState, useEffect, useMemo } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { chatApi } from '@/api/chat.api'
import { useToast } from '@/hooks/use-toast'
import {
  GitBranch,
  GitFork,
  Loader2,
  MessageSquare,
  Bot,
  Wrench,
  Target,
  Play,
  Brain,
  ScrollText,
  AlertTriangle,
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface TimelineEvent {
  seq: number
  ts: string
  type: string
  summary: string
}

interface SeedInfo {
  session_id: string
  parent_session: string | null
  boundary_seq: number | null
  seed_length: number
  forked: boolean
}

interface ForkDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  sessionId: string | null
  /** 分叉成功后回调（切换到新会话） */
  onForked: (sessionId: string) => void
}

/** 事件类型 → 图标 */
function eventIcon(type: string) {
  if (type === 'user/message') return <MessageSquare className="h-4 w-4 text-brand" />
  if (type === 'assistant/message') return <Bot className="h-4 w-4 text-purple-400" />
  if (type.startsWith('tool/')) return <Wrench className="h-4 w-4 text-info" />
  if (type === 'goal/change') return <Target className="h-4 w-4 text-warning" />
  if (type.startsWith('turn/')) return <Play className="h-4 w-4 text-emerald-400" />
  if (type.startsWith('llm/')) return <Brain className="h-4 w-4 text-ink-secondary" />
  return <ScrollText className="h-4 w-4 text-ink-secondary" />
}

/** 事件类型 → 短标签 */
function eventTag(type: string) {
  const map: Record<string, string> = {
    'user/message': '用户',
    'assistant/message': '助手',
    'tool/call': '工具调用',
    'tool/result': '工具结果',
    'turn/start': '轮次开始',
    'turn/end': '轮次结束',
    'goal/change': '目标',
    'llm/request': '模型请求',
    'llm/response': '模型响应',
    'step/start': '步骤开始',
    'step/end': '步骤结束',
    'session/created': '会话创建',
    'session/end-seed': '种子边界',
    'session/title': '标题',
  }
  return map[type] || type
}

export function SessionForkDialog({
  open,
  onOpenChange,
  sessionId,
  onForked,
}: ForkDialogProps) {
  const { toast } = useToast()
  const [events, setEvents] = useState<TimelineEvent[]>([])
  const [seedInfo, setSeedInfo] = useState<SeedInfo | null>(null)
  const [selectedSeq, setSelectedSeq] = useState<number | null>(null)
  const [forkTitle, setForkTitle] = useState('')
  const [loading, setLoading] = useState(false)
  const [forking, setForking] = useState(false)

  // 加载事件时间线
  useEffect(() => {
    if (open && sessionId) {
      loadEvents()
    }
  }, [open, sessionId])

  const loadEvents = async () => {
    if (!sessionId) return

    setLoading(true)
    try {
      const data = await chatApi.getSessionEvents(sessionId, 500)
      setEvents(data.events)
      setSeedInfo(data.seed_info)
      // 默认选中最后一条事件（= 全部分叉）
      const last = data.events[data.events.length - 1]
      setSelectedSeq(last ? last.seq : null)
    } catch (error) {
      console.error('加载事件时间线失败:', error)
      toast({
        title: '加载失败',
        description: '无法加载会话事件时间线',
        variant: 'destructive',
      })
    } finally {
      setLoading(false)
    }
  }

  const handleFork = async () => {
    if (!sessionId || selectedSeq == null) return

    setForking(true)
    try {
      const data = await chatApi.forkSession(
        sessionId,
        selectedSeq,
        forkTitle.trim() || undefined
      )
      toast({
        title: '分叉成功',
        description: `已从边界 #${data.boundary_seq} 创建新会话`,
      })
      onOpenChange(false)
      // 切换到新会话并加载其历史
      onForked(data.session_id)
    } catch (error) {
      console.error('分叉失败:', error)
      toast({
        title: '分叉失败',
        description: '无法从该边界分叉会话',
        variant: 'destructive',
      })
    } finally {
      setForking(false)
    }
  }

  const formatTime = (isoString: string) => {
    const date = new Date(isoString)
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

  const selectedEvent = useMemo(
    () => events.find((e) => e.seq === selectedSeq) || null,
    [events, selectedSeq]
  )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <GitBranch className="h-5 w-5 text-brand" />
            会话分叉
          </DialogTitle>
          <DialogDescription>
            选择分叉边界（从该事件复制为止），创建新会话继续——原会话不受影响
          </DialogDescription>
        </DialogHeader>

        {/* 血缘信息 */}
        {seedInfo?.forked && (
          <div className="flex items-center gap-2 px-3 py-2 rounded-lg border border-brand/20 bg-brand/5 text-xs text-ink-secondary">
            <GitFork className="h-3.5 w-3.5 text-brand flex-shrink-0" />
            <span className="truncate">
              本会话由「{seedInfo.parent_session}」在边界 #
              {seedInfo.boundary_seq} 分叉而来（种子 {seedInfo.seed_length} 条事件）
            </span>
          </div>
        )}

        {/* 事件时间线 */}
        <div className="flex-1 overflow-y-auto py-2">
          {loading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-6 w-6 animate-spin text-ink-secondary" />
            </div>
          ) : events.length === 0 ? (
            <div className="text-center py-8 text-ink-secondary text-[13px]">
              暂无事件，无法分叉
            </div>
          ) : (
            <div className="space-y-1">
              {events.map((event) => {
                const isSelected = event.seq === selectedSeq
                return (
                  <button
                    key={event.seq}
                    onClick={() => setSelectedSeq(event.seq)}
                    className={cn(
                      'w-full flex items-center gap-3 px-3 py-2 rounded-lg border text-left transition-colors',
                      isSelected
                        ? 'border-brand bg-brand/5'
                        : 'border-transparent hover:bg-surface-2/60'
                    )}
                  >
                    {/* 单选指示 */}
                    <span
                      className={cn(
                        'w-4 h-4 rounded-full border flex-shrink-0 flex items-center justify-center',
                        isSelected
                          ? 'border-brand'
                          : 'border-ink-secondary/40'
                      )}
                    >
                      {isSelected && (
                        <span className="w-2 h-2 rounded-full bg-brand" />
                      )}
                    </span>
                    <span className="flex-shrink-0">{eventIcon(event.type)}</span>
                    <span className="w-16 flex-shrink-0 text-[11px] text-ink-secondary">
                      #{event.seq}
                    </span>
                    <span className="flex-1 min-w-0">
                      <span className="block text-[13px] truncate">
                        {event.summary || '—'}
                      </span>
                    </span>
                    <span className="flex-shrink-0 text-[11px] px-2 py-0.5 rounded-full bg-surface-2 text-ink-secondary">
                      {eventTag(event.type)}
                    </span>
                    <span className="flex-shrink-0 text-[11px] text-ink-secondary w-14 text-right">
                      {formatTime(event.ts)}
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* 分叉表单 */}
        <div className="border-t pt-4 space-y-3">
          <div>
            <Label htmlFor="fork-title" className="text-xs">
              新会话标题（可选）
            </Label>
            <Input
              id="fork-title"
              placeholder={
                selectedEvent
                  ? `例如：从「${selectedEvent.summary?.slice(0, 12)}」继续改写`
                  : '给分叉会话起个名字...'
              }
              value={forkTitle}
              onChange={(e) => setForkTitle(e.target.value)}
              className="mt-1"
            />
          </div>
          <div className="flex items-center justify-between gap-3">
            <p className="text-xs text-ink-secondary">
              {selectedEvent
                ? `将复制到事件 #${selectedEvent.seq} 为止（${selectedEvent.summary?.slice(0, 20)}…）`
                : '请选择分叉边界'}
            </p>
            <Button
              onClick={handleFork}
              disabled={selectedSeq == null || forking}
            >
              {forking ? (
                <>
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  分叉中...
                </>
              ) : (
                <>
                  <GitFork className="h-4 w-4 mr-2" />
                  从该点分叉
                </>
              )}
            </Button>
          </div>
          <div className="flex items-start gap-2 text-[11px] text-ink-secondary">
            <AlertTriangle className="h-3.5 w-3.5 text-warning flex-shrink-0 mt-0.5" />
            <span>
              分叉不会修改原会话（append-only 事件流）。分叉后的新会话继承此前的全部上下文，可继续独立对话。
            </span>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
