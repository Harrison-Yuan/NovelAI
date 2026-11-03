/**
 * 视图层 · 一个节点 = 盘上的那一条
 *
 * 这一只文件里**一个判断都没有**：格名、中文名、哪一格空着、采纳态说什么话，
 * 全部来自 Store 里的读数与 `lib/entryAdoption` 那个产地。视图层唯一的活是
 * 把数据画出来 + 把用户的意图原样递回 Store（铁律）。
 *
 * 三处形状要说清，它们是本口的判断、不是抄来的惯例：
 *
 * · **节点上没有"标题"这一格**。事件的身份就是 `ev_003` 这种短名 —— 本体那天刻意不给它
 *   `title`：条目身份顺位是 `name → title → id`，给了标题等于把身份改成标题，
 *   而他书里「清场夜」「坠舰」真被用过两次以上（N46 在章侧刚治过同一形状）。
 *   所以"双击改标题"在这里落成**直接编辑那一格的正文**，收起时显示的也是 `happen` 的内容
 *   （它是唯一必填的那一格），不是一个新字段。
 * · **空着的格子照画，写"还没填"**。滤掉它们，作者就看不出"这一行有五个格子、只填了两个"。
 * · **一次失焦 = 一条命令**。每敲一个字就往撤销栈塞一条，⌘Z 会先退回到三个标点之前 ——
 *   那 useless 到没人会用（作者要的"撤销重做是编辑器体验的灵魂"必须是能用的灵魂）。
 */
import { useEffect, useRef } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'

import { AdoptionFlipButton, AdoptionStateLine } from '@/components/bible/AdoptionMark'
import { adoptionBadge, isPendingAdoption, type EntryAdoption } from '@/lib/entryAdoption'
import { cn } from '@/lib/utils'

import type { CanvasNode as NodeDatum } from './outlineCanvas.types'
import { readEditable } from './editableText'

interface CellLabel {
  key: string
  label: string
}

interface CanvasNodeProps {
  node: NodeDatum
  /** 中文名与顺序都来自后端那份 `cell_labels`（这里不许拼一份）。 */
  labels: CellLabel[]
  /** 收起时只画这一格（`happen` / `name`）—— 由调用方按 kind 决定，节点自己不猜。 */
  headlineKey: string
  collapsed: boolean
  /** 这条事件落在哪几卷的**名字**（映射在调用方做：`in_volumes` 里是卷 id，不是可读名）。 */
  volumeNames: string[]
  selected: boolean
  /** 新建那条还没拿到后端回执 —— 画成虚线并说明"还没落到盘上"，不许演成已保存。 */
  provisional: boolean
  /** 第 29 格那一枚按钮（措辞与判断都在 `lib/entryAdoption`，这里只接线）。 */
  applyAdoption: (next: EntryAdoption) => void
  onEditStart: (editing: boolean) => void
  onCellCommit: (key: string, text: string) => void
  onToggleCollapse: () => void
  onPointerDownCard: (event: React.PointerEvent) => void
}

export function CanvasNodeCard(props: CanvasNodeProps) {
  const {
    node,
    labels,
    headlineKey,
    collapsed,
    volumeNames,
    selected,
    provisional,
    applyAdoption,
    onEditStart,
    onCellCommit,
    onToggleCollapse,
    onPointerDownCard,
  } = props

  // 焦点在卡里时，Store 的重新读数**不许**覆盖作者正在敲的那一格。
  // 所以每格只在挂载时写一次初值（`seeded`），之后这个 DOM 就是那一格的显示真相。
  const seeded = useRef<Set<string>>(new Set())

  useEffect(() => () => onEditStart(false), [onEditStart])

  const badge = adoptionBadge(node.adoption)
  const shown = labels.length ? labels : [{ key: headlineKey, label: '' }]

  return (
    <div
      data-node={node.id}
      onPointerDown={onPointerDownCard}
      className={cn(
        'rounded-lg border bg-white dark:bg-[#1c1c1e] shadow-sm',
        selected ? 'border-accent ring-1 ring-accent/30' : 'border-line-1 dark:border-slate-700',
        provisional && 'border-dashed opacity-80'
      )}
    >
      <div className="flex items-center gap-1.5 px-2 pt-1.5">
        <button
          type="button"
          onClick={onToggleCollapse}
          className="shrink-0 text-ink-tertiary hover:text-ink-primary"
          title={collapsed ? '展开这一条' : '收起这一条'}
        >
          {collapsed ? (
            <ChevronRight className="w-3.5 h-3.5" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5" />
          )}
        </button>
        <span className="shrink-0 text-[11px] font-medium text-ink-tertiary">{node.id}</span>
        {badge && (
          <span className="shrink-0 rounded-md bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-warning">
            {badge}
          </span>
        )}
        {isPendingAdoption(node.adoption) && (
          <span className="sr-only">这一条还没被作者采纳，agent 读不到它</span>
        )}
        {provisional && (
          <span className="shrink-0 text-[10px] text-ink-tertiary">还没落到盘上</span>
        )}
        <div className="ml-auto shrink-0">
          <AdoptionFlipButton
            grid="outline"
            entryId={node.id}
            adoption={node.adoption}
            onFlipped={(next) => applyAdoption(next)}
          />
        </div>
      </div>

      {volumeNames.length > 0 && (
        <p
          className="truncate px-2 pt-0.5 text-[10px] text-ink-tertiary"
          title={volumeNames.join('、')}
        >
          落在 {volumeNames.join('、')}
        </p>
      )}

      <div className="space-y-1 px-2 pb-2 pt-1">
        {shown.map((cell) => {
          const text = node.cells[cell.key] ?? ''
          if (collapsed && cell.key !== headlineKey) return null
          return (
            <p key={cell.key} className="text-[11px] leading-relaxed" title={cell.key}>
              {cell.label && <span className="text-ink-tertiary">{cell.label}：</span>}
              <span
                contentEditable
                suppressContentEditableWarning
                className={cn(
                  '-mx-1 inline-block w-full rounded px-1 outline-none',
                  'hover:bg-ink-tertiary/5 focus:bg-accent/5',
                  text ? 'text-ink-secondary' : 'italic text-ink-tertiary'
                )}
                ref={(el) => {
                  if (!el) return
                  if (!seeded.current.has(cell.key)) {
                    seeded.current.add(cell.key)
                    el.innerText = text
                  }
                }}
                onFocus={() => onEditStart(true)}
                onBlur={(event) => {
                  onEditStart(false)
                  const next = readEditable(event.currentTarget)
                  if (next !== text) {
                    onCellCommit(cell.key, next)
                  } else {
                    // 没改动也要把浏览器补出来的空行抹掉，否则下一次重绘会多一个换行
                    event.currentTarget.innerText = text
                  }
                }}
              />
              {!text && !collapsed && <span className="sr-only">这一格还空着</span>}
            </p>
          )
        })}
        {collapsed && shown.length > 1 && (
          <p className="text-[10px] text-ink-tertiary">还有 {shown.length - 1} 格（点开看）</p>
        )}
      </div>

      <div className="px-2 pb-1.5 text-[10px]">
        <AdoptionStateLine adoption={node.adoption} />
      </div>
    </div>
  )
}
