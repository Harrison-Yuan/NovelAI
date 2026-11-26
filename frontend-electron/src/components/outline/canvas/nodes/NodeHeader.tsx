/**
 * 视图层 · 节点卡的头部：折叠开关 + 名称 + 徽标位 + 动作位
 *
 * 这里**不认识**徽标与动作是什么：那两个位置由调用方填（本项目填「待批」那枚标记与
 * 「采纳 / 退回待批」那枚按钮）。组件只负责把它们摆在右边、不参与它们的判断。
 *
 * ⚠️ 身份这一格画的是 `title`（调用方点名的 `nameKey` 那一格）。
 * **内部 id 绝不上屏**：`ev_003` 这种号只有代码用，作者拿它做不了任何事，
 * 还会把"这一场讲什么"挤掉。名称为空时给一句占位，并说明去哪儿起名。
 */
import type { ReactNode } from 'react'

import { ChevronDown, ChevronRight } from 'lucide-react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface NodeHeaderProps {
  /** 卡片名（调用方点名的 `nameKey` 那一格；空 = 显示"未命名"占位，不回落到 id）。 */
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
  const { title, collapsed, provisional, messages, badge, actions, onToggleCollapse } = props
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
        <span className="oc-node-title" title={title}>
          {title}
        </span>
      ) : (
        <span className="oc-node-untitled" title={t('node.untitledTitle', undefined, messages)}>
          {t('node.untitled', undefined, messages)}
        </span>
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
