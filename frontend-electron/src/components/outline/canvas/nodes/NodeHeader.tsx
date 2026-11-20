/**
 * 视图层 · 节点卡的头部：折叠开关 + 身份 + 徽标位 + 动作位
 *
 * 这里**不认识**徽标与动作是什么：那两个位置由调用方填（本项目填「待批」那枚标记与
 * 「采纳 / 退回待批」那枚按钮）。组件只负责把它们摆在右边、不参与它们的判断。
 *
 * ⚠️ 身份这一格画的是 `id`。组件**不许**再找一个"标题"来代替它 ——
 * 有没有标题、标题取哪一格，全是调用方的事（`NodeCard` 头部记着这条理由）。
 */
import type { ReactNode } from 'react'

import { ChevronDown, ChevronRight } from 'lucide-react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface NodeHeaderProps {
  id: string
  /** 卡片名（调用方点名的 `nameKey` 那一格；空 = 头部显示 id）。 */
  title?: string
  collapsed: boolean
  provisional: boolean
  messages?: CanvasMessages
  /** 徽标位（调用方给的）。没给就什么都不画 —— 组件不许自己造一个"待批"。 */
  badge?: ReactNode
  /** 动作位（调用方给的）。只读不读由插槽自己判（`ctx.readOnly` 在它手里）。 */
  actions?: ReactNode
  onToggleCollapse: () => void
}

export function NodeHeader(props: NodeHeaderProps) {
  const { id, title, collapsed, provisional, messages, badge, actions, onToggleCollapse } = props
  return (
    <div className="oc-node-head">
      <button
        type="button"
        className="oc-node-toggle"
        onClick={onToggleCollapse}
        title={t(collapsed ? 'node.expandTitle' : 'node.collapseTitle', undefined, messages)}
      >
        {collapsed ? <ChevronRight className="oc-ic" /> : <ChevronDown className="oc-ic" />}
      </button>
      {title ? (
        <span className="oc-node-title" title={id}>{title}</span>
      ) : (
        <span className="oc-node-id">{id}</span>
      )}
      {badge}
      {provisional && (
        <span className="oc-node-provisional-note">
          {t('node.provisional', undefined, messages)}
        </span>
      )}
      {actions && <div className="oc-node-actions">{actions}</div>}
    </div>
  )
}
