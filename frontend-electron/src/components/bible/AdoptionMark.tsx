/**
 * 作者在界面上对一条条目定夺的几枚零件：采纳态那一族、待采纳改法那一族（v1.28）
 *
 * 判断与措辞一律走 `lib/entryAdoption`（本仓立场：组件里重述一遍就有两套字，
 * 加一档说法时迟早有一处漏）。这里只放形状：谁在什么条件下出现、点了之后做什么。
 *
 * 两族零件共用同一条纪律：
 * · 写侧动作各走各的端点（`bibleAdoptionApi.set` / `resolveProposal`），一次一条；
 * · 成功后把**回执**写回本地那一条（不重拉整张列表——改的就是眼前这一格）。
 *   失败不写：`client.ts` 的拦截器已经按状态码 toast 过后端原文（陈旧副本 409 那句是
 *   "先刷新"，改法那扇门的 409 是"现在没有待采纳的改法"），本地状态跟着后端走才不会出现
 *   作者屏幕上自己批了自己的条目、或按掉一枚其实早已失效的按钮。
 * · 名字不许混：「采纳 / 退回待批」翻采纳态，「采纳这一改法 / 丢弃这一改法」翻条目内容。
 *   两枚按钮共用「采纳」两个字，作者就分不清自己批的是哪一样（作者定名「不要有歧义」）。
 */

import { useState } from 'react'
import { Check, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { toast } from '@/stores/toast.store'
import { bibleAdoptionApi } from '@/api/bible-adoption.api'
import {
  PROPOSAL_ACCEPT_LABEL,
  PROPOSAL_DISCARD_LABEL,
  adoptionAction,
  adoptionActionLabel,
  adoptionBadge,
  adoptionBlocked,
  adoptionDoneMessage,
  adoptionNext,
  adoptionNotice,
  adoptionStateSentence,
  isPendingAdoption,
  pendingProposal,
  proposalBadge,
  proposalCellText,
  proposalDoneMessage,
  proposalNotice,
  proposalSentence,
  type BibleGrid,
  type EntryAdoption,
  type ProposalSlot,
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

// ═══════════════ 待采纳的改法（v1.28）那两枚零件 ═══════════════

interface ProposalProps {
  grid: BibleGrid
  entryId: string
  proposal: ProposalSlot
  /** 以后端回执为准把本地这一格清掉（采纳与丢弃之后都是 `null`）；不重拉整张列表。 */
  onResolved: () => void
}

function useResolveProposal({ grid, entryId, onResolved }: ProposalProps) {
  const [busy, setBusy] = useState(false)

  const resolve = async (accept: boolean) => {
    if (busy) return
    setBusy(true)
    try {
      await bibleAdoptionApi.resolveProposal(grid, entryId, accept)
      onResolved()
      toast.success(proposalDoneMessage(accept, grid))
    } catch (error) {
      // 409（"现在没有待采纳的改法"）等原文由 `client.ts` 的拦截器 toast；
      // 这里不吞掉也不改口 —— 作者点了没成功时看到的那句必须是后端说的哪一句。
      console.error('处置改法失败:', error)
    } finally {
      setBusy(false)
    }
  }

  return { busy, resolve }
}

/**
 * 列表行上那一枚「待采纳改法」。
 *
 * ⚠️ 这里**只画徽标、不给按钮**：行上放不下"改的是哪一格、改成什么"，
 * 而一句作者看不懂的"采纳"是最坏的一种按钮 —— 他会为了一口清干净而乱点。
 * 定夺的动作住在详情里那一块（`ProposalDecision`），悬停这句话会把范围说清。
 */
export function ProposalRowBadge({ grid, proposal }: { grid: BibleGrid; proposal: ProposalSlot }) {
  const badge = proposalBadge(proposal)
  if (!badge) return null

  return (
    <span
      title={proposalNotice(proposal, grid)}
      className="text-[10px] px-1.5 py-0.5 rounded-md font-medium bg-brand-500/10 text-brand-500 shrink-0"
    >
      {badge}
    </span>
  )
}

/**
 * 详情里那一块：改哪几格、改成什么、为什么，然后才是两枚按钮。
 *
 * 顺序是刻意的 —— 作者要在点头之前读完这三样。把按钮放在第一行就成了"先按再说"。
 */
export function ProposalDecision(props: ProposalProps) {
  const { grid, proposal } = props
  const found = pendingProposal(proposal)
  const { busy, resolve } = useResolveProposal(props)
  if (!found) return null

  return (
    <div className="rounded-md border border-brand-500/25 bg-brand-500/5 px-3 py-2 space-y-1.5">
      <div className="text-[11px] text-ink-secondary">{proposalSentence(proposal, grid)}</div>
      <ul className="space-y-1">
        {found.cells.map((cell) => (
          <li key={cell.key} className="text-[11px] leading-relaxed">
            <span className="text-ink-tertiary">{cell.label}：</span>
            <span className="text-ink-primary">{proposalCellText(cell)}</span>
          </li>
        ))}
      </ul>
      {found.note && <div className="text-[11px] text-ink-tertiary">它的理由：{found.note}</div>}
      <div className="text-[11px] text-ink-tertiary">{proposalNotice(proposal, grid)}</div>
      <div className="flex items-center gap-2 pt-0.5">
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          className="h-6 px-2 text-[11px] gap-1 text-brand-500 hover:text-brand-600"
          onClick={() => void resolve(true)}
        >
          <Check className="w-3 h-3" />
          {PROPOSAL_ACCEPT_LABEL}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          className="h-6 px-2 text-[11px] gap-1 text-ink-tertiary hover:text-ink-secondary"
          onClick={() => void resolve(false)}
        >
          <RotateCcw className="w-3 h-3" />
          {PROPOSAL_DISCARD_LABEL}
        </Button>
      </div>
    </div>
  )
}
