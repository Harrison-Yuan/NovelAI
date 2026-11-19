/**
 * 视图层 · 分组与线那一栏（**从所有卡片里挑成员**的反向入口）
 *
 * 为什么要有它：包络与弧线只能回答"这几张卡是一伙的"，回答不了"这条标签该挂上谁"。
 * 归组是**逐条核对**的活 —— 展开一条标签、把属于它的卡片一个个勾上，
 * 比"拖一张卡到框里"准（拖拽会把相邻框里那张误勾上，而误勾在大纲里就是错的因果归属）。
 *
 * 三条与组件边界有关的做法：
 * · 它**不认识**"分组""线"是什么本体：哪一列叫什么、有哪几格、名字是哪一格，
 *   全来自调用方那份 `CanvasColumnSpec`（`column` 只是组件内部那两个角色名）；
 * · 格子的编辑还是 `NodeField`：落盘时机全场只有一套；
 * · 勾选卡片只递"这一张要不要归进去"这一个意图，改哪一列、发什么补丁，是 Store 与命令的事。
 */
import { ChevronDown, ChevronRight, Pin, PinOff, Plus, Trash2, X } from 'lucide-react'

import type { CanvasColumnSpec, CanvasNodeData } from '../types.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import { laneToneVars } from '../engine/laneMath.ts'
import { NodeField } from '../nodes/NodeField.tsx'

/** 一列标签（本项目 = 分组 / 线）。 */
export interface LanePanelSection {
  column: 'group' | 'thread'
  spec: CanvasColumnSpec
  rows: CanvasNodeData[]
}

interface LanePanelProps {
  sections: LanePanelSection[]
  /** 可以勾进去的那些卡片（id + 头部那一眼名字）。清单顺序 = 画布给的顺序。 */
  cards: Array<{ id: string; label: string }>
  /** 每条标签此刻挂着哪些卡片：`标签 id → 卡片 id[]`。 */
  members: Record<string, string[]>
  /** 展开着挑成员的那一条（`null` = 都收着）。 */
  expandedId: string | null
  /** 刚新建的那一条 —— 光标直接放进它的名字格里（建了却看不见 = 等于没建）。 */
  focusId: string | null
  /** 指针停在哪一条上（与画布那两层共用同一个状态：悬停即聚焦成员）。 */
  hoverId: string | null
  /**
   * 被**钉住**的那一条（= 它此刻在选区里）：作者松手鼠标、点别的卡之前，聚焦一直有效。
   * 与画布那两层是同一个状态，栏里只是把它显示出来 + 给一枚能按的按钮（键盘也要够得着）。
   */
  pinnedId: string | null
  /**
   * 还没落到盘上的那几条（刚新建、回执未到）。
   * ⚠️ 它们**不许被勾成成员**：这时它们的号还是个临时号，写进事件身上就是往盘上交一个
   * 没人认得的引用（与撤销栈那条"刚新建的还没等到回执"同一个道理）。看得见、能改名，
   * 但勾要等它落定。
   */
  unsettled: string[]
  /**
   * 还**一条都没挂**的卡片有几场。判据是"一条都没挂"而不是"没挂某一条"：
   * 归属是 0/1/N 个标签，归了两组的场戏不算待归组。
   */
  unassigned: number
  /** 那一档开着没有（与工具条那枚是同一个状态，两处都能点）。 */
  unassignedOnly: boolean
  onToggleUnassigned: () => void
  readOnly: boolean
  messages?: CanvasMessages
  onClose: () => void
  onExpand: (id: string | null) => void
  onCreate: (column: 'group' | 'thread') => void
  onDelete: (id: string) => void
  onCommitCell: (column: 'group' | 'thread', id: string, key: string, text: string) => void
  onToggleCard: (column: 'group' | 'thread', laneId: string, cardId: string, on: boolean) => void
  onHover: (id: string | null) => void
  /** 钉住 / 松开某一条（点名字那一行也是这件事，按钮是给键盘与"我就是要点它"用的）。 */
  onPin: (id: string) => void
  onEditStart: (editing: boolean) => void
}

export function LanePanel(props: LanePanelProps) {
  const {
    sections,
    cards,
    members,
    expandedId,
    focusId,
    hoverId,
    pinnedId,
    unsettled,
    unassigned,
    unassignedOnly,
    onToggleUnassigned,
    readOnly,
    messages,
    onClose,
    onExpand,
    onCreate,
    onDelete,
    onCommitCell,
    onToggleCard,
    onHover,
    onPin,
    onEditStart,
  } = props

  const total = sections.reduce((sum, section) => sum + section.rows.length, 0)

  return (
    <aside
      className="oc-lanes"
      aria-label={t('lanes.title', undefined, messages)}
      // 与抽屉同理：这一栏里的每一笔都归这一栏，不许顺手平移整张画布。
      onPointerDown={(event) => event.stopPropagation()}
      onContextMenu={(event) => event.stopPropagation()}
      onWheel={(event) => event.stopPropagation()}
    >
      <header className="oc-lanes-head">
        <span className="oc-lanes-title">{t('lanes.title', undefined, messages)}</span>
        <span className="oc-lanes-count">{total}</span>
        <button
          type="button"
          className="oc-btn oc-btn-icon"
          onClick={onClose}
          title={t('drawer.close', undefined, messages)}
        >
          <X className="oc-ic" />
        </button>
      </header>

      {/* 钉住时说得出为什么别的卡淡着 —— 少这一句，那片淡就容易被读成"它们不见了"。
          单独一行而不是挤在标题里：那行只有 268px，还要留给关闭按钮。 */}
      {pinnedId && <p className="oc-lanes-pinned">{t('lane.pinnedHint', undefined, messages)}</p>}

      {!total && <p className="oc-lanes-empty">{t('lanes.empty', undefined, messages)}</p>}

      {sections.map((section) => {
        const nameKey = section.spec.nameKey ?? section.spec.headline
        // 空着时那句占位话还是取自那份 schema 的中文名（这里不另拼一个词）。
        const nameLabel = section.spec.cells.find((cell) => cell.key === nameKey)?.label ?? ''
        return (
          <section key={section.column} className="oc-lanes-group">
            {section.rows.map((row) => {
              const list = members[row.id] ?? []
              const expanded = expandedId === row.id
              const settled = !unsettled.includes(row.id)
              return (
                <div
                  key={row.id}
                  className={
                    'oc-lane-row' +
                    (hoverId === row.id ? ' oc-lane-row-hot' : '') +
                    (pinnedId === row.id ? ' oc-lane-row-pinned' : '') +
                    // 一条都没挂的标签：点名它（画布上没有框、栏里也该看出来 —— 否则它就是个哑元素，
                    // 作者只会以为是这条分组"没生效"，而真相是还没给它挑成员）
                    (!list.length ? ' oc-lane-row-empty' : '')
                  }
                  style={laneToneVars(row.id) as React.CSSProperties}
                  title={row.id}
                  onPointerEnter={() => onHover(row.id)}
                  onPointerLeave={() => onHover(null)}
                >
                  <button
                    type="button"
                    className="oc-lane-fold"
                    onClick={() => onExpand(expanded ? null : row.id)}
                    title={t(
                      expanded ? 'lanes.hideMembers' : 'lanes.showMembers',
                      undefined,
                      messages
                    )}
                    aria-expanded={expanded}
                  >
                    {expanded ? (
                      <ChevronDown className="oc-ic" />
                    ) : (
                      <ChevronRight className="oc-ic" />
                    )}
                  </button>

                  <NodeField
                    cellKey={nameKey}
                    label={nameLabel}
                    text={row.cells[nameKey] ?? ''}
                    collapsed={!expanded}
                    readOnly={readOnly}
                    variant="title"
                    focused={focusId === row.id}
                    messages={messages}
                    onEditStart={onEditStart}
                    onCommit={(key, text) => onCommitCell(section.column, row.id, key, text)}
                  />
                  <span
                    className="oc-lane-row-count"
                    title={t(
                      list.length ? 'lane.memberCount' : 'lane.emptyGroup',
                      { n: list.length },
                      messages
                    )}
                  >
                    {list.length}
                  </span>
                  {/* 钉住 = 选中它：松手鼠标之后仍然只看这一条。按钮是给键盘与“我就是要点它”的那条路
                      （画布上点名字那一小块做的是同一件事，但那一小块不好 Tab 到）。 */}
                  <button
                    type="button"
                    className="oc-btn oc-btn-icon"
                    onClick={() => onPin(row.id)}
                    title={t(pinnedId === row.id ? 'lane.unpin' : 'lane.pin', undefined, messages)}
                    aria-pressed={pinnedId === row.id}
                  >
                    {pinnedId === row.id ? (
                      <PinOff className="oc-ic-xs" />
                    ) : (
                      <Pin className="oc-ic-xs" />
                    )}
                  </button>
                  {!readOnly && (
                    <button
                      type="button"
                      className="oc-btn oc-btn-icon oc-btn-danger"
                      onClick={() => onDelete(row.id)}
                      title={t('node.deleteTitle', { noun: section.spec.noun }, messages)}
                    >
                      <Trash2 className="oc-ic-xs" />
                    </button>
                  )}

                  {expanded && (
                    <div className="oc-lane-detail">
                      {section.spec.cells
                        .filter((cell) => cell.key !== nameKey)
                        .map((cell) => (
                          <NodeField
                            key={cell.key}
                            cellKey={cell.key}
                            label={cell.label}
                            text={row.cells[cell.key] ?? ''}
                            collapsed={false}
                            readOnly={readOnly}
                            messages={messages}
                            onEditStart={onEditStart}
                            onCommit={(key, text) =>
                              onCommitCell(section.column, row.id, key, text)
                            }
                          />
                        ))}

                      <p className="oc-lane-pick">
                        {settled
                          ? t('lanes.pick', undefined, messages)
                          : t('lane.unsettled', undefined, messages)}
                      </p>
                      {settled && !cards.length && (
                        <p className="oc-lane-pick">{t('lanes.noCards', undefined, messages)}</p>
                      )}
                      {settled && !!cards.length && !list.length && (
                        <p className="oc-lane-pick">{t('lanes.noMembers', undefined, messages)}</p>
                      )}
                      <ul className="oc-lane-cards">
                        {cards.map((card) => (
                          <li key={card.id}>
                            <label className="oc-lane-card" title={card.id}>
                              <input
                                type="checkbox"
                                disabled={readOnly || !settled}
                                checked={list.includes(card.id)}
                                onChange={(event) =>
                                  onToggleCard(
                                    section.column,
                                    row.id,
                                    card.id,
                                    event.target.checked
                                  )
                                }
                              />
                              <span>{card.label}</span>
                            </label>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )
            })}

            {!readOnly && (
              <button
                type="button"
                className="oc-btn oc-lanes-new"
                onClick={() => onCreate(section.column)}
                title={t('toolbar.newLaneTitle', { noun: section.spec.noun }, messages)}
              >
                <Plus className="oc-ic-sm" />
                {t('lanes.new', { noun: section.spec.noun }, messages)}
              </button>
            )}
          </section>
        )
      })}

      {/* 查漏那一行：数量就是入口。归好之后不藏起来、改成一句"都归好了" ——
          "我确认过没有漏挂"这件事本身是作者要的结果，按钮消失会让他以为这功能坏了。 */}
      <button
        type="button"
        className={
          'oc-lanes-unassigned' +
          (unassignedOnly ? ' oc-lanes-unassigned-on' : '') +
          (!unassigned ? ' oc-lanes-unassigned-none' : '')
        }
        onClick={onToggleUnassigned}
        disabled={!unassigned}
        title={t('lanes.unassignedTitle', undefined, messages)}
        aria-pressed={unassignedOnly}
      >
        <i className="oc-lane-dot" />
        {unassigned
          ? t('lanes.unassigned', { n: unassigned }, messages)
          : t('lanes.unassignedNone', undefined, messages)}
      </button>
    </aside>
  )
}
