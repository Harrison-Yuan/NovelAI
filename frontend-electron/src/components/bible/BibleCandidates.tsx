/**
 * BibleCandidates —— L1 提取结果的"待确认候选"区
 *
 * 放在角色 / 设定 / 矛盾 / 伏笔四个面板的列表上方。
 * 后端每次都从 l1_index 现算候选（候选本身不落盘），这里只负责：
 *   采纳 → 写进圣经（同名条目只补出处章节，不会覆盖用户手填的内容）
 *   忽略 → 记进忽略名单，以后不再出现
 * 出处章节（origin_chapters）就是"这条是从哪几章提取出来的"，点一下能看懂。
 * 那一串是**身份号**（`chapter_no`），念给作者读的换算只走 `lib/chapterRef.formatChapters`。
 */

import { useCallback, useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, Sparkles, Check, X, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { formatChapters } from '@/lib/chapterRef'
import { toast } from '@/stores/toast.store'
import {
  bibleCandidateApi,
  type BibleCandidate,
  type BibleCandidateKind,
} from '@/api/bible-candidate.api'
import { useNovelStore } from '@/stores/novel.store'
import { cn } from '@/lib/utils'

const KIND_LABEL: Record<BibleCandidateKind, string> = {
  characters: '角色',
  concepts: '设定',
  conflicts: '矛盾',
  foreshadowing: '伏笔',
}

function metaLine(item: BibleCandidate): string {
  const parts: string[] = []
  if (item.kind === 'concepts' && item.category) parts.push(item.category)
  if (item.kind === 'concepts' && item.importance) parts.push(`重要性 ${item.importance}`)
  if (item.kind === 'characters' && item.aliases.length)
    parts.push(`别名 ${item.aliases.join('、')}`)
  if (item.kind === 'conflicts' && item.participants.length)
    parts.push(item.participants.join(' × '))
  return parts.join(' · ')
}

interface BibleCandidatesProps {
  kind: BibleCandidateKind
  /** 采纳成功后父面板重新拉取自己的列表 */
  onAdopted?: () => void
}

export function BibleCandidates({ kind, onAdopted }: BibleCandidatesProps) {
  const [items, setItems] = useState<BibleCandidate[]>([])
  const [expanded, setExpanded] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // 出处那串是身份号：换算成"第几章"要的清单从 store 现取，不为此新发一次请求
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)

  const load = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)
      setItems(await bibleCandidateApi.list(kind))
    } catch (e) {
      console.error('加载圣经候选失败:', e)
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }, [kind])

  useEffect(() => {
    load()
  }, [load])

  if (error) {
    return (
      <div className="flex items-center justify-between gap-2 px-3 py-2 text-[11px] text-error bg-surface-2 rounded-lg">
        <span className="truncate">候选加载失败：{error}</span>
        <Button size="sm" variant="ghost" className="h-6 px-2 text-[11px] gap-1" onClick={load}>
          <RefreshCw className="w-3 h-3" />
          重试
        </Button>
      </div>
    )
  }

  if (!loading && items.length === 0) return null

  const label = KIND_LABEL[kind]
  const pending = items.filter((i) => !i.adopted).length

  const handleAdopt = async (item: BibleCandidate) => {
    try {
      const res = await bibleCandidateApi.adopt(kind, [item.key])
      if (res?.created?.length) toast.success(`已采纳「${item.name}」，已加入${label}`)
      else if (res?.merged?.length) toast.success(`「${item.name}」已在${label}中，已补齐出处章节`)
      else if (res?.missing?.length) toast.error('这条候选已经不在提取结果里了，请刷新')
      await load()
      onAdopted?.()
    } catch (e) {
      console.error('采纳候选失败:', e)
      toast.error(`采纳失败: ${e instanceof Error ? e.message : e}`)
    }
  }

  const handleIgnore = async (item: BibleCandidate) => {
    try {
      await bibleCandidateApi.ignore([item.key])
      setItems((prev) => prev.filter((i) => i.key !== item.key))
      toast.success(`已忽略「${item.name}」，不会再出现在候选里`)
    } catch (e) {
      console.error('忽略候选失败:', e)
      toast.error(`忽略失败: ${e instanceof Error ? e.message : e}`)
    }
  }

  return (
    <div className="rounded-lg border border-line-1 bg-surface-2">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center gap-1.5 px-3 py-2 text-left"
      >
        {expanded ? (
          <ChevronDown className="w-3.5 h-3.5 text-ink-tertiary shrink-0" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-ink-tertiary shrink-0" />
        )}
        <Sparkles className="w-3.5 h-3.5 text-brand-500 shrink-0" />
        <span className="text-[11px] font-medium text-ink-primary shrink-0">L1 提取候选</span>
        <span className="text-[11px] text-ink-secondary truncate">
          {pending} 条待确认
          {items.length - pending > 0 ? ` · ${items.length - pending} 条已收录` : ''}
        </span>
      </button>

      {expanded && (
        <div className="px-2 pb-2 space-y-1">
          {items.length === 0 ? (
            <div className="px-2 py-3 text-center text-[11px] text-ink-tertiary">
              没有待确认的候选
            </div>
          ) : (
            items.map((item) => (
              <div
                key={item.key}
                className={cn(
                  'rounded-md border bg-paper-raised px-2.5 py-2',
                  item.adopted ? 'border-line-1 opacity-70' : 'border-line-1'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[12px] font-medium text-ink-primary truncate">
                        {item.name}
                      </span>
                      {item.adopted && (
                        <span className="text-[10px] px-1 py-0.5 rounded bg-surface-3 text-ink-tertiary shrink-0">
                          已收录
                        </span>
                      )}
                    </div>
                    {item.description && (
                      <p className="mt-0.5 text-[11px] text-ink-secondary line-clamp-2">
                        {item.description}
                      </p>
                    )}
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] text-ink-tertiary">
                      <span>{formatChapters(item.origin_chapters, chapters)}</span>
                      {metaLine(item) && <span className="truncate">{metaLine(item)}</span>}
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-6 px-2 text-[11px] gap-1 text-brand-500 hover:text-brand-600"
                      onClick={() => handleAdopt(item)}
                    >
                      <Check className="w-3 h-3" />
                      {item.adopted ? '补出处' : '采纳'}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-6 w-6 p-0 text-ink-tertiary hover:text-ink-secondary"
                      title="忽略这条候选"
                      onClick={() => handleIgnore(item)}
                    >
                      <X className="w-3 h-3" />
                    </Button>
                  </div>
                </div>
              </div>
            ))
          )}
          <div className="flex items-center justify-between px-1 pt-1">
            <span className="text-[10px] text-ink-tertiary">
              候选来自章节索引，采纳后才写进圣经
            </span>
            <Button size="sm" variant="ghost" className="h-6 px-2 text-[11px]" onClick={load}>
              刷新
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
