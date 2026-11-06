/**
 * 视图层 · 一个节点 = 存储里的那一条（**卡上是预览，编辑在右侧抽屉**）
 *
 * v3 之后这张卡有了标称尺寸（100% 缩放时 500×260）：它只负责"一眼看出这一场讲什么"，
 * 点一下就把右侧抽屉打开，九格在那儿改。于是卡上**没有可编辑的格子** ——
 * 留着 `contenteditable` 就会与"点一下打开抽屉"抢同一个手势（点进正文是放光标，
 * 点别处是开抽屉，作者永远猜不到自己这一下算哪种）。
 *
 * 这一只文件里**一个领域判断都没有**：格名、中文名、哪一格空着、收起时画哪一格，
 * 全部来自 props 里那份 `CanvasColumnSpec`；右上角那枚按钮是什么、底部那一行状态说什么话，
 * 全部来自调用方的插槽。视图层唯一的活是把数据画出来 + 把用户的意图原样递回 Store（铁律）。
 *
 * · **节点上没有"标题"这一格**。行的身份就是 `id` 那种短名；卡上最先画的正文是
 *   调用方点名的那一格（`headline`），不是组件新造的字段。
 * · **空着的格子照画**（画一个破折号）：滤掉它们，作者就看不出"这一行有九格、只填了两格"。
 */
import type { ReactNode } from 'react'
import { Plus, X } from 'lucide-react'

import type { CanvasColumnSpec, CanvasNodeData } from '../types.ts'
import type { PortSide } from '../engine/connectMath.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasNodeSlotContext } from '../props.ts'
import { NodeHeader } from './NodeHeader.tsx'

interface NodeCardProps {
  node: CanvasNodeData
  /** 中文名与顺序都来自调用方那份 schema（这里不许拼一份）。 */
  column: CanvasColumnSpec
  collapsed: boolean
  /** 这一行挂在哪几个分组上（id + 名字）。名字由调用方映射，组件不猜。 */
  lanes: Array<{ id: string; name: string }>
  /** 从某一个分组摘掉（只读时调用方不传 ⇒ 那枚 × 一个都不画）。 */
  onDetachLane?: (laneId: string) => void
  selected: boolean
  /** 新建那条还没拿到回执 —— 画成虚线并说明"还没落到盘上"，不许演成已保存。 */
  provisional: boolean
  readOnly: boolean
  /** 查找落在这张卡上的那一处（没有就什么都不加）：`current` = 作者此刻停在这一处。 */
  hit?: { cellKey: string; current: boolean }
  messages?: CanvasMessages
  /** 三个插槽：组件**不读** `payload`，整片交给它们（不传就什么都不画）。 */
  renderBadge?: (node: CanvasNodeData) => ReactNode
  renderActions?: (node: CanvasNodeData, ctx: CanvasNodeSlotContext) => ReactNode
  renderStatus?: (node: CanvasNodeData) => ReactNode
  /**
   * 卡片上那两枚**就近动作**。只读时调用方一枚都不给（`SelectionBar` 同一条理由：
   * 一排按不动的按钮比不放更糟）。两枚各自"不传就不画"。
   */
  onInsertAfter?: () => void
  onDelete?: () => void
  /** 插槽里那句"那边已经改好了"的回写口（不发补丁、不进撤销栈）。 */
  onCommitPayload: (payload: Record<string, unknown>) => void
  onToggleCollapse: () => void
  /**
   * 从卡片端口拖出连线。不传就没有端口（只读那一档就是"没有这条通路"，
   * 而不是画两个按不动的圆点）。
   */
  onStartConnect?: (side: PortSide, event: React.PointerEvent) => void
}

export function NodeCard(props: NodeCardProps) {
  const {
    node,
    column,
    collapsed,
    lanes,
    onDetachLane,
    selected,
    provisional,
    readOnly,
    hit,
    messages,
    renderBadge,
    renderActions,
    renderStatus,
    onInsertAfter,
    onDelete,
    onCommitPayload,
    onToggleCollapse,
    onStartConnect,
  } = props

  // 调用方没声明任何格（一份空 schema 的读数）时也要能画出那一条：退回只画 headline 那一格、不挂牌照
  const shown = column.cells.length ? column.cells : [{ key: column.headline, label: '' }]
  // 卡片名：调用方点名的那一格。空着就交给头部回落成 id（"没有名字" ≠ "没有这一条"）。
  const title = (column.nameKey ? (node.cells[column.nameKey] ?? '') : '').trim()

  const cls = ['oc-node']
  if (selected) cls.push('oc-node-selected')
  if (provisional) cls.push('oc-node-provisional')

  return (
    <div data-node={node.id} className={cls.join(' ')}>
      <NodeHeader
        id={node.id}
        title={title || undefined}
        collapsed={collapsed}
        provisional={provisional}
        messages={messages}
        badge={renderBadge?.(node)}
        actions={renderActions?.(node, { commit: (payload) => onCommitPayload(payload), readOnly })}
        onToggleCollapse={onToggleCollapse}
      />

      {/* 就近那两枚：作者指着哪一条，动作就在哪一条上。`onPointerDown` 那一句是**必须**的 ——
          不拦下这一笔，按下按钮的同时会起手一次拖拽，卡会跟着手跑。 */}
      {(onInsertAfter || onDelete) && (
        <div className="oc-node-tools" onPointerDown={(event) => event.stopPropagation()}>
          {onInsertAfter && (
            <button
              type="button"
              className="oc-btn oc-btn-icon"
              title={t('node.insertAfterTitle', { noun: column.noun }, messages)}
              onClick={onInsertAfter}
            >
              <Plus className="oc-ic" />
            </button>
          )}
          {onDelete && (
            <button
              type="button"
              className="oc-btn oc-btn-icon oc-btn-danger"
              title={t('node.deleteTitle', { noun: column.noun }, messages)}
              onClick={onDelete}
            >
              <X className="oc-ic" />
            </button>
          )}
        </div>
      )}

      {lanes.length > 0 && (
        <div
          className="oc-node-lanes"
          title={t('node.laneTag', { lanes: lanes.map((lane) => lane.name).join('、') }, messages)}
        >
          {lanes.map((lane) => (
            <span key={lane.id} className="oc-node-lane-chip">
              {lane.name}
              {onDetachLane && (
                <button
                  type="button"
                  className="oc-lane-x"
                  title={t('node.detachLaneTitle', { lane: lane.name }, messages)}
                  // 不拦下这一笔，按下 × 的同时会起手一次拖拽，卡跟着手跑
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={() => onDetachLane(lane.id)}
                >
                  <X className="oc-ic-xs" />
                </button>
              )}
            </span>
          ))}
        </div>
      )}

      <div className="oc-node-body">
        {shown.map((cell) => {
          if (collapsed && cell.key !== column.headline) return null
          // 卡片名已经画在头部了，正文里不再重复一遍（headline 与 nameKey 撞同一格时照画）
          if (cell.key === column.nameKey && cell.key !== column.headline) return null
          const text = node.cells[cell.key] ?? ''
          const isLead = cell.key === column.headline
          const hitCls =
            hit && cell.key === hit.cellKey
              ? hit.current
                ? ' oc-cell-hit-current'
                : ' oc-cell-hit'
              : ''
          return (
            <p key={cell.key} className={isLead ? 'oc-cell oc-cell-lead' : 'oc-cell'}>
              {!isLead && cell.label && <span className="oc-cell-label">{cell.label}：</span>}
              <span
                className={
                  ['oc-cell-preview', text ? '' : 'oc-cell-blank'].filter(Boolean).join(' ') +
                  hitCls
                }
              >
                {text || '—'}
              </span>
            </p>
          )
        })}
        {collapsed && shown.length > 1 && (
          <p className="oc-node-rest">{t('node.restCells', { n: shown.length - 1 }, messages)}</p>
        )}
        {!collapsed && (
          <p className="oc-node-open-hint">{t('node.openHint', undefined, messages)}</p>
        )}
      </div>

      {renderStatus && <div className="oc-node-foot">{renderStatus(node)}</div>}

      {/* 两个端口：左 = 接到这一张，右 = 从这一张拖出。它们只是**按钮**，
          真正的判定（自连/重复/成环/主线唯一）在 `useConnectSession` 里。 */}
      {onStartConnect && (
        <>
          <button
            type="button"
            className="oc-port oc-port-in"
            title={t('port.inTitle', undefined, messages)}
            onPointerDown={(event) => onStartConnect('in', event)}
          />
          <button
            type="button"
            className="oc-port oc-port-out"
            title={t('port.outTitle', undefined, messages)}
            onPointerDown={(event) => onStartConnect('out', event)}
          />
        </>
      )}
    </div>
  )
}
