/**
 * 任务队列 —— 挂在输入框上方的内联条。
 *
 * 为什么不再是"头部一个图标按钮 + 点开弹窗"：那个入口有三处说不上话的地方 ——
 * ① 按钮上没有任何角标，作者不点进去就完全不知道后台有没有在跑；
 * ② 弹窗只在打开时轮询（关掉就再也没有任何刷新），任务跑完了界面上一处变化都没有；
 * ③ 它管的东西其实只有一个问题："现在有活在跑吗？跑到哪了？" —— 一个问题不值一个弹窗。
 *
 * 于是改成：有活在跑就出现在输入框上方，跑完确认过（或 60 秒）就自己消失，
 * 一条都没有时整块不占位置。终态那一刻补一条 toast —— 行要消失，
 * 不喊一声就没人知道它成了。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, AlertTriangle, XCircle, Loader2, Clock, X } from 'lucide-react'
import { jobsApi, type Job } from '@/api/jobs.api'
import { useToast } from '@/hooks/use-toast'
import { cn } from '@/lib/utils'

const ACTIVE = new Set(['pending', 'running'])
/** 轮询节奏：有活在跑问得勤，没活时也得能发现新活，但不必每 3 秒一趟 */
const TICK_ACTIVE_MS = 3000
const TICK_IDLE_MS = 20000
/** 跑完的那条在条上停留多久后自动收起（作者没点叉也留给 TA 一分钟看结果） */
const DONE_LINGER_MS = 60000
/** 超过这么多行就折叠，别把输入框顶出屏幕 */
const MAX_ROWS = 3

interface DoneEntry {
  taskId: string
  finishedAt: number
}

export function JobsStrip() {
  const { toast } = useToast()
  const [jobs, setJobs] = useState<Job[]>([])
  const [done, setDone] = useState<DoneEntry[]>([])
  const [expanded, setExpanded] = useState(false)
  const [cancelling, setCancelling] = useState<string | null>(null)

  // 本次挂载期间"见过它在跑"的那些任务：只有它们结束后才值得留在条上。
  // 没有这份判断，一打开作品就会把磁盘上那些跑完很久的历史任务全铺出来。
  const everActiveRef = useRef<Set<string>>(new Set())
  const announcedRef = useRef<Set<string>>(new Set())
  const hasActiveRef = useRef(false)

  const apply = useCallback(
    (list: Job[]) => {
      const now = Date.now()
      hasActiveRef.current = list.some((job) => ACTIVE.has(job.status))
      for (const job of list) {
        if (!ACTIVE.has(job.status)) continue
        everActiveRef.current.add(job.task_id)
      }
      const freshlyDone = list.filter(
        (job) =>
          !ACTIVE.has(job.status) &&
          everActiveRef.current.has(job.task_id) &&
          !announcedRef.current.has(job.task_id)
      )
      if (freshlyDone.length > 0) {
        for (const job of freshlyDone) {
          announcedRef.current.add(job.task_id)
          const failed = job.status === 'failed'
          toast({
            title: failed ? `任务失败：${job.task_name}` : `任务完成：${job.task_name}`,
            description: job.error || job.message || (job.status === 'cancelled' ? '已取消' : ''),
            variant: failed ? 'destructive' : 'default',
          })
        }
        setDone((prev) => [
          ...prev,
          ...freshlyDone.map((job) => ({ taskId: job.task_id, finishedAt: now })),
        ])
      }
      setJobs(list)
      // 停留到点的收起来（在轮询回调里剪，不在渲染里改 state）：
      // 跑完的那条不该一直占着输入框上方那块地方
      setDone((prev) => {
        const kept = prev.filter((d) => now - d.finishedAt < DONE_LINGER_MS)
        return kept.length === prev.length ? prev : kept
      })
    },
    [toast]
  )

  // 轮询链只在挂载时启动一次：它要的是"最新那份 apply"，不是"apply 的身份"。
  // 上一版把 apply 写进了依赖，而 apply 依赖的 toast 每次渲染都是新闭包，
  // 于是每次渲染都重挂载 effect → 每次重挂载立刻发一趟 /api/jobs → 回包 setJobs 又渲染一次，
  // 自持成一场请求风暴（toast 那边已修，但"轮询该跟着回调身份重启"这件事本身就是错的）。
  const applyRef = useRef(apply)
  useEffect(() => {
    applyRef.current = apply
  })

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout>

    const tick = async () => {
      try {
        const data = await jobsApi.listJobs(undefined, 50)
        if (!cancelled) applyRef.current(data.jobs)
      } catch (error) {
        // 读不到就当这一拍没变化：条上已经画出来的东西不该被一次失败抹掉
        console.error('[jobs] 任务列表读取失败:', error)
      } finally {
        if (!cancelled) {
          timer = setTimeout(tick, hasActiveRef.current ? TICK_ACTIVE_MS : TICK_IDLE_MS)
        }
      }
    }

    tick()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [])

  const running = jobs.filter((job) => ACTIVE.has(job.status))

  // 刚跑完的：只留本次挂载期间"见过它在跑"的那些（`done` 由 apply 维护与修剪）
  const deadline = Date.now() - DONE_LINGER_MS
  const lingering = jobs.filter((job) =>
    done.some((d) => d.taskId === job.task_id && d.finishedAt >= deadline)
  )

  const rows = [...running, ...lingering]
  if (rows.length === 0) return null

  const shown = expanded ? rows : rows.slice(0, MAX_ROWS)
  const hidden = rows.length - shown.length

  const dismiss = (taskId: string) => {
    announcedRef.current.add(taskId)
    setDone((prev) => prev.filter((d) => d.taskId !== taskId))
  }

  const handleCancel = async (job: Job) => {
    setCancelling(job.task_id)
    try {
      await jobsApi.cancelJob(job.task_id)
    } catch (error) {
      console.error('[jobs] 取消失败:', error)
      toast({ title: '取消失败', description: job.task_name, variant: 'destructive' })
    } finally {
      setCancelling(null)
    }
  }

  return (
    <div className="mb-2 rounded-xl border border-line-1 bg-surface-1 overflow-hidden">
      <div className="flex items-center gap-2 px-3 pt-2 pb-1 text-[11px] text-ink-secondary">
        <span>{running.length > 0 ? `${running.length} 个任务在跑` : '任务已结束'}</span>
        <span className="flex-1" />
        {rows.length > MAX_ROWS && (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="hover:text-ink-primary transition-colors"
          >
            {expanded ? '收起' : `展开全部 ${rows.length} 条`}
          </button>
        )}
      </div>
      <div className="px-2 pb-2 space-y-1">
        {shown.map((job) => {
          const isRunning = ACTIVE.has(job.status)
          return (
            <div
              key={job.task_id}
              className="rounded-lg px-2 py-1.5 hover:bg-surface-2/60 transition-colors"
            >
              <div className="flex items-center gap-2 text-[12px]">
                <StatusMark status={job.status} />
                <span className="flex-1 min-w-0 truncate text-ink-primary">{job.task_name}</span>
                <span className="shrink-0 text-[11px] text-ink-secondary tabular-nums">
                  {isRunning ? `${job.progress}%` : statusLabel(job.status)}
                </span>
                {isRunning ? (
                  <button
                    onClick={() => handleCancel(job)}
                    disabled={cancelling === job.task_id}
                    className="shrink-0 text-[11px] text-ink-secondary hover:text-red-500 transition-colors disabled:opacity-50"
                  >
                    {cancelling === job.task_id ? '取消中' : '取消'}
                  </button>
                ) : (
                  <button
                    onClick={() => dismiss(job.task_id)}
                    className="shrink-0 text-ink-secondary hover:text-ink-primary transition-colors"
                    title="知道了"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
              <div className="mt-1 flex items-center gap-2">
                <div className="flex-1 h-1 rounded-full bg-surface-2 overflow-hidden">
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
                    style={{ width: `${Math.max(0, Math.min(100, job.progress))}%` }}
                  />
                </div>
                {(job.message || job.error) && (
                  <span className="shrink-0 max-w-[55%] truncate text-[11px] text-ink-secondary">
                    {job.error || job.message}
                  </span>
                )}
              </div>
            </div>
          )
        })}
        {hidden > 0 && (
          <button
            onClick={() => setExpanded(true)}
            className="w-full text-[11px] text-ink-secondary hover:text-ink-primary transition-colors py-0.5"
          >
            还有 {hidden} 条…
          </button>
        )}
      </div>
    </div>
  )
}

function StatusMark({ status }: { status: Job['status'] }) {
  if (status === 'running')
    return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-info" />
  if (status === 'pending') return <Clock className="h-3.5 w-3.5 shrink-0 text-ink-secondary" />
  if (status === 'completed')
    return <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
  if (status === 'failed') return <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-500" />
  return <XCircle className="h-3.5 w-3.5 shrink-0 text-warning" />
}

function statusLabel(status: Job['status']): string {
  if (status === 'completed') return '已完成'
  if (status === 'failed') return '失败'
  return '已取消'
}
