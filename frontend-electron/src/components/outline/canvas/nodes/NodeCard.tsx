/**
 * 视图层 · 一个节点 = 存储里的那一条（**卡上是预览，编辑在右侧抽屉**）
 *
 * v3 之后这张卡有了标称尺寸（100% 缩放时 500×260）：它只负责"一眼看出这一场讲什么"，
 * 点开就把右侧抽屉打开，逐格在那儿改。于是卡上**没有可编辑的格子** ——
 * 留着 `contenteditable` 就会与"点开抽屉"抢同一个手势（点进正文是放光标，
 * 点别处是开抽屉，作者永远猜不到自己这一下算哪种）。
 *
 * 卡面上只有**一格正文 + 一行读数**，不是九行都摆出来：字号为四十岁上下的眼睛提到 15px 之后，
 * 500×260 里放九行只会糊成一片噪点；而扫一张卡要回答的从来只有一个问题（这一场讲什么）。
 * 其余几格没丢 —— 它们折成那一行"已填 3/9 格 · 还空 6 格"，而那行字本身就是打开抽屉的按钮。
 *
 * 这一只文件里**一个领域判断都没有**：格名、中文名、哪一格算空着，
 * 全部来自 props 里那份 `CanvasColumnSpec`；右上角那枚按钮是什么、底部那一行状态说什么话，
 * 全部来自调用方的插槽。视图层唯一的活是把数据画出来 + 把用户的意图原样递回 Store（铁律）。
 *
 * · **节点上没有"标题"这一格**。行的身份就是 `id` 那种短名；卡上那一句正文取的是
 *   "第一格不是名字的内容"。⚠️ 为什么不直接照调用方点名的 `headline` 取：分组与线的
 *   `headline` **就是**它们的名字那一格，照它画会出来"标题与正文重复同一句"。
 *   （`headline` 仍然有用，但那是在别处："跳进这一条该把光标落在哪一格"。）
 * · **空位不再逐格画破折号**，折成那一行"已填几格 / 还空几格"：滤掉空位固然看不出欠了几格，
 *   可九行破折号在 15px 下会把卡挤成一堵字。逐格看空位是抽屉的事（空着那一格画成虚线的一口井）。
 */
import type { ReactNode } from 'react'
import { ChevronRight, Link2, Plus, X } from 'lucide-react'

import type { CanvasColumnSpec, CanvasNodeData } from '../types.ts'
import type { PortSide } from '../engine/connectMath.ts'
import { leadKeyOf } from '../engine/canvasLayout.ts'
import { laneStripe } from '../engine/laneMath.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasNodeSlotContext } from '../props.ts'
import { NodeHeader } from './NodeHeader.tsx'

interface NodeCardProps {
  node: CanvasNodeData
  /** 中文名与顺序都来自调用方那份 schema（这里不许拼一份）。 */
  column: CanvasColumnSpec
  collapsed: boolean
  /**
   * 这一行挂在哪几条标签上（id + 名字 + 那一档稳定色）。
   * 名字与颜色都由调用方映射好了交进来，组件不猜（`engine/laneMath.laneTone` 是色档的产地）。
   */
  lanes: Array<{ id: string; name: string; tone?: number }>
  /** 从某一条标签上摘掉（只读时调用方不传 ⇒ 那枚 × 一个都不画）。 */
  onDetachLane?: (laneId: string) => void
  /**
   * 点那条标签的名字 = 把它钉住（画布上只看这一伙）。
   *
   * 原来这一条只有"摘掉"那一个手势，看聚类的唯一办法是把鼠标停在左栏那一行上 ——
   * 而鼠标一挪开聚类就散了。钉住才是作者真正要的那句"就先给我看这一条"。不传就只画字。
   */
  onFocusLane?: (laneId: string) => void
  /**
   * 点开右侧抽屉。
   *
   * ⚠️ 卡上那一行计数是一枚**带字的按钮**，不是一句"点一下这张卡"的说明：
   * "整张卡都能点"这个约定对外置鼠标的中老年用户不友好（要猜、要试），
   * 而"已填 3/9 格"那行字本身就是他决定点不点的理由。不传就退成一行静态读数。
   */
  onOpenEditor?: () => void
  selected: boolean
  /**
   * 作者正把指针停在某一条标签上 ⇒ 不属于它的那些卡淡一档。
   * 这是看聚类的办法：一眼看出"这条线到底穿过哪几场"，而不是数框。
   */
  dimmed?: boolean
  /**
   * 这张卡是**当前聚焦那条标签**的成员 ⇒ 给它描一条同色的边。
   * 色档由调用方给（配色在 `engine/laneMath`，视图层不自己算）：淡出别的卡只解决
   * "哪些不是"，描边才解决"具体是哪几张"—— 那才是作者悬停时要的答案。
   */
  focusTone?: number
  /**
   * 正在从端口往外拖线，而这张卡是那条线的**落点**：
   * `ok` = 松手就接得上，`bad` = 松手会被拒（理由已经在那句提示里说了）。
   */
  connectState?: 'ok' | 'bad'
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
  /**
   * 删这一条会连带删掉几条因果边。
   *
   * 只有画布上的节点（事件）才有边；分组/线不传 ⇒ 用那句通用话。
   * 传了就要让作者在按下之前看见"边也会走"—— 删完才发现因果链没了是另一种惊吓。
   */
  deleteEdges?: number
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
    onFocusLane,
    onOpenEditor,
    selected,
    dimmed,
    focusTone,
    connectState,
    provisional,
    readOnly,
    hit,
    messages,
    renderBadge,
    renderActions,
    renderStatus,
    onInsertAfter,
    onDelete,
    deleteEdges,
    onCommitPayload,
    onToggleCollapse,
    onStartConnect,
  } = props

  // 调用方没声明任何格（一份空 schema 的读数）时也要能画出那一条：退回只画 headline 那一格、不挂牌照
  const shown = column.cells.length ? column.cells : [{ key: column.headline, label: '' }]
  // 卡片名：调用方点名的那一格。空着就交给头部回落成 id（"没有名字" ≠ "没有这一条"）。
  const title = (column.nameKey ? (node.cells[column.nameKey] ?? '') : '').trim()

  /* ── 卡上只画**一格**，其余换成一行读数 ──
     字号从 12 提到 15、卡片却仍是 500×260（那个尺寸被布局与那份常量测试钉着），
     靠的就是这一刀降密度。九行一样重的字在这个格子里只会糊成一片噪点，
     而扫一张卡要回答的其实只有一个问题："这一场讲的是什么" —— 那是第一格内容。
     ⚠️ 为什么不直接照 `headline` 画：分组与线的 `headline` **就是**它们的名字那一格，
     照它画会出来"标题与正文重复同一句"。取"第一格不是名字的内容"，两类才都落得对。
     余下几格没丢：它们进下面那行计数（填了几格 / 还空几格），逐条改在右侧抽屉。 */
  const content = shown.filter((cell) => cell.key !== column.nameKey)
  // 取哪一格与布局估高用的是**同一个函数**（`engine/canvasLayout.leadKeyOf`）：
  // 两边各写一遍这条规矩，总有一天会估的是这格、画的是那格，卡高就跟内容瞎跳。
  const lead = shown.find(
    (cell) =>
      cell.key ===
      leadKeyOf(
        shown.map((item) => item.key),
        column.nameKey
      )
  )
  // "空着"按去掉空白之后还剩不剩字判：只敲了一个空格等于还没填。
  const filled = content.filter((cell) => (node.cells[cell.key] ?? '').trim()).length
  const emptyCount = content.length - filled
  const tally = collapsed
    ? t('node.restCells', { n: content.length }, messages)
    : emptyCount === 0
      ? t('node.cellsFull', undefined, messages)
      : t('node.cellsTally', { filled, total: content.length }, messages) +
        t('node.cellsEmpty', { empty: emptyCount }, messages)
  // 命中落在这张卡的哪一处：正文那一格亮正文，落在别处就亮那行计数（点开就在这一格）。
  const hitOnLead = !!hit && !!lead && hit.cellKey === lead.key
  const hitCls = hit ? (hit.current ? ' oc-cell-hit-current' : ' oc-cell-hit') : ''

  const cls = ['oc-node']
  if (selected) cls.push('oc-node-selected')
  if (provisional) cls.push('oc-node-provisional')
  if (dimmed) cls.push('oc-node-dimmed')
  if (focusTone !== undefined) cls.push('oc-node-lane-focus')
  if (connectState === 'ok') cls.push('oc-node-connect-ok')
  if (connectState === 'bad') cls.push('oc-node-connect-bad')

  // 归属色条：一条标签一段。它是这张卡**常驻**的归属编码 —— 包络只在聚焦时才画（见 `LaneLayer`）。
  const stripe = laneStripe(lanes.map((lane) => lane.tone ?? 0))

  return (
    <div
      data-node={node.id}
      className={cls.join(' ')}
      style={
        stripe || focusTone !== undefined
          ? ({
              ...(stripe ? { '--oc-strip': stripe } : {}),
              ...(focusTone !== undefined ? { '--oc-tone': `var(--oc-tone-${focusTone})` } : {}),
            } as React.CSSProperties)
          : undefined
      }
    >
      {stripe && <i className="oc-node-strip" aria-hidden="true" />}
      <NodeHeader
        title={title || undefined}
        collapsed={collapsed}
        provisional={provisional}
        messages={messages}
        badge={renderBadge?.(node)}
        actions={renderActions?.(node, { commit: (payload) => onCommitPayload(payload), readOnly })}
        onToggleCollapse={onToggleCollapse}
      />

      {lanes.length > 0 && (
        <div
          className="oc-node-lanes"
          title={t('node.laneTag', { lanes: lanes.map((lane) => lane.name).join('、') }, messages)}
        >
          {lanes.map((lane) => (
            <span
              key={lane.id}
              className="oc-node-lane-chip"
              style={
                lane.tone === undefined
                  ? undefined
                  : ({ '--oc-tone': `var(--oc-tone-${lane.tone})` } as React.CSSProperties)
              }
            >
              {onFocusLane ? (
                // 名字是可点的（钉住只看这一伙）：作者第一眼看到的是名字，不是那枚 ×，
                // 所以"看这一条"的手势该挂在名字上。
                <button
                  type="button"
                  className="oc-lane-name"
                  title={t('node.pinLaneTitle', undefined, messages)}
                  // 不拦下这一笔，按下名字的同时会起手一次拖拽，卡跟着手跑
                  onPointerDown={(event) => event.stopPropagation()}
                  onClick={() => onFocusLane(lane.id)}
                >
                  {lane.name}
                </button>
              ) : (
                <span className="oc-lane-name">{lane.name}</span>
              )}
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

      {/* 正文那一块**单独一层**，而且它才是卡片空间不够时被裁的那一个：
          ⚠️ 裁正文不裁控件（读数、状态、那两枚动作）—— 正文在抽屉里还看得见，
          控件被裁掉就等于功能没了（上一版那句「待批」正是这样消失的）。
          所以读数与底行都**不在** `.oc-node-body` 里面。 */}
      {!collapsed && lead && (
        <div className="oc-node-body">
          <p className="oc-cell oc-cell-lead">
            <span
              // 卡上不摆那行灰字（版面），但把人话挂成悬停：扫图时停一下就知道这一格在填什么。
              // ⚠️ 这里是 `hint` 而不是键名 —— 键名绝不上屏（见 NodeField 同一条注释）。
              title={lead.hint || undefined}
              className={
                ['oc-cell-preview', node.cells[lead.key] ? '' : 'oc-cell-blank']
                  .filter(Boolean)
                  .join(' ') + (hitOnLead ? hitCls : '')
              }
            >
              {node.cells[lead.key] || '—'}
            </span>
          </p>
        </div>
      )}

      {/* 那一行读数就是"打开改"的入口（带字、能 Tab 到）。
          原来这里是一句 10px 的"点一下这张卡……"说明：把入口藏在一个看不见的约定里，
          再拿一行小字教作者去猜 —— 不如直接把那个动作写成一颗按钮。
          调用方没给这条路（没有抽屉可开）时，它退回成一行静态读数，形状不变。 */}
      {onOpenEditor ? (
        <button
          type="button"
          className={'oc-node-edit' + (!hitOnLead && hit ? hitCls : '')}
          title={t('node.openEditorTitle', undefined, messages)}
          // 不拦下这一笔，按下这行字的同时会起手一次拖拽，卡跟着手跑
          onPointerDown={(event) => event.stopPropagation()}
          onClick={onOpenEditor}
        >
          {tally}
          <ChevronRight className="oc-ic-xs" />
        </button>
      ) : (
        <p className="oc-node-edit">{tally}</p>
      )}

      {/* 卡底：左边是调用方那句状态，右边是就近那两枚（**常驻 + 带字**，
          原来它们悬停才显形 —— 那是这屏里最容易"找不到入口"的一处）。
          `onPointerDown` 那一句是**必须**的：不拦下这一笔，按下按钮的同时会起手一次拖拽。 */}
      {(renderStatus || onInsertAfter || onDelete) && (
        <div className="oc-node-foot">
          {renderStatus?.(node)}
          {(onInsertAfter || onDelete) && (
            <div className="oc-node-tools" onPointerDown={(event) => event.stopPropagation()}>
              {onInsertAfter && (
                <button
                  type="button"
                  className="oc-btn oc-node-tool"
                  title={t('node.insertAfterTitle', { noun: column.noun }, messages)}
                  onClick={onInsertAfter}
                >
                  <Plus className="oc-ic-xs" />
                  {t('node.insertAfterLabel', undefined, messages)}
                </button>
              )}
              {onDelete && (
                <button
                  type="button"
                  className="oc-btn oc-node-tool oc-btn-danger"
                  title={
                    deleteEdges === undefined
                      ? t('node.deleteTitle', { noun: column.noun }, messages)
                      : t(
                          'node.deleteEventTitle',
                          { noun: column.noun, edges: deleteEdges },
                          messages
                        )
                  }
                  onClick={onDelete}
                >
                  <X className="oc-ic-xs" />
                  {t('node.deleteLabel', undefined, messages)}
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* 两个端口：左 = 接到这一张，右 = 从这一张拖出。它们只是**按钮**，
          真正的判定（自连/重复/成环/主线唯一）在 `useConnectSession` 里。 */}
      {onStartConnect && (
        <>
          <button
            type="button"
            className="oc-port oc-port-in"
            title={t('port.inTitle', undefined, messages)}
            onPointerDown={(event) => onStartConnect('in', event)}
          >
            <Link2 className="oc-port-ic" />
          </button>
          <button
            type="button"
            className="oc-port oc-port-out"
            title={t('port.outTitle', undefined, messages)}
            onPointerDown={(event) => onStartConnect('out', event)}
          >
            <Link2 className="oc-port-ic" />
          </button>
        </>
      )}
    </div>
  )
}
