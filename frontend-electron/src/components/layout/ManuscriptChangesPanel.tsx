/**
 * 左侧栏「稿件改动」面板 —— 全书那一本"还有什么悬着、最近动过哪几章"的账。
 *
 * 为什么作者需要它：AI 改已有章节会先出提案，作者不打开那一章就永远撞不见那处
 * 悬着的改动。这本账系统原先只喂给模型（读侧那句"N 章共 M 份待审提案尚未写入正文"），
 * 人这一侧没有入口。
 *
 * 计数一律以后端为准：pending_hunks 与读侧注解、正文里那套内联审阅同出一个函数，
 * 前端不另算一遍 —— 两套算法迟早数出两个数，而作者信的是他看见的那个。
 *
 * 面板刻意不做"一键处理全部"：一处改动要不要，只有对着那一段的作者能判断。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight, GitCommitHorizontal } from 'lucide-react'
import { projectApi, type ChapterChangesOverview } from '@/api/project.api'
import { useNovelStore } from '@/stores/novel.store'
import { useProposalStore } from '@/stores/proposal.store'
import { cn } from '@/lib/utils'

function relativeTime(iso: string): string {
  const then = new Date(iso).getTime()
  if (!Number.isFinite(then)) return ''
  const mins = Math.floor((Date.now() - then) / 60000)
  if (mins < 1) return '刚刚'
  if (mins < 60) return `${mins} 分钟前`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.floor(hours / 24)} 天前`
}

export function ManuscriptChangesPanel() {
  const { currentNovel, currentChapter, openChapter, lastOpenedProjectPath } = useNovelStore()
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<ChapterChangesOverview | null>(null)
  // 拉不到就当没有：这本账是提示性的，绝不该为它拦住写作，也不该弹错误打扰作者
  const [failed, setFailed] = useState(false)

  // 只认最后一次请求的返回：换作品时旧作品的账晚到会盖成新作品的数字
  const seqRef = useRef(0)

  const load = useCallback(async () => {
    const seq = ++seqRef.current
    try {
      const res = await projectApi.getChapterChanges()
      if (seq !== seqRef.current) return
      setData(res)
      setFailed(false)
    } catch (error) {
      if (seq !== seqRef.current) return
      console.error('[changes] 读取全书改动失败:', error)
      setData(null)
      setFailed(true)
    }
  }, [])

  // 换作品 / 增删章节后刷新；换章也刷 —— 作者多半是在某一章里把待审改动处理完的
  useEffect(() => {
    if (!lastOpenedProjectPath) {
      setData(null)
      return
    }
    void load()
  }, [lastOpenedProjectPath, currentNovel?.chapters.length, currentChapter?.id, load])

  // 本章待审处数一变（作者在正文里点了保留/撤回），全书这本账就旧了 → 重取。
  // 不这么接就得为它发明一套事件：store 里已经有这份真相，直接看它。
  const pendingHere = useProposalStore((s) =>
    s.proposals.reduce((n, p) => n + p.hunks.length, 0)
  )
  const prevPendingRef = useRef<number | null>(null)
  useEffect(() => {
    const prev = prevPendingRef.current
    prevPendingRef.current = pendingHere
    // 首帧不取（上面的换作品/换章已经取过），数字没变也不取
    if (prev === null || prev === pendingHere || !lastOpenedProjectPath) return
    void load()
  }, [pendingHere, lastOpenedProjectPath, load])

  const chapters = data?.chapters || []
  const total = data?.pending_hunks_total || 0

  return (
    <div className="border-b flex-shrink-0">
      <button
        onClick={() => {
          const next = !open
          setOpen(next)
          if (next) void load() // 展开即重取：顶栏处理完的改动，不该在这里还挂着旧数
        }}
        title={total ? `${chapters.length} 章共有 ${total} 处 AI 改动等你确认` : '稿件改动'}
        className="w-full flex items-center gap-2 px-3 py-2 text-[13px] transition-colors hover:bg-accent"
      >
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        )}
        <GitCommitHorizontal className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />
        <span className="flex-1 text-left">稿件改动</span>
        {/* 琥珀角标 = 全书还悬着几处；0 就不显示，常驻的 0 只是噪声 */}
        {total > 0 && (
          <span className="min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-[10px] leading-4 text-white text-center tabular-nums">
            {total > 99 ? '99+' : total}
          </span>
        )}
      </button>

      {open && (
        <div className="max-h-40 overflow-y-auto pb-1">
          {failed && (
            <div className="px-3 py-2 text-xs text-muted-foreground">暂时读不到改动账目</div>
          )}
          {!failed && !chapters.length && (
            <div className="px-3 py-2 text-xs text-muted-foreground">
              没有悬着的改动，最近也没改过哪一章
            </div>
          )}
          {chapters.map((ch) => (
            <button
              key={ch.chapter_id}
              onClick={() => openChapter(ch.chapter_id)}
              className={cn(
                'w-full flex items-center gap-2 px-3 py-1.5 text-left text-[13px] transition-colors hover:bg-accent',
                currentChapter?.id === ch.chapter_id && 'bg-accent'
              )}
            >
              <span className="w-8 flex-shrink-0 text-right text-xs font-semibold tabular-nums text-muted-foreground/60">
                {ch.order}
              </span>
              <span className="flex-1 truncate">{ch.title}</span>
              {ch.pending_hunks > 0 ? (
                <span className="flex-shrink-0 text-[11px] text-amber-600 dark:text-amber-500 tabular-nums">
                  {ch.pending_hunks} 处待确认
                </span>
              ) : (
                <span
                  className="flex-shrink-0 text-[11px] text-muted-foreground"
                  title={`最后修改：${ch.updated_at}`}
                >
                  {relativeTime(ch.updated_at)}
                </span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
