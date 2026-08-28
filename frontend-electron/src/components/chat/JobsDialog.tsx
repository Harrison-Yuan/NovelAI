import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { jobsApi, Job, JobStatus } from '@/api/jobs.api'
import { useToast } from '@/hooks/use-toast'
import {
  ListTodo,
  Loader2,
  XCircle,
  CheckCircle2,
  AlertTriangle,
  CircleDashed,
  Clock,
  Inbox,
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface JobsDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

const STATUS_TABS: { key: JobStatus | 'all'; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'running', label: '运行中' },
  { key: 'completed', label: '已完成' },
  { key: 'failed', label: '失败' },
]

/** 状态 → 徽章样式与图标 */
function statusBadge(status: JobStatus) {
  const map: Record<JobStatus, { label: string; className: string; icon: React.ReactNode }> = {
    pending: {
      label: '排队中',
      className: 'bg-ink-secondary/10 text-ink-secondary',
      icon: <Clock className="h-3 w-3" />,
    },
    running: {
      label: '执行中',
      className: 'bg-info/10 text-info',
      icon: <Loader2 className="h-3 w-3 animate-spin" />,
    },
    completed: {
      label: '已完成',
      className: 'bg-emerald-500/10 text-emerald-500',
      icon: <CheckCircle2 className="h-3 w-3" />,
    },
    failed: {
      label: '失败',
      className: 'bg-red-500/10 text-red-500',
      icon: <AlertTriangle className="h-3 w-3" />,
    },
    cancelled: {
      label: '已取消',
      className: 'bg-warning/10 text-warning',
      icon: <XCircle className="h-3 w-3" />,
    },
  }
  return map[status]
}

export function JobsDialog({ open, onOpenChange }: JobsDialogProps) {
  const { toast } = useToast()
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(false)
  const [activeTab, setActiveTab] = useState<JobStatus | 'all'>('all')
  const [cancellingId, setCancellingId] = useState<string | null>(null)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const loadJobs = useCallback(async () => {
    setLoading(true)
    try {
      const data = await jobsApi.listJobs(activeTab === 'all' ? undefined : activeTab, 50)
      setJobs(data.jobs)
    } catch (error) {
      console.error('加载任务失败:', error)
    } finally {
      setLoading(false)
    }
  }, [activeTab])

  // 打开时加载 + 轮询刷新（3s）
  useEffect(() => {
    if (!open) return

    loadJobs()
    timerRef.current = setInterval(loadJobs, 3000)
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current)
        timerRef.current = null
      }
    }
  }, [open, loadJobs])

  // 切换 tab 立即刷新
  useEffect(() => {
    if (open) loadJobs()
  }, [activeTab, open, loadJobs])

  const handleCancel = async (job: Job) => {
    setCancellingId(job.task_id)
    try {
      await jobsApi.cancelJob(job.task_id)
      toast({ title: '已请求取消', description: `任务「${job.task_name}」正在取消...` })
      loadJobs()
    } catch (error) {
      console.error('取消任务失败:', error)
      toast({
        title: '取消失败',
        description: '无法取消该任务',
        variant: 'destructive',
      })
    } finally {
      setCancellingId(null)
    }
  }

  const formatTime = (iso: string | null) => {
    if (!iso) return '—'
    const date = new Date(iso)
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

  const canCancel = (job: Job) => job.status === 'running' || job.status === 'pending'

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ListTodo className="h-5 w-5 text-brand" />
            任务队列
          </DialogTitle>
          <DialogDescription>后台任务异步执行，进度实时刷新，完成/失败不影响对话</DialogDescription>
        </DialogHeader>

        {/* 状态筛选 */}
        <div className="flex gap-1 border-b pb-3">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.key}
              className={cn(
                'px-3 py-1.5 text-[13px] font-medium rounded-lg transition-colors',
                activeTab === tab.key
                  ? 'bg-brand/10 text-brand'
                  : 'text-ink-secondary hover:text-ink-primary'
              )}
              onClick={() => setActiveTab(tab.key)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* 任务列表 */}
        <div className="flex-1 overflow-y-auto py-2">
          {loading && jobs.length === 0 ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-6 w-6 animate-spin text-ink-secondary" />
            </div>
          ) : jobs.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-10 text-ink-secondary">
              <Inbox className="h-8 w-8 mb-2 opacity-40" />
              <p className="text-[13px]">暂无任务</p>
              <p className="text-xs opacity-70 mt-1">
                长任务（一致性检查、批量改写等）将在此展示进度
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {jobs.map((job) => {
                const badge = statusBadge(job.status)
                const cancellable = canCancel(job)
                return (
                  <div
                    key={job.task_id}
                    className="p-3 rounded-lg border hover:bg-surface-2/40 transition-colors"
                  >
                    {/* 头部：名称 + 状态 + 取消 */}
                    <div className="flex items-center gap-2">
                      <span className="flex-1 min-w-0 text-[13px] font-medium truncate">
                        {job.task_name}
                        <span className="ml-2 text-[11px] text-ink-secondary font-normal">
                          #{job.task_id.slice(0, 8)}
                        </span>
                      </span>
                      <span
                        className={cn(
                          'flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full',
                          badge.className
                        )}
                      >
                        {badge.icon}
                        {badge.label}
                      </span>
                      {cancellable && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-6 px-2 text-[11px] text-ink-secondary hover:text-red-500"
                          disabled={cancellingId === job.task_id}
                          onClick={() => handleCancel(job)}
                        >
                          <XCircle className="h-3 w-3 mr-1" />
                          {cancellingId === job.task_id ? '取消中' : '取消'}
                        </Button>
                      )}
                    </div>

                    {/* 进度条 */}
                    <div className="mt-2 flex items-center gap-2">
                      <div className="flex-1 h-1.5 rounded-full bg-surface-2 overflow-hidden">
                        <div
                          className={cn(
                            'h-full rounded-full transition-all duration-500',
                            job.status === 'failed'
                              ? 'bg-red-500'
                              : job.status === 'cancelled'
                                ? 'bg-warning'
                                : job.status === 'completed'
                                  ? 'bg-emerald-500'
                                  : 'bg-brand'
                          )}
                          style={{ width: `${job.progress}%` }}
                        />
                      </div>
                      <span className="text-[11px] text-ink-secondary w-8 text-right">
                        {job.progress}%
                      </span>
                    </div>

                    {/* 消息 + 时间 */}
                    <div className="mt-1.5 flex items-center gap-2 text-[11px] text-ink-secondary">
                      <span className="flex-1 min-w-0 truncate">
                        {job.message || (job.error ? `错误: ${job.error}` : '—')}
                      </span>
                      <span>{formatTime(job.created_at)}</span>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        {/* 提示 */}
        <div className="flex items-start gap-2 text-[11px] text-ink-secondary border-t pt-3">
          <CircleDashed className="h-3.5 w-3.5 text-ink-secondary flex-shrink-0 mt-0.5" />
          <span>任务在后台异步执行，关闭此面板不影响运行；完成后可通过会话通知查看结果。</span>
        </div>
      </DialogContent>
    </Dialog>
  )
}
