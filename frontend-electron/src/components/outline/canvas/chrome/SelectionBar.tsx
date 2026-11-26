/**
 * 视图层 · 选中之后那一排小动作
 *
 * 单条：删 + 归到哪几条标签。多条：报数 + 排整齐（对齐 / 等距）+ 归标签 + 删 + 取消选择。
 * ⚠️ v3 没有"挪位置"了：叙事顺序由因果边决定，换序是边操作（不在这一排）。
 *
 * 「排整齐」只影响**画布上的坐标**（展示层投影），不改内容 —— 它就是"把这几张摆成一条线"，
 * 一批位置 = 一条撤销（与拖一张卡同一件事）。
 *
 * 「归到分组 / 归到线」是**标签操作**：分组与线不占排布，所以它们不能靠"拖进哪个框"来改
 * （框是成员算出来的包络，不是容器）。这里给的是正向入口 —— 选好卡片，点要归的那一条；
 * 反向入口（展开一条标签、从所有卡片里勾）住在 `LanePanel`，两个入口共用同一条命令。
 */
import {
  AlignCenterHorizontal,
  AlignCenterVertical,
  AlignEndHorizontal,
  AlignEndVertical,
  AlignHorizontalSpaceAround,
  AlignStartHorizontal,
  AlignStartVertical,
  AlignVerticalSpaceAround,
  Check,
  Plus,
  Trash2,
} from 'lucide-react'
import type { CSSProperties, ReactNode } from 'react'

import type { AlignMode, DistributeAxis } from '../engine/arrangeNodes.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasColumn } from '../types.ts'

/** 一排「归到哪几条标签」（本项目 = 分组一排 + 线一排）。名字与归属全由调用方映射好交进来。 */
export interface LaneAssignMenu {
  key: Exclude<CanvasColumn, 'event'>
  label: string
  createLabel: string
  options: Array<{ id: string; name: string; tone: number; in: boolean }>
  /** 点一下 = 把选中的那些卡**在这条标签上对齐**（全在里面就整体摘掉，否则补进去）。 */
  onToggle: (laneId: string) => void
  onCreate: () => void
}

interface SelectionBarProps {
  column: CanvasColumn
  count: number
  /** 多选里**全是事件**才给批量删。 */
  canDeleteMany: boolean
  /** 删掉这一批会连带删掉几条因果边（只有全是事件时才传）。 */
  deleteEdges?: number
  onDelete: () => void
  onClear: () => void
  /** 多选时「排整齐」那六枚（不传 = 那一组不画，只读与单条都属于这一档）。 */
  onAlign?: (mode: AlignMode) => void
  /** 等距那两枚（少于三张时没有"中间"可谈，调用方不传）。 */
  onDistribute?: (axis: DistributeAxis) => void
  /** 「归到分组 / 归到线」那两排（只读与"选中的不是事件"都该由调用方传空数组）。 */
  assign?: LaneAssignMenu[]
  readOnly: boolean
  messages?: CanvasMessages
}

const ALIGN_BUTTONS: Array<{
  mode: AlignMode
  key: Parameters<typeof t>[0]
  Icon: typeof AlignStartVertical
}> = [
  { mode: 'left', key: 'arrange.alignLeft', Icon: AlignStartVertical },
  { mode: 'centerX', key: 'arrange.alignCenterX', Icon: AlignCenterVertical },
  { mode: 'right', key: 'arrange.alignRight', Icon: AlignEndVertical },
  { mode: 'top', key: 'arrange.alignTop', Icon: AlignStartHorizontal },
  { mode: 'middleY', key: 'arrange.alignMiddleY', Icon: AlignCenterHorizontal },
  { mode: 'bottom', key: 'arrange.alignBottom', Icon: AlignEndHorizontal },
]

/** 那两排「归到…」：一排一个角色，点开就是已有的那几条标签 + 新建一条。 */
function AssignMenus({
  menus,
  count,
  messages,
}: {
  menus: LaneAssignMenu[]
  count: number
  messages?: CanvasMessages
}): ReactNode {
  if (!menus.length) return null
  return (
    <div className="oc-selection-group" onPointerDown={(event) => event.stopPropagation()}>
      {menus.map((menu) => (
        <details key={menu.key} className="oc-assign">
          <summary className="oc-btn">{menu.label}</summary>
          <div className="oc-assign-list">
            {!menu.options.length && (
              <p className="oc-assign-none">{t('selection.assignNone', undefined, messages)}</p>
            )}
            {menu.options.map((option) => (
              <button
                key={option.id}
                type="button"
                className="oc-assign-item"
                style={{ '--oc-tone': `var(--oc-tone-${option.tone})` } as CSSProperties}
                title={t('selection.assignTitle', { n: count, lane: option.name }, messages)}
                onClick={() => menu.onToggle(option.id)}
              >
                <i className="oc-lane-dot" />
                <span className="oc-assign-name">{option.name}</span>
                {option.in && <Check className="oc-ic-xs" />}
              </button>
            ))}
            <button type="button" className="oc-assign-item oc-assign-new" onClick={menu.onCreate}>
              <Plus className="oc-ic-xs" />
              {menu.createLabel}
            </button>
          </div>
        </details>
      ))}
    </div>
  )
}

export function SelectionBar(props: SelectionBarProps) {
  const {
    column,
    count,
    canDeleteMany,
    deleteEdges,
    onDelete,
    onClear,
    onAlign,
    onDistribute,
    assign,
    readOnly,
    messages,
  } = props
  if (readOnly) return null
  const menus = <AssignMenus menus={assign ?? []} count={count} messages={messages} />
  if (count > 1) {
    return (
      <div className="oc-selection">
        <span className="oc-selection-count">{t('selection.many', { n: count }, messages)}</span>
        {onAlign && (
          <div
            className="oc-selection-group"
            role="group"
            aria-label={t('selection.arrange', undefined, messages)}
          >
            {ALIGN_BUTTONS.map(({ mode, key, Icon }) => (
              <button
                key={mode}
                type="button"
                className="oc-btn oc-btn-icon"
                title={t(key, undefined, messages)}
                aria-label={t(key, undefined, messages)}
                onClick={() => onAlign(mode)}
              >
                <Icon className="oc-ic-sm" />
              </button>
            ))}
            {onDistribute && (
              <>
                <button
                  type="button"
                  className="oc-btn oc-btn-icon"
                  title={t('arrange.distributeX', undefined, messages)}
                  aria-label={t('arrange.distributeX', undefined, messages)}
                  onClick={() => onDistribute('x')}
                >
                  <AlignHorizontalSpaceAround className="oc-ic-sm" />
                </button>
                <button
                  type="button"
                  className="oc-btn oc-btn-icon"
                  title={t('arrange.distributeY', undefined, messages)}
                  aria-label={t('arrange.distributeY', undefined, messages)}
                  onClick={() => onDistribute('y')}
                >
                  <AlignVerticalSpaceAround className="oc-ic-sm" />
                </button>
              </>
            )}
          </div>
        )}
        {menus}
        {canDeleteMany && (
          <button
            type="button"
            className="oc-btn oc-btn-danger"
            onClick={onDelete}
            title={t('selection.deleteManyTitle', { n: count, edges: deleteEdges ?? 0 }, messages)}
          >
            <Trash2 className="oc-ic-sm" />
            {t('selection.deleteMany', { n: count }, messages)}
          </button>
        )}
        <button
          type="button"
          className="oc-btn"
          onClick={onClear}
          title={t('selection.clear', undefined, messages)}
        >
          {t('selection.clear', undefined, messages)}
        </button>
      </div>
    )
  }
  const deleteTitle =
    column === 'event'
      ? t('selection.deleteSequenceTitle', { edges: deleteEdges ?? 0 }, messages)
      : t('selection.deleteLaneTitle', undefined, messages)
  return (
    <div className="oc-selection">
      {menus}
      <button type="button" className="oc-btn oc-btn-danger" onClick={onDelete} title={deleteTitle}>
        <Trash2 className="oc-ic-sm" />
        {t('selection.delete', undefined, messages)}
      </button>
    </div>
  )
}
