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
 *   **头部那个标题也是同一只 `NodeField`**（`variant="title"`）：名字改在标题上，
 *   正文里不再摆一格「卡片名」—— 一格摆两处，作者不知道改哪一处才算数；
 * · 抽屉**不认识**九格是哪九格：格名与顺序全来自调用方那份 `CanvasColumnSpec`；
 * · 徽标 / 动作 / 状态三块仍是调用方的插槽（本项目 = 「待批」与「采纳」），这里只摆位置。
 */
import type { ReactNode } from 'react'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'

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
  /** 还没落到盘上那一条：头部得把这句话说到，不许用虚线演"已保存"（与卡上同一处判据）。 */
  provisional?: boolean
  /**
   * 逐条改稿那两枚。调用方给不出方向（到头了）就不给那一只 —— 那枚会**摆着但按不动**，
   * 因为"到边了"本身是一句要说给作者听的话，比按钮消失更稳。
   */
  onStepPrev?: () => void
  onStepNext?: () => void
  onClose: () => void
  onEditStart: (editing: boolean) => void
  onCellCommit: (key: string, text: string) => void
}

export function NodeDrawer(props: NodeDrawerProps) {
  const {
    node,
    column,
    readOnly,
    hit,
    messages,
    badge,
    actions,
    status,
    provisional,
    onStepPrev,
    onStepNext,
    onClose,
    onEditStart,
    onCellCommit,
  } = props

  // 卡片名只有一处可改：头部那个标题。正文里再摆一格同名格，作者就不知道改哪一处才算数。
  const nameCell = column.nameKey
    ? column.cells.find((cell) => cell.key === column.nameKey)
    : undefined
  const shown = (column.cells.length ? column.cells : [{ key: column.headline, label: '' }]).filter(
    (cell) => cell.key !== column.nameKey
  )
  // 命中落在哪一格由调用方给的那一个 key 决定：标题与正文格共用这一条判据（这里不另猜）。
  const hitOf = (key: string) =>
    hit && key === hit.cellKey ? (hit.current ? 'current' : 'other') : undefined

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
      {/* 头部两行，各说一件事：上面那行是"这是哪一条"（id / 徽标 / 动作 / 收起），
          下面那整行才是作者自己起的名字。原先四样挤在一行里，名字被夹在中间 ——
          进抽屉第一眼要确认的是"我在改哪一场"，那一行不许跟别的抢。 */}
      <header className="oc-drawer-head">
        <div className="oc-drawer-eyebrow">
          <span className="oc-drawer-id">{node.id}</span>
          {badge}
          {provisional && (
            <span className="oc-node-provisional-note">
              {t('node.provisional', undefined, messages)}
            </span>
          )}
          <span className="oc-drawer-actions">
            {actions}
            <button
              type="button"
              className="oc-btn oc-btn-icon"
              onClick={onClose}
              title={t('drawer.close', undefined, messages)}
            >
              <X className="oc-ic" />
            </button>
          </span>
        </div>
        {column.nameKey && (
          <NodeField
            // ⚠️ 键里必须带 `node.id`：`NodeField` 只在**挂载那一次**写初值（那是为了不打断
            // 正在敲的字）。抽屉在两张卡之间切换时若不重挂，这只 DOM 就还留着上一张的句子 ——
            // 现象是"点开 B 却显示 A 的内容"，而失焦那一下会把 A 的文字**提交进 B**（丢内容）。
            key={`${node.id}:${column.nameKey}`}
            cellKey={column.nameKey}
            label={nameCell?.label ?? ''}
            text={node.cells[column.nameKey] ?? ''}
            collapsed={false}
            readOnly={readOnly}
            variant="title"
            hit={hitOf(column.nameKey)}
            messages={messages}
            onEditStart={onEditStart}
            onCommit={onCellCommit}
          />
        )}
      </header>

      <div className="oc-drawer-body">
        {shown.map((cell) => (
          <NodeField
            key={`${node.id}:${cell.key}`}
            cellKey={cell.key}
            label={cell.label}
            text={node.cells[cell.key] ?? ''}
            collapsed={false}
            readOnly={readOnly}
            hit={hitOf(cell.key)}
            // 字数只在抽屉挂：这一处是作者逐格填的地方，"写了多少"是他自己要看的一读数
            showCount
            messages={messages}
            onEditStart={onEditStart}
            onCommit={onCellCommit}
          />
        ))}
      </div>

      {/* 底部那一排常驻：左边"写到盘上没有"，右边逐条改稿的两枚。
          ⚠️ 这两枚不许省成"关掉再回画布点下一张"：逐场往下改是这一屏最高频的动线，
          每一次都要收抽屉 → 回画布 → 找下一张 → 点开，四步里三步是白走的路。 */}
      {(status || onStepPrev || onStepNext) && (
        <div className="oc-drawer-foot">
          {/* 状态那一格包一层：它占剩下的宽度、**允许换行**。
              上一版这里是一条 `nowrap + ellipsis`，抽屉一窄，那句「这是 agent 建议的一条…」
              就被裁成半句话 —— 而那句是作者决定要不要采纳的唯一依据，裁了等于没了。 */}
          {status && <span className="oc-drawer-status">{status}</span>}
          {(onStepPrev || onStepNext) && (
            <span className="oc-drawer-step">
              <button
                type="button"
                className="oc-btn"
                onClick={onStepPrev}
                disabled={!onStepPrev}
                title={t('drawer.stepPrevTitle', { unit: column.unit }, messages)}
              >
                <ChevronLeft className="oc-ic-sm" />
                {t('drawer.stepPrev', { unit: column.unit }, messages)}
              </button>
              <button
                type="button"
                className="oc-btn"
                onClick={onStepNext}
                disabled={!onStepNext}
                title={t('drawer.stepNextTitle', { unit: column.unit }, messages)}
              >
                {t('drawer.stepNext', { unit: column.unit }, messages)}
                <ChevronRight className="oc-ic-sm" />
              </button>
            </span>
          )}
        </div>
      )}
    </aside>
  )
}
