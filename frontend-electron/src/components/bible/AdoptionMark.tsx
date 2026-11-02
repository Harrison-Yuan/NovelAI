/**
 * 采纳态在界面上的两枚零件：列表行那一枚、详情头部那一枚
 *
 * 判断与措辞一律走 `lib/entryAdoption`（本仓立场：组件里重述一遍就有两套字，
 * 加一档说法时迟早有一处漏）。这里只放形状：谁在什么条件下出现、点了之后做什么。
 *
 * 两枚零件共用同一个写侧动作 `bibleAdoptionApi.set`：一次一条，成功后把**回执**写回
 * 本地那一格（不重拉整张列表——改的就是眼前这一条的一个字段）。失败不写：
 * `client.ts` 的拦截器已经按状态码 toast 过后端原文（陈旧副本 409 那句是"先刷新"），
 * 本地状态跟着后端走才不会出现在作者屏幕上自己批了自己的条目。
 */

import { useState } from 'react'
import { Check, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { toast } from '@/stores/toast.store'
import { bibleAdoptionApi } from '@/api/bible-adoption.api'
import {
  adoptionAction,
  adoptionActionLabel,
  adoptionBadge,
  adoptionBlocked,
  adoptionDoneMessage,
  adoptionNext,
  adoptionNotice,
  adoptionStateSentence,
  isPendingAdoption,
  type BibleGrid,
  type EntryAdoption,
} from '@/lib/entryAdoption'
import { cn } from '@/lib/utils'

interface AdoptionProps {
  grid: BibleGrid
  entryId: string
  adoption: EntryAdoption
  /** 以回执为准回写本地那一条（面板自己的 setState） */
  onFlipped: (next: EntryAdoption) => void
}

/**
 * 两枚零件共用的那一次点击。
 *
 * `busy` 不是防抖摆设：连着点两下会把同一格翻两次（pending→approved→pending），
 * 作者看到的效果是"点了一下没反应"，而那两条请求在后端都会各自落一次盘。
 */
function useFlip({ grid, entryId, adoption, onFlipped }: AdoptionProps) {
  const [busy, setBusy] = useState(false)

  const flip = async () => {
    if (busy) return
    const next = adoptionNext(adoption)
    setBusy(true)
    try {
      await bibleAdoptionApi.set(grid, entryId, next)
      onFlipped(next)
      toast.success(adoptionDoneMessage(next, grid))
    } catch (error) {
      console.error('打标失败:', error)
    } finally {
      setBusy(false)
    }
  }

  return { busy, flip }
}

/**
 * 列表行尾：待批的那条给「待批」徽标 + 一枚「采纳」。
 * 已采纳与没记过的**什么都不画**——让"有标记"保持是异常，作者的扫一眼才有意义。
 */
export function AdoptionRowMark(props: AdoptionProps) {
  const { adoption } = props
  const badge = adoptionBadge(adoption)
  const { busy, flip } = useFlip(props)
  if (!badge) return null

  return (
    <div className="flex items-center gap-1.5 shrink-0">
      <span
        title={adoptionNotice(adoption, props.grid)}
        className="text-[10px] px-1.5 py-0.5 rounded-md font-medium bg-warning/10 text-warning"
      >
        {badge}
      </span>
      <Button
        size="sm"
        variant="ghost"
        disabled={busy}
        title={adoptionNotice(adoption, props.grid)}
        className="h-6 px-2 text-[11px] gap-1 text-brand-500 hover:text-brand-600 shrink-0"
        onClick={(e) => {
          e.stopPropagation()
          void flip()
        }}
      >
        <Check className="w-3 h-3" />
        采纳
      </Button>
    </div>
  )
}

/**
 * 详情头部那枚按钮：待批的给「采纳」，其余给「退回待批」（误点的退路）。
 *
 * 与列表行那枚分开两个零件，是因为右边的栏位窄：头部只放按钮，
 * "现在是什么状态"那句话落在详情正文里（`AdoptionStateLine`）。
 */
export function AdoptionFlipButton(props: AdoptionProps) {
  const { adoption, grid } = props
  const { busy, flip } = useFlip(props)

  return (
    <Button
      size="sm"
      variant="ghost"
      disabled={busy || adoptionBlocked(adoption)}
      title={adoptionNotice(adoption, grid)}
      className={cn(
        'h-7 px-2 text-[11px] gap-1 shrink-0',
        isPendingAdoption(adoption)
          ? 'text-brand-500 hover:text-brand-600'
          : 'text-ink-tertiary hover:text-ink-secondary'
      )}
      onClick={() => void flip()}
    >
      {adoptionAction(adoption) === 'approve' ? (
        <Check className="w-3.5 h-3.5" />
      ) : (
        <RotateCcw className="w-3.5 h-3.5" />
      )}
      {adoptionActionLabel(adoption)}
    </Button>
  )
}

/** 详情正文里那句状态（三态三句话；读不到那一格时也要说出来，不许装作"没记过"）。 */
export function AdoptionStateLine({ adoption }: { adoption: EntryAdoption }) {
  return (
    <span className={isPendingAdoption(adoption) ? 'text-warning' : 'text-ink-tertiary'}>
      {adoptionStateSentence(adoption)}
    </span>
  )
}
