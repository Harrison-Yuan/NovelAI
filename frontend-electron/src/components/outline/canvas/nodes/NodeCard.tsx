/**
 * 视图层 · 一个节点 = 存储里的那一条
 *
 * 这一只文件里**一个领域判断都没有**：格名、中文名、哪一格空着、收起时画哪一格，
 * 全部来自 props 里那份 `CanvasColumnSpec`；右上角那枚按钮是什么、底部那一行状态说什么话，
 * 全部来自调用方的插槽。视图层唯一的活是把数据画出来 + 把用户的意图原样递回 Store（铁律）。
 *
 * 两处形状要说清，它们是本口的判断、不是抄来的惯例：
 *
 * · **节点上没有"标题"这一格**。行的身份就是 `id` 那种短名；组件**不许**假设调用方给了
 *   一个叫 `title` 的东西 —— "双击改标题"在这里落成**直接编辑 `headline` 那一格的正文**，
 *   收起时显示的也是那一格的内容。它是调用方点名的那一格，不是组件新造的字段。
 * · **空着的格子照画**。滤掉它们，作者就看不出"这一行有五个格子、只填了两个"。
 */
import { useEffect } from 'react'
import type { PointerEvent as ReactPointerEvent, ReactNode } from 'react'

import type { CanvasColumnSpec, CanvasNodeData } from '../types.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasNodeSlotContext } from '../props.ts'
import { NodeField } from './NodeField.tsx'
import { NodeHeader } from './NodeHeader.tsx'

interface NodeCardProps {
  node: CanvasNodeData
  /** 中文名与顺序都来自调用方那份 schema（这里不许拼一份）。 */
  column: CanvasColumnSpec
  collapsed: boolean
  /** 这一行挂在哪几条横道上，换成**名字**之后的那一串（映射在调用方给的那份数据里）。 */
  laneNames: string[]
  selected: boolean
  /** 新建那条还没拿到回执 —— 画成虚线并说明"还没落到盘上"，不许演成已保存。 */
  provisional: boolean
  readOnly: boolean
  messages?: CanvasMessages
  /** 三个插槽：组件**不读** `payload`，整片交给它们（不传就什么都不画）。 */
  renderBadge?: (node: CanvasNodeData) => ReactNode
  renderActions?: (node: CanvasNodeData, ctx: CanvasNodeSlotContext) => ReactNode
  renderStatus?: (node: CanvasNodeData) => ReactNode
  /** 插槽里那句"那边已经改好了"的回写口（不发补丁、不进撤销栈）。 */
  onCommitPayload: (payload: Record<string, unknown>) => void
  onEditStart: (editing: boolean) => void
  onCellCommit: (key: string, text: string) => void
  onToggleCollapse: () => void
  onPointerDownCard: (event: ReactPointerEvent) => void
}

export function NodeCard(props: NodeCardProps) {
  const {
    node,
    column,
    collapsed,
    laneNames,
    selected,
    provisional,
    readOnly,
    messages,
    renderBadge,
    renderActions,
    renderStatus,
    onCommitPayload,
    onEditStart,
    onCellCommit,
    onToggleCollapse,
    onPointerDownCard,
  } = props

  // 调用方没声明任何格（一份空 schema 的读数）时也要能画出那一条：退回只画 headline 那一格、不挂牌照
  const shown = column.cells.length ? column.cells : [{ key: column.headline, label: '' }]

  // 卸载时把"正在打字"那面旗放下来：那一面旗在根组件手里，卡没了而旗还举着 ⇒ 画布不再响应拖拽
  useEffect(() => () => onEditStart(false), [onEditStart])

  const cls = ['oc-node']
  if (selected) cls.push('oc-node-selected')
  if (provisional) cls.push('oc-node-provisional')

  return (
    <div data-node={node.id} onPointerDown={onPointerDownCard} className={cls.join(' ')}>
      <NodeHeader
        id={node.id}
        collapsed={collapsed}
        provisional={provisional}
        messages={messages}
        badge={renderBadge?.(node)}
        actions={renderActions?.(node, { commit: (payload) => onCommitPayload(payload), readOnly })}
        onToggleCollapse={onToggleCollapse}
      />

      {laneNames.length > 0 && (
        <p className="oc-node-lanes" title={laneNames.join('、')}>
          {t('node.laneTag', { lanes: laneNames.join('、') }, messages)}
        </p>
      )}

      <div className="oc-node-body">
        {shown.map((cell) => {
          if (collapsed && cell.key !== column.headline) return null
          return (
            <NodeField
              key={cell.key}
              cellKey={cell.key}
              label={cell.label}
              text={node.cells[cell.key] ?? ''}
              collapsed={collapsed}
              readOnly={readOnly}
              messages={messages}
              onEditStart={onEditStart}
              onCommit={onCellCommit}
            />
          )
        })}
        {collapsed && shown.length > 1 && (
          <p className="oc-node-rest">{t('node.restCells', { n: shown.length - 1 }, messages)}</p>
        )}
      </div>

      {renderStatus && <div className="oc-node-foot">{renderStatus(node)}</div>}
    </div>
  )
}
