/**
 * 视图层 · 大纲画布（**只**画 Store，只派发命令）—— 组件的根
 *
 * 这一只文件是那条铁律的落点：这里没有一处直接改数据 —— 每个动作都造一条命令交给
 * `CanvasStore`，Store 改完再通知回来重画。引擎层那五只纯函数（`viewportMath` / `dragMath` /
 * `canvasLayout` / `viewportCull` / `canvasShortcuts`）在这里被调用，但它们不含状态
 * ⇒ 换掉渲染方式不动数据。
 *
 * ⚠️ **全场只有这一处 `transform:`**：容器套矩阵，节点坐标一动不动。
 * 给每个节点各算一份绝对位置是那类画布最贵的一种写法（2000 个节点 = 每次平移改 2000 个 left）。
 *
 * 四处与"画布最容易骗人"有关的做法，写死在这里而不是散在事件处理里：
 *
 * · **拖拽分两种**（`dragMath.dragTo`）：拖画布改容器矩阵；拖节点改那一格的世界坐标，
 *   而后者必须除以 `scale` —— 否则放大两倍时节点跑两倍快；
 * · **一次拖动 = 一条撤销**：见 `useDragSession`；
 * · **坐标不进内容**：视图态只经 `onViewStateChange` 报出去（`useViewStateSink`），
 *   组件自己一个存储 API 都不碰；
 * · **落点算归属、不算父子**：拖进哪一道 = 多挂一个标签。这里没有 `parent`。
 *
 * 对外只有 props 那一套（见 `props.ts`）：数据 + 一条写通路 + 视图态两轨 + 只读 + 插槽 + 措辞 + 分槽类名。
 */
import { useCallback, useEffect, useMemo, useRef } from 'react'

import type { CanvasNodeData } from './types.ts'
import { CanvasStore } from './store/canvasStore.ts'
import { layoutOutline, ORIGIN_X, ORIGIN_Y } from './engine/canvasLayout.ts'
import { visibleLanes, visibleNodeIds } from './engine/viewportCull.ts'
import { containerTransform, worldWindow, zoomAt } from './engine/viewportMath.ts'
import { t } from './messages.ts'
import { useStoreState } from './hooks/useStoreState.ts'
import { useMeasuredBox } from './hooks/useMeasuredBox.ts'
import { useCanvasActions } from './hooks/useCanvasActions.ts'
import { useCanvasKeys } from './hooks/useCanvasKeys.ts'
import { useDragSession } from './hooks/useDragSession.ts'
import { useWheelZoom } from './hooks/useWheelZoom.ts'
import { useViewStateSink } from './hooks/useViewStateSink.ts'
import { Toolbar } from './chrome/Toolbar.tsx'
import { NoticeBanner } from './chrome/NoticeBanner.tsx'
import { LaneLayer } from './chrome/LaneLayer.tsx'
import { EdgeLayer } from './chrome/EdgeLayer.tsx'
import { HintBar } from './chrome/HintBar.tsx'
import { SelectionBar } from './chrome/SelectionBar.tsx'
import { NodeCard } from './nodes/NodeCard.tsx'
import type { OutlineCanvasProps } from './props.ts'
import './styles/outline-canvas.css'

/** 分槽类名：每槽只往上**加**一个类名，不替换组件自己的那一个（覆写样式不靠 !important）。 */
function cls(base: string, extra: string | undefined): string {
  return extra ? `${base} ${extra}` : base
}

export function OutlineCanvas(props: OutlineCanvasProps) {
  const {
    data,
    onPatch,
    viewState,
    defaultViewState,
    onViewStateChange,
    onRequestClose,
    readOnly = false,
    className,
    style,
    classNames,
    messages,
    renderNodeActions,
    renderNodeBadge,
    renderNodeStatus,
    renderToolbarExtra,
    renderHeader,
  } = props

  const storeRef = useRef<CanvasStore | null>(null)
  if (!storeRef.current) {
    storeRef.current = new CanvasStore(data, viewState ?? defaultViewState, messages)
  }
  const store = storeRef.current

  const state = useStoreState(store)
  const [boxRef, measured] = useMeasuredBox()
  const editingRef = useRef(false)

  // 措辞与只读是 props，随时可能变 ⇒ 跟着变（那两句都要现拿，不许停在第一次渲染那一帧）
  useEffect(() => store.setMessages(messages), [store, messages])
  useEffect(() => {
    store.setReadOnly(readOnly)
  }, [store, readOnly])

  /**
   * 调用方重新读数（`data` 换了引用）⇒ 换进来。
   *
   * ⚠️ **有没落盘的改动时不换**：那时候本地那一份才是作者正在写的东西，
   * 换掉就是把他没保存的一句演成"我刚才写了什么"。不声不响地跳过是这一族最坏的错，
   * 所以这一条与 `dirty` 那面旗是同一件事：旗还举着，工具条上就还看得见"正在写…"。
   */
  const lastDataRef = useRef(data)
  useEffect(() => {
    if (lastDataRef.current === data) return
    lastDataRef.current = data
    if (store.dirty || store.saving) return
    store.reload(data)
  }, [data, store])

  const actions = useCanvasActions(store, data.schema, messages, onPatch, props.newLaneFields)

  // ── 布局：每次都是纯函数重算（**坐标不进内容**，手动摆的覆盖投影）──
  const layout = useMemo(
    () =>
      layoutOutline({
        sequence: state.sequence,
        lane: state.lane,
        collapsed: state.view.collapsed,
        cellCounts: {
          sequence: Math.max(1, data.schema.sequence.cells.length),
          lane: Math.max(1, data.schema.lane.cells.length),
        },
        manual: state.view.positions,
      }),
    [state.sequence, state.lane, state.view.collapsed, state.view.positions, data.schema]
  )
  const bounds = useMemo(() => {
    let right = 1200
    let bottom = 720
    for (const node of layout.nodes) {
      right = Math.max(right, node.x + node.width + ORIGIN_X)
      bottom = Math.max(bottom, node.y + node.height + ORIGIN_Y)
    }
    for (const lane of layout.lanes) {
      right = Math.max(right, lane.x + lane.width + ORIGIN_X)
      bottom = Math.max(bottom, lane.y + lane.height + ORIGIN_Y)
    }
    return { width: right, height: bottom }
  }, [layout])

  // ⚠️ 裁切只决定"这一帧画哪些 DOM"：顺序、链线、计数一律从全量算（看不见 ≠ 不存在）
  const visible = visibleNodeIds(layout.nodes, state.view.viewport, measured, [state.selection])
  const lanesShown = visibleLanes(layout.lanes, state.view.viewport, measured)

  /** 横道叫什么：取调用方点名那一格（组件不许猜"哪一格是它的名字"）。 */
  const laneName = useCallback(
    (id: string) => store.nodeById(id)?.cells[data.schema.lane.headline] ?? id,
    [store, data.schema.lane.headline]
  )

  useViewStateSink({ store, view: state.view, controlled: viewState, onChange: onViewStateChange })
  const onKeyDown = useCanvasKeys({ store, actions, write: onPatch, editingRef, onRequestClose })
  const onWheel = useWheelZoom(store, boxRef, state.view.viewport)
  const drag = useDragSession({
    store,
    viewport: state.view.viewport,
    layout,
    boxRef,
    editingRef,
    onCommit: actions.commitPosition,
    onLaneHit: actions.attachLane,
  })

  const selectedNode = state.selection ? store.nodeById(state.selection) : undefined
  const selectedColumn = state.selection ? store.columnOf(state.selection) : null
  const windowRect = worldWindow(state.view.viewport, measured)

  return (
    <div
      className={cls('oc-root', classNames?.root ?? className)}
      style={style}
      data-oc-readonly={readOnly ? 'true' : undefined}
    >
      <Toolbar
        schema={data.schema}
        messages={messages}
        canUndo={store.canUndo()}
        canRedo={store.canRedo()}
        undoBlocker={store.undoBlocker()}
        saving={store.saving}
        scale={state.view.viewport.scale}
        counts={{ sequence: state.sequence.length, lane: state.lane.length }}
        readOnly={readOnly}
        extra={renderToolbarExtra?.({ sequence: state.sequence, lane: state.lane })}
        onUndo={() => void store.undo(onPatch)}
        onRedo={() => void store.redo(onPatch)}
        onZoom={(direction) => {
          const base = state.view.viewport
          const cursor = { x: measured.width / 2, y: measured.height / 2 }
          const factor = direction === 'reset' ? 1 / base.scale : direction === 'in' ? 1.2 : 1 / 1.2
          // 与滚轮那一处共用同一只换算（另写一份"看起来一样的"就是第二个家：
          // 按钮与 ⌘滚轮会在某一天给出两个不同的锚点）
          store.setViewport(zoomAt(base, factor, cursor))
        }}
        onAutoLayout={() => actions.clearAllPositions(state.view.positions)}
        onAddLane={() => actions.addLane()}
      />

      <NoticeBanner notice={store.notice} header={renderHeader?.()} />

      <div
        ref={boxRef}
        tabIndex={0}
        aria-label={props.ariaLabel ?? t('canvas.aria', undefined, messages)}
        className={cls('oc-viewport', classNames?.viewport)}
        onKeyDown={onKeyDown}
        onWheel={onWheel}
        onPointerDown={drag.onPointerDown}
        onPointerMove={drag.onPointerMove}
        onPointerUp={drag.onPointerUp}
      >
        {/* 全场只有这一处 transform：容器套矩阵，节点坐标一动不动（手写画布的核心那一招） */}
        <div
          className={cls('oc-world', classNames?.world)}
          style={{
            transform: containerTransform(state.view.viewport),
            width: bounds.width,
            height: bounds.height,
          }}
        >
          <LaneLayer
            lanes={layout.lanes}
            shown={lanesShown}
            nameOf={laneName}
            messages={messages}
            className={classNames?.lane}
          />

          <EdgeLayer
            nodes={layout.nodes}
            chain={layout.chain}
            labels={layout.labels}
            selected={state.selection}
            width={bounds.width}
            height={bounds.height}
            className={classNames?.edge}
          />

          {layout.nodes.map((placed) => {
            if (!visible.has(placed.id)) return null
            const node = store.nodeById(placed.id)
            if (!node) return null
            const column = data.schema[placed.kind]
            return (
              <div
                key={placed.id}
                className={cls('oc-slot', classNames?.node)}
                style={{ left: placed.x, top: placed.y, width: placed.width }}
              >
                <NodeCard
                  node={node}
                  column={column}
                  collapsed={store.isCollapsed(node.id)}
                  laneNames={placed.kind === 'sequence' ? node.laneIds.map(laneName) : []}
                  selected={state.selection === node.id}
                  provisional={store.isProvisional(node.id)}
                  readOnly={readOnly}
                  messages={messages}
                  renderBadge={renderNodeBadge}
                  renderActions={renderNodeActions}
                  renderStatus={renderNodeStatus}
                  onCommitPayload={(payload) => store.commitPayload(node.id, payload)}
                  onEditStart={(on) => {
                    editingRef.current = on
                  }}
                  onCellCommit={(key, text) => actions.commitCell(placed.kind, node.id, key, text)}
                  onToggleCollapse={() => actions.toggleCollapse(node.id)}
                  onPointerDownCard={(event) => {
                    // 卡里那一笔留给拖拽；只有输入框里那一笔要停下来（别把焦点抢走）
                    if ((event.target as HTMLElement).isContentEditable) event.stopPropagation()
                  }}
                />
              </div>
            )
          })}
        </div>

        <HintBar
          drawn={visible.size}
          total={layout.nodes.length}
          window={windowRect}
          messages={messages}
          className={classNames?.hint}
        />

        {selectedNode && selectedColumn && (
          <SelectionBar
            column={selectedColumn}
            readOnly={readOnly}
            messages={messages}
            onDelete={() => actions.removeSelected(state)}
            onMove={(step) => actions.moveSelected(state, step)}
          />
        )}
      </div>
    </div>
  )
}

export type { OutlineCanvasProps }
export type { CanvasNodeData }
