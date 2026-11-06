/**
 * 视图层 · 右侧编辑抽屉（**卡上只预览，九格在这儿改**）
 *
 * 为什么要有它：卡被定成 500×260 的标称尺寸之后，九格内容装不下 —— 硬塞只能靠
 * 越挤越小的字，而"写大纲"正需要看清每一格写的是什么。于是分工：
 * 卡上给一眼能读的预览，**点一下开抽屉**，所有格在抽屉里逐条改。
 *
 * 三条与组件边界有关的做法：
 * · 抽屉里用的还是 `NodeField`（一格 = 一条命令，失焦提交；`data-cell` 是跳转与聚焦的钩子），
 *   不另写一套输入框 —— 两套输入就会有两套"什么时候落盘"的规矩；
 * · 抽屉**不认识**九格是哪九格：格名与顺序全来自调用方那份 `CanvasColumnSpec`；
 * · 徽标 / 动作 / 状态三块仍是调用方的插槽（本项目 = 「待批」与「采纳」），这里只摆位置。
 */
import type { ReactNode } from 'react'
import { X } from 'lucide-react'

import type { CanvasColumnSpec, CanvasNodeData } from '../types.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import { NodeField } from './NodeField.tsx'

interface NodeDrawerProps {
  node: CanvasNodeData
  column: CanvasColumnSpec
  readOnly: boolean
  hit?: { cellKey: string; current: boolean }
  messages?: CanvasMessages
  badge?: ReactNode
  actions?: ReactNode
  status?: ReactNode
  onClose: () => void
  onEditStart: (editing: boolean) => void
  onCellCommit: (key: string, text: string) => void
}

export function NodeDrawer(props: NodeDrawerProps) {
  const { node, column, readOnly, hit, messages, badge, actions, status, onClose, onEditStart, onCellCommit } = props

  const shown = column.cells.length ? column.cells : [{ key: column.headline, label: '' }]

  return (
    <aside
      className="oc-drawer"
      data-node={node.id}
      aria-label={t('drawer.aria', undefined, messages)}
      // 抽屉里的每一笔都归抽屉：不拦下就会同时起手一次画布拖拽 / 弹一次右键新建菜单。
      onPointerDown={(event) => event.stopPropagation()}
      onContextMenu={(event) => event.stopPropagation()}
      // 滚轮读长文是作者的事，不许它顺手缩放整张画布。
      onWheel={(event) => event.stopPropagation()}
    >
      <header className="oc-drawer-head">
        <span className="oc-drawer-id">{node.id}</span>
        {badge}
        <span className="oc-drawer-actions">{actions}</span>
        <button
          type="button"
          className="oc-btn oc-btn-icon"
          onClick={onClose}
          title={t('drawer.close', undefined, messages)}
        >
          <X className="oc-ic" />
        </button>
      </header>

      <div className="oc-drawer-body">
        {shown.map((cell) => (
          <NodeField
            key={cell.key}
            cellKey={cell.key}
            label={cell.label}
            text={node.cells[cell.key] ?? ''}
            collapsed={false}
            readOnly={readOnly}
            hit={hit && cell.key === hit.cellKey ? (hit.current ? 'current' : 'other') : undefined}
            messages={messages}
            onEditStart={onEditStart}
            onCommit={onCellCommit}
          />
        ))}
      </div>

      {status && <div className="oc-drawer-foot">{status}</div>}
    </aside>
  )
}
