/**
 * 视图层 · 大纲画布（**只**画 Store，只派发命令）
 *
 * 这一只文件是那条铁律的落点：这里没有一处 `setEvents(...)`、没有一处直接改数据 ——
 * 每个动作都造一条命令交给 `OutlineCanvasStore`，Store 改完再通知回来重画。
 * 引擎层那四只纯函数（`viewportMath` / `dragMath` / `canvasLayout` / `viewportCull`）
 * 在这里被调用，但它们不含状态 ⇒ 换掉渲染方式不动数据。
 *
 * 四处与"画布最容易骗人"有关的做法，写死在这里而不是散在事件处理里：
 *
 * · **拖拽分两种**（`dragMath.dragTo`）：拖画布改容器矩阵；拖节点改那一格的**世界坐标**，
 *   而后者必须除以 scale —— 否则放大两倍时节点跑两倍快，作者摆的位置永远差一个倍数；
 * · **一次拖动 = 一条撤销**：移动过程中走 `store.moveLive`（只写视图态、不进栈、不写盘），
 *   松手那一下才派发那一条 `setPosition`。每帧派发一条的话，⌘Z 要按一分钟才退得掉一次拖动；
 * · **坐标不进盘**：位置与视角只写 localStorage（`viewStorage`）。盘上那份
 *   `outline.json` 里没有、也不该有一格叫 `x`（`outline_edit` 那侧还有写侧闸门）；
 * · **落点算归属、不算父子**：把一条事件拖进某一卷那道横道，动的是 `in_volumes` 这个
 *   **标签列表**（0/1/N 都合法）。这里没有 `parent`，也没有"从父节点摘下"那种动作 ——
 *   作者那句「不是用大纲适配可视化」在本口就落在这四行上。
 */
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'

import { AlertTriangle } from 'lucide-react'

import { Button } from '@/components/ui/button'

import type { Point, OutlineView } from './outlineCanvas.types'
import { OutlineCanvasStore, type WriteAdoption, type WriteEntry } from './canvasStore'
import {
  clearPositions,
  createNode,
  deleteNode,
  moveNode,
  setCollapsed,
  setPosition,
  setVolumes,
  updateCell,
} from './canvasCommands'
import { layoutOutline, ORIGIN_X, ORIGIN_Y, type Layout } from './canvasLayout'
import { beginDrag, dragTo, laneHit, type DragTarget } from './dragMath'
import { CanvasNodeCard } from './CanvasNode'
import { CanvasToolbar, SelectionActions } from './CanvasToolbar'
import { EdgeLayer } from './EdgeLayer'
import { intentOf } from './canvasShortcuts'
import { visibleLanes, visibleNodeIds } from './viewportCull'
import { clampScale, containerTransform, panBy, worldWindow, zoomAt } from './viewportMath'
import { loadView, saveView } from './viewStorage'

interface OutlineCanvasProps {
  projectPath: string
  /** `GET /api/outline` 那份作者面投影（上层持有它：侧栏那块只读列表读的也是同一份）。 */
  view: OutlineView
  /** 注入的两条写通路 —— 视图层不 import api 文件，否则测试里塞不进假的。 */
  write: WriteEntry
  writeAdoption: WriteAdoption
  /**
   * 注入的"收屏"动作（与那两条写通路同族：画布不知道自己被装在弹窗还是别处，
   * 它只说"这屏该收了"）。必填 ⇒ 不会出现"那个容器忘了接，Esc 从此没反应"那种形状。
   */
  onRequestClose: () => void
}

let tempSeq = 0

/** 新建那条在拿到后端回执之前挂的临时号（它**不落盘也不外发**：编号的家在后端）。 */
const tempId = (kind: 'event' | 'volume'): string => {
  tempSeq += 1
  return `tmp:${kind}:${tempSeq}`
}

export function OutlineCanvas(props: OutlineCanvasProps) {
  const { projectPath, view, write, writeAdoption, onRequestClose } = props

  const storeRef = useRef<OutlineCanvasStore | null>(null)
  if (!storeRef.current) storeRef.current = new OutlineCanvasStore(view, loadView(projectPath))
  const store = storeRef.current

  const subscribe = useCallback((onChange: () => void) => store.subscribe(onChange), [store])
  const snapshot = useSyncExternalStore(subscribe, () => store.getState())
  // `notice` / `saving` 挂在 Store 上而不在 `state` 里 ⇒ 同一条订阅顺带把它们带进重绘
  const [, tick] = useState(0)
  useEffect(() => store.subscribe(() => tick((n) => n + 1)), [store])

  const boxRef = useRef<HTMLDivElement | null>(null)
  const [measured, setMeasured] = useState({ width: 960, height: 640 })
  const editingRef = useRef(false)
  const dragRef = useRef<ReturnType<typeof beginDrag> | null>(null)
  const movedRef = useRef<Point | null>(null)

  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const read = () => setMeasured({ width: el.clientWidth, height: el.clientHeight })
    const ro = new ResizeObserver(read)
    ro.observe(el)
    read()
    return () => ro.disconnect()
  }, [])

  // ── 布局：每次都是纯函数重算（**坐标不进盘**，手动摆的覆盖投影）──
  const cellCount = Math.max(1, snapshot.cellLabels.events.length)
  const layout = useMemo(
    () =>
      layoutOutline({
        events: snapshot.events,
        volumes: snapshot.volumes,
        collapsed: snapshot.view.collapsed,
        cellCount,
        manual: snapshot.view.positions,
      }),
    [snapshot.events, snapshot.volumes, snapshot.view.collapsed, snapshot.view.positions, cellCount]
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
  const visible = visibleNodeIds(layout.nodes, snapshot.view.viewport, measured, [
    snapshot.selection,
  ])
  const lanesShown = visibleLanes(layout.lanes, snapshot.view.viewport, measured)
  const volumeName = useCallback(
    (id: string) => snapshot.volumes.find((v) => v.id === id)?.cells.name ?? id,
    [snapshot.volumes]
  )

  // ── 视图态落 localStorage（防一手每帧都写）──
  useEffect(() => {
    const timer = setTimeout(() => saveView(projectPath, store.viewState()), 400)
    return () => clearTimeout(timer)
  }, [projectPath, store, snapshot.view])

  // ⚠️ 卸载那一下必须追写一次：上面那条防抖 400ms，而弹窗说收就收 ——
  // 不追这一下，作者最后摆好的位置与缩放会静默丢掉，重开画布时他以为"画布没记住我摆的东西"，
  // 其实是那 400ms 没写完。`projectPath` 与 `store` 在一本书里都不变 ⇒ 这只清理只在卸载时跑到。
  useEffect(() => () => saveView(projectPath, store.viewState()), [projectPath, store])

  const selectedKind = snapshot.selection ? store.kindOf(snapshot.selection) : null
  const selectedNode = snapshot.selection ? store.nodeById(snapshot.selection) : undefined

  const emptyFields = useCallback(
    (kind: 'event' | 'volume'): Record<string, string> => {
      const cells = kind === 'event' ? snapshot.cellLabels.events : snapshot.cellLabels.volumes
      const fields: Record<string, string> = {}
      for (const cell of cells) fields[cell.key] = ''
      return fields
    },
    [snapshot.cellLabels]
  )

  /**
   * 新建一条事件。
   *
   * ⚠️ **一格文字都不预填**。把上一条的「果/递」抄进新条的「接/因」看着贴心，
   * 但那是在作者的资产里造一句他没说过的设计决策（契约 30 禁的那类冒充）——
   * 而抄错了没人会发现，因为那两句话本来就都是他写的。
   */
  const appendEvent = useCallback(
    (afterId: string | null) => {
      const found = afterId ? snapshot.events.findIndex((e) => e.id === afterId) : -1
      const at = found < 0 ? snapshot.events.length : found + 1
      const id = tempId('event')
      store.select(id)
      void store.dispatch(createNode('event', id, emptyFields('event'), [], at), write)
    },
    [snapshot.events, store, write, emptyFields]
  )

  const addVolume = useCallback(() => {
    const id = tempId('volume')
    const fields = emptyFields('volume')
    fields.name = '新的一卷'
    store.select(id)
    void store.dispatch(createNode('volume', id, fields, []), write)
  }, [store, write, emptyFields])

  const removeSelected = useCallback(() => {
    if (!snapshot.selection || !selectedKind) return
    void store.dispatch(deleteNode(selectedKind, snapshot.selection), write)
    store.select(null)
  }, [snapshot.selection, selectedKind, store, write])

  /** 改叙事顺序 = 改列表位置。**盘上没有 `order` 这一格可写**，也不该有。 */
  const moveSelected = useCallback(
    (step: number) => {
      if (!snapshot.selection || selectedKind !== 'event') return
      const at = snapshot.events.findIndex((e) => e.id === snapshot.selection)
      if (at < 0) return
      void store.dispatch(moveNode('event', snapshot.selection, at + step), write)
    },
    [snapshot.events, snapshot.selection, selectedKind, store, write]
  )

  const onKeyDown = useCallback(
    (event: React.KeyboardEvent) => {
      const target = event.target as HTMLElement
      const intent = intentOf(
        {
          key: event.key,
          metaKey: event.metaKey,
          ctrlKey: event.ctrlKey,
          shiftKey: event.shiftKey,
          editing: editingRef.current || target.isContentEditable === true,
        },
        { selection: snapshot.selection }
      )
      if (!intent) return
      // 翻得出意图才吞事件；翻不出（打字中的那一大片）一律留给浏览器 —— 输入法与 Tab 的命门
      event.preventDefault()
      switch (intent.type) {
        case 'append-after':
          appendEvent(snapshot.selection)
          break
        case 'append-end':
          appendEvent(null)
          break
        case 'new-volume':
          addVolume()
          break
        case 'delete':
          removeSelected()
          break
        case 'undo':
          void store.undo(write)
          break
        case 'redo':
          void store.redo(write)
          break
        case 'reset-zoom':
          store.setViewport({ ...snapshot.view.viewport, scale: clampScale(1) })
          break
        case 'auto-layout':
          store.dispatch(clearPositions({ ...snapshot.view.positions }))
          break
        case 'blur':
          // 打字中按 Esc：退编辑，并且**别让这次按键继续往上冒**。
          // Radix 弹窗在 document 上听 Esc（`hooks/useEscapeClose.ts` 的文件头记着这件事），
          // 而 React 的根容器在它下面 ⇒ 这一句 stopPropagation 正好把"关窗"拦在画布外。
          // 少了它会丢字：那一格的提交只发生在 `onBlur`（`CanvasNode.tsx`），
          // 而组件被卸载时不会补发 blur —— 关窗等于把正在敲的那半句扔掉。
          event.stopPropagation()
          ;(document.activeElement as HTMLElement | null)?.blur()
          break
        case 'close':
          onRequestClose()
          break
      }
    },
    [
      appendEvent,
      addVolume,
      removeSelected,
      snapshot.selection,
      snapshot.view,
      store,
      write,
      onRequestClose,
    ]
  )

  const onWheel = useCallback(
    (event: React.WheelEvent) => {
      const rect = boxRef.current?.getBoundingClientRect()
      if (!rect) return
      const cursor = { x: event.clientX - rect.left, y: event.clientY - rect.top }
      if (event.ctrlKey || event.metaKey) {
        store.setViewport(zoomAt(snapshot.view.viewport, event.deltaY < 0 ? 1.1 : 1 / 1.1, cursor))
        return
      }
      // 普通滚轮 = 平移。缩放要按住 ⌘：手一抖把整张画布缩没了，比多按一个键贵得多
      store.setViewport(panBy(snapshot.view.viewport, -event.deltaX, -event.deltaY))
    },
    [snapshot.view.viewport, store]
  )

  const localPoint = (clientX: number, clientY: number): Point => {
    const rect = boxRef.current?.getBoundingClientRect()
    return { x: clientX - (rect?.left ?? 0), y: clientY - (rect?.top ?? 0) }
  }

  const onPointerDown = useCallback(
    (event: React.PointerEvent) => {
      if (editingRef.current) return // 正在打字：这一笔是给输入框的，不是给画布的
      const card = (event.target as HTMLElement).closest('[data-node]') as HTMLElement | null
      const id = card?.dataset.node
      const from = localPoint(event.clientX, event.clientY)
      const target: DragTarget = id ? { kind: 'node', id } : { kind: 'canvas' }
      if (target.kind === 'node') {
        store.select(target.id)
        const origin = store.positionOf(target.id) ?? positionOfLayout(layout, target.id)
        dragRef.current = beginDrag(target, from, origin, snapshot.view.viewport)
      } else {
        const origin = { x: snapshot.view.viewport.x, y: snapshot.view.viewport.y }
        dragRef.current = beginDrag(target, from, origin, snapshot.view.viewport)
      }
      movedRef.current = null
      event.currentTarget.setPointerCapture?.(event.pointerId)
    },
    [snapshot.view.viewport, store, layout]
  )

  const onPointerMove = useCallback(
    (event: React.PointerEvent) => {
      const session = dragRef.current
      if (!session) return
      const to = dragTo(session, localPoint(event.clientX, event.clientY))
      movedRef.current = to
      if (session.target.kind === 'canvas')
        store.setViewport({ ...snapshot.view.viewport, x: to.x, y: to.y })
      else store.moveLive(session.target.id, to)
    },
    [snapshot.view.viewport, store]
  )

  const onPointerUp = useCallback(
    (event: React.PointerEvent) => {
      const session = dragRef.current
      const moved = movedRef.current
      dragRef.current = null
      movedRef.current = null
      event.currentTarget.releasePointerCapture?.(event.pointerId)
      if (!session || !moved) return
      if (session.target.kind === 'canvas') return // 视角不进撤销栈（理由见 `setViewport` 那段）

      const id = session.target.id
      // 一次拖动到这儿才成为**一条**命令：`from` 是起手那一格，撤销就回到起手那一格
      void store.dispatch(setPosition(id, session.origin, moved))
      // 落点算归属：拖进哪道横道 = 给 `in_volumes` 加一个标签（**不是**换父节点）
      const hit = laneHit(layout.lanes, moved)
      const node = store.nodeById(id)
      if (node && node.kind === 'event' && hit && !node.inVolumes.includes(hit)) {
        void store.dispatch(setVolumes(id, [...node.inVolumes, hit]), write)
      }
    },
    [layout.lanes, snapshot.view.viewport, store, write]
  )

  const window_ = worldWindow(snapshot.view.viewport, measured)

  return (
    <div className="flex h-full flex-col">
      <CanvasToolbar
        canUndo={store.canUndo()}
        canRedo={store.canRedo()}
        undoBlocker={store.undoBlocker()}
        saving={store.saving}
        scale={snapshot.view.viewport.scale}
        counts={{
          events: snapshot.events.length,
          volumes: snapshot.volumes.length,
          pending: [...snapshot.events, ...snapshot.volumes].filter((n) => n.adoption === 'pending')
            .length,
        }}
        onUndo={() => void store.undo(write)}
        onRedo={() => void store.redo(write)}
        onZoom={(direction) => {
          const base = snapshot.view.viewport
          const cursor = { x: measured.width / 2, y: measured.height / 2 }
          const factor = direction === 'reset' ? 1 / base.scale : direction === 'in' ? 1.2 : 1 / 1.2
          store.setViewport(zoomAt(base, factor, cursor))
        }}
        onAutoLayout={() => store.dispatch(clearPositions({ ...snapshot.view.positions }))}
        onAddVolume={addVolume}
      />

      <Banner view={view} notice={store.notice} />

      <div
        ref={boxRef}
        tabIndex={0}
        aria-label="大纲画布"
        className="relative flex-1 overflow-hidden bg-ink-tertiary/5 outline-none dark:bg-[#151516]"
        onKeyDown={onKeyDown}
        onWheel={onWheel}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
      >
        {/* 全场只有这一处 transform：容器套矩阵，节点坐标一动不动（手写画布的核心那一招） */}
        <div
          className="absolute left-0 top-0 origin-top-left"
          style={{
            transform: containerTransform(snapshot.view.viewport),
            width: bounds.width,
            height: bounds.height,
          }}
        >
          {layout.lanes.map((lane, index) =>
            lanesShown.has(index) ? (
              <div
                key={lane.volumeId ?? `lane-${index}`}
                className="absolute rounded-xl border border-dashed border-line-1 bg-white/40 dark:border-slate-700 dark:bg-white/5"
                style={{ left: lane.x, top: lane.y, width: lane.width, height: lane.height }}
              >
                <span className="absolute left-2 top-1.5 text-[10px] text-ink-tertiary">
                  {lane.volumeId ? volumeName(lane.volumeId) : '还没归到任何一卷'}
                </span>
              </div>
            ) : null
          )}

          <EdgeLayer
            nodes={layout.nodes}
            chain={layout.chain}
            labels={layout.labels}
            selected={snapshot.selection}
            width={bounds.width}
            height={bounds.height}
          />

          {layout.nodes.map((placed) => {
            if (!visible.has(placed.id)) return null
            const node = store.nodeById(placed.id)
            if (!node) return null
            const isEvent = node.kind === 'event'
            return (
              <div
                key={placed.id}
                className="absolute"
                style={{ left: placed.x, top: placed.y, width: placed.width }}
              >
                <CanvasNodeCard
                  node={node}
                  labels={isEvent ? snapshot.cellLabels.events : snapshot.cellLabels.volumes}
                  headlineKey={isEvent ? 'happen' : 'name'}
                  collapsed={store.isCollapsed(node.id)}
                  volumeNames={isEvent ? node.inVolumes.map(volumeName) : []}
                  selected={snapshot.selection === node.id}
                  provisional={store.isProvisional(node.id)}
                  applyAdoption={(next) => void store.setAdoption(node.id, next, writeAdoption)}
                  onEditStart={(on) => {
                    editingRef.current = on
                  }}
                  onCellCommit={(key, text) =>
                    void store.dispatch(updateCell(node.kind, node.id, key, text), write)
                  }
                  onToggleCollapse={() => {
                    const before = store.isCollapsed(node.id)
                    store.dispatch(setCollapsed(node.id, before, !before))
                  }}
                  onPointerDownCard={(event) => {
                    // 卡里那一笔留给拖拽；只有输入框里那一笔要停下来（别把焦点抢走）
                    if ((event.target as HTMLElement).isContentEditable) event.stopPropagation()
                  }}
                />
              </div>
            )
          })}
        </div>

        <div className="pointer-events-none absolute bottom-2 left-3 right-3 flex items-end gap-2 text-[10px] text-ink-tertiary">
          <span>
            滚轮平移 · ⌘滚轮缩放 · Tab 在这条之后加一条 · Enter 末尾加一条 · ⌘Enter 新的一卷 ·
            Delete 删选中 · ⌘Z 撤销 · ⌘1 整理排版
          </span>
          {/* 这句话说的是"这一帧画了多少个 DOM"，**不是**盘上有多少条（看不见 ≠ 不存在） */}
          <span className="ml-auto shrink-0 opacity-70">
            画了 {visible.size}/{layout.nodes.length} 个节点 · 可视区 {Math.round(window_.width)}×
            {Math.round(window_.height)}
          </span>
        </div>

        {selectedNode && selectedKind && (
          <div className="absolute right-3 top-3 flex items-center gap-1 rounded-md border border-line-1 bg-white px-1 py-0.5 shadow-sm dark:border-slate-700 dark:bg-[#1c1c1e]">
            <SelectionActions
              disabled={false}
              title={
                selectedKind === 'volume'
                  ? '删掉一卷会同时摘掉别处事件身上这个标签；**这一条撤销不回来**（卷号由后端起）'
                  : '删掉这条事件（撤销会建回来：内容一样，编号会变）'
              }
              onDelete={removeSelected}
            />
            {selectedKind === 'event' && (
              <>
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 px-1.5 text-[11px]"
                  title="往前挪一拍（改列表位置 = 改叙事顺序；盘上没有 order 那一格）"
                  onClick={() => moveSelected(-1)}
                >
                  ←
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 px-1.5 text-[11px]"
                  title="往后挪一拍"
                  onClick={() => moveSelected(1)}
                >
                  →
                </Button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

/** 没摆过位置的节点用布局算出来的那一格（拖拽起手必须与画面上的一致，不能从 0,0 起）。 */
function positionOfLayout(layout: Layout, id: string): Point {
  const node = layout.nodes.find((n) => n.id === id)
  return node ? { x: node.x, y: node.y } : { x: ORIGIN_X, y: ORIGIN_Y }
}

/** 四句真话各是一格：没这份文件 / 有但读不出来 / 有字但没格子放 / 刚被后端拒绝那一句。 */
function Banner({
  view,
  notice,
}: {
  view: OutlineView
  notice: { kind: 'saved' | 'refused'; text: string } | null
}) {
  if (notice && notice.kind === 'refused') {
    return (
      <div className="flex items-start gap-1.5 border-b border-line-1 bg-warning/10 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
        <AlertTriangle className="mt-px h-3.5 shrink-0" />
        <span>{notice.text}</span>
      </div>
    )
  }
  if (!view.exists) {
    return (
      <div className="border-b border-line-1 px-3 py-1.5 text-[11px] leading-relaxed text-ink-tertiary">
        这本书还没有大纲文件 —— 按 <kbd>Enter</kbd> 摆第一条。（盘上那份有字的{' '}
        <code>story_outline.md</code>
        是给人看的伴生草稿、不是另一份大纲：作者定过，大纲的真值只住 <code>outline.json</code>。）
      </div>
    )
  }
  if (!view.parsable) {
    return (
      <div className="border-b border-line-1 bg-warning/5 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
        这份大纲在盘上，但系统读不出来：{view.parse_error || '未知原因'}。 内容没被改动也没被删 ——
        是**我们**对不上它的形状，所以画布上画不出它。
      </div>
    )
  }
  if (view.unknown_keys.length) {
    return (
      <div className="border-b border-line-1 bg-warning/5 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
        另有 {view.unknown_keys.length} 处内容，系统里没有格子能放它们：
        {view.unknown_keys.map((d) => `${d.key}（${d.shape}）`).join('、')}。
        它们确实写在盘上、一个字都没被改，这里只是画不出来。
      </div>
    )
  }
  return null
}
