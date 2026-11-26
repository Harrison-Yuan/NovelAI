/**
 * 数据层 · Store（画布这一次会话的唯一真值）
 *
 * 铁律的形状化：
 * · 视图层**只**读 `getState()` 画东西，**只**经 `dispatch()` 改东西；
 * · 引擎层（viewport / drag / layout / 裁切 / 键位）是纯函数，不含状态，谁都能拿去算；
 * · 发出补丁只在 `dispatch` 里发生，且**顺序与用户动作一致**（一条 promise 链）。
 *
 * 两份状态、两种归宿，这条线不许模糊：
 * · `events` / `edges` / `groups` / `threads` = **内容的本地副本**，权威在调用方存的那一份
 *   （本项目 = `outline.json`）⇒ 每次内容动作发一条补丁给 `onPatch`；
 * · `view`（视口、坐标、折叠）= **展示层投影** ⇒ **一个字节都不许发给 `onPatch`**，
 *   只经 `onViewStateChange` 报给调用方。
 *
 * ⚠️ 这一只文件里**没有**任何存储 API、任何 URL、任何领域字段名。
 * 它只知道三类角色名（`event` / `group` / `thread`）、那份 `CanvasSchema`、和 `messages` 那套措辞。
 */
import type {
  CanvasColumn, CanvasCommand, CanvasData, CanvasEdge, CanvasNodeData, CanvasNotice,
  CanvasPatch, CanvasPoint, CanvasReceipt, CanvasSchema, CanvasState, CanvasViewport, CanvasViewState,
} from '../types.ts'
import type { CanvasMessages } from '../messages.ts'
import { t } from '../messages.ts'
import { IDENTITY } from '../engine/viewportMath.ts'

/** 那一次写：由调用方注入（组件不 import 任何 api 文件，测试里塞一只假的）。 */
export type WritePatch = (patch: CanvasPatch) => Promise<CanvasReceipt>

interface StackItem {
  command: CanvasCommand
  landed: boolean
}

export class CanvasStore {
  private state: CanvasState

  readonly schema: CanvasSchema

  private messages: CanvasMessages | undefined

  private undoStack: StackItem[] = []

  private redoStack: StackItem[] = []

  private listeners = new Set<() => void>()

  /** 临时号 → 调用方起的真号。发补丁前都过一遍这张表（**编号的家只有一个**）。 */
  private aliases = new Map<string, string>()

  private queue: Promise<void> = Promise.resolve()

  notice: CanvasNotice | null = null

  dirty = false

  saving = false

  readOnly = false

  constructor(data: CanvasData, viewState?: CanvasViewState, messages?: CanvasMessages) {
    this.schema = data.schema
    this.messages = messages
    this.state = {
      events: data.events.map(cloneNode),
      edges: data.edges.map((edge) => ({ ...edge })),
      groups: data.groups.map(cloneNode),
      threads: data.threads.map(cloneNode),
      view: {
        viewport: viewState?.viewport ?? IDENTITY,
        positions: { ...(viewState?.positions ?? {}) },
        collapsed: { ...(viewState?.collapsed ?? {}) },
        grid: viewState?.grid ?? false,
      },
      selection: [],
    }
  }

  // ── 视图层唯一的读口 ──

  getState(): CanvasState {
    return this.state
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn)
    return () => { this.listeners.delete(fn) }
  }

  private emit(): void {
    this.listeners.forEach((fn) => fn())
  }

  setMessages(messages?: CanvasMessages): void {
    this.messages = messages
    this.emit()
  }

  setReadOnly(on: boolean): void {
    if (this.readOnly === on) return
    this.readOnly = on
    this.emit()
  }

  private setSelection(next: string[]): void {
    const cur = this.state.selection
    if (cur.length === next.length && cur.every((id, index) => id === next[index])) return
    this.state = { ...this.state, selection: next }
    this.emit()
  }

  select(id: string | null): void {
    this.setSelection(id ? [id] : [])
  }

  toggleSelected(id: string): void {
    const cur = this.state.selection
    this.setSelection(cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id])
  }

  selectMany(ids: string[]): void {
    const seen = new Set<string>()
    this.setSelection(ids.filter((id) => {
      if (seen.has(id)) return false
      seen.add(id)
      return true
    }))
  }

  deselect(id: string): void {
    this.setSelection(this.state.selection.filter((x) => x !== id))
  }

  isSelected(id: string): boolean {
    return this.state.selection.includes(id)
  }

  primarySelection(): string | null {
    const sel = this.state.selection
    return sel.length ? sel[sel.length - 1]! : null
  }

  resolveId(id: string): string {
    return this.aliases.get(id) ?? id
  }

  nodeById(id: string): CanvasNodeData | undefined {
    return this.state.events.find((n) => n.id === id)
      ?? this.state.groups.find((n) => n.id === id)
      ?? this.state.threads.find((n) => n.id === id)
  }

  /** 这一条属于哪一类 —— **角色名**，与调用方那三类叫什么无关。 */
  columnOf(id: string): CanvasColumn | null {
    if (this.state.events.some((n) => n.id === id)) return 'event'
    if (this.state.groups.some((n) => n.id === id)) return 'group'
    if (this.state.threads.some((n) => n.id === id)) return 'thread'
    return null
  }

  edgeById(id: string): CanvasEdge | undefined {
    return this.state.edges.find((edge) => edge.id === id)
  }

  isProvisional(id: string): boolean {
    return id.startsWith('tmp:')
  }

  // ── 视图层唯一的写口 ──

  dispatch(command: CanvasCommand, write?: WritePatch): Promise<void> {
    if (this.readOnly && command.content) {
      this.notice = { kind: 'refused', text: t('notice.readOnly', undefined, this.messages) }
      this.emit()
      return Promise.resolve()
    }
    command.apply(this.state)

    if (!command.content) {
      this.undoStack.push({ command, landed: true })
      this.redoStack = []
      this.emit()
      return Promise.resolve()
    }

    const item: StackItem = { command, landed: false }
    // 一条内容命令一个补丁都发不出去 ⇒ 不报「已写入」（那会让作者以为盘上也变了）
    if (!command.patchFor('apply').length) return Promise.resolve()

    this.undoStack.push(item)
    this.redoStack = []
    this.dirty = true
    this.saving = true
    this.emit()

    if (!write) {
      this.saving = false
      this.notice = { kind: 'refused', text: t('notice.noWrite', undefined, this.messages) }
      this.emit()
      return Promise.resolve()
    }

    this.queue = this.queue.then(() => this.persist(item, write))
    return this.queue
  }

  private async persist(item: StackItem, write: WritePatch): Promise<void> {
    let creates = 0
    for (const patch of item.command.patchFor('apply')) {
      // 「主新建」= 这条命令补丁序列里的第一个 create（`tempId` 指的就是它）
      const primary = patch.action === 'create' && creates++ === 0
      try {
        await this.land(item, patch, write, 'apply', primary)
      } catch (error) {
        const at = this.undoStack.indexOf(item)
        if (at >= 0) this.undoStack.splice(at, 1)
        item.command.revert(this.state)
        this.saving = false
        this.dirty = this.anyUnlanded()
        this.notice = { kind: 'refused', text: t('notice.detail', { detail: this.detailOf(error) }, this.messages) }
        this.emit()
        return
      }
    }
    item.landed = true
    this.saving = false
    this.dirty = this.anyUnlanded()
    this.notice = { kind: 'saved', text: t('notice.saved', { label: item.command.label }, this.messages) }
    this.emit()
  }

  /**
   * 一条补丁落地：发出去 → 接住新建回来的真号 → 再发它的后续补丁。
   *
   * 三次落地（首次、撤销、重做）共用这一处：`adopt` 与临时号改名只要有一处漏掉，
   * 本地那个号就与盘上的对不上 —— 之后每一次编辑都会带着一个已经不存在的号发出去。
   */
  private async land(
    item: StackItem, patch: CanvasPatch, write: WritePatch,
    phase: 'apply' | 'revert', primaryCreate: boolean
  ): Promise<void> {
    const sent = this.resolvePatch(patch)
    const receipt = await write(sent)
    if (sent.action === 'create' && item.command.adopt) item.command.adopt(receipt, this.state)
    // 临时号只认**这条命令的第一个 create**：一条动作里可能连着建好几件东西
    //（在边中间插一条 = 删旧边 + 建卡 + 两条新边），后面那几件的回执各自是它们自己的号，
    // 拿它们去改 `tempId` 的别名，会把"新卡"指到最后建出来的那条边上去。
    if (phase === 'apply' && sent.action === 'create' && primaryCreate && item.command.tempId) {
      const real = receipt.entry_id ?? item.command.tempId
      this.aliases.set(item.command.tempId, real)
      // 新建那一刻作者摆的坐标、按下的折叠、以及**当前选区**都挂在临时号上；
      // 换成真号时不跟着改，那张卡就会跳回布局算出来的位置、并且丢掉选中态。
      this.renameViewKeys(item.command.tempId, real)
    }
    await this.sendFollowUps(item.command, receipt, phase, write)
  }

  private async sendFollowUps(
    command: CanvasCommand, receipt: CanvasReceipt, phase: 'apply' | 'revert', write: WritePatch
  ): Promise<void> {
    if (!command.followUp) return
    for (const patch of command.followUp(receipt, phase)) {
      const sent = this.resolvePatch(patch)
      const followReceipt = await write(sent)
      // 后续补丁也可能**新建**东西（撤销删事件时要把边建回来）：它的真号同样得接住。
      if (sent.action === 'create' && command.adoptFollowUp) {
        command.adoptFollowUp(followReceipt, this.state)
      }
    }
  }

  private anyUnlanded(): boolean {
    return this.undoStack.some((entry) => entry.command.content && !entry.landed)
  }

  /**
   * 临时号换成真号时，把**挂在那个号上的展示层状态**一起改名。
   *
   * 为什么必须做：新建一张卡的那一刻，调用方会先给它一个临时号（`tmp:event:3`），
   * 作者摆的坐标、折叠态、以及"现在选中的是它"都记在这个号上；回执回来换成 `ev_004` 之后，
   * 若不做这次改名，表现是**卡一跳**（回到布局算的位置）、**选中丢了**（右上角那排动作消失），
   * 而这两件事都不报错 —— 作者只会觉得"新建之后画布怪怪的"。
   */
  private renameViewKeys(from: string, to: string): void {
    if (!from || from === to) return
    const { view } = this.state
    const positions = { ...view.positions }
    if (from in positions) {
      positions[to] = positions[from]!
      delete positions[from]
    }
    const collapsed = { ...view.collapsed }
    if (from in collapsed) {
      collapsed[to] = collapsed[from]!
      delete collapsed[from]
    }
    this.state = {
      ...this.state,
      view: { ...view, positions, collapsed },
      selection: this.state.selection.map((id) => (id === from ? to : id)),
    }
  }

  private detailOf(error: unknown): string {
    if (error instanceof Error && error.message) return error.message
    return t('notice.noReply', undefined, this.messages)
  }

  /**
   * 发出去之前把临时号换成调用方起的真号。
   * 归属标签（`groups` / `threads` 数组）和边的 `from_id` / `to_id` 里也要换。
   */
  private resolvePatch(patch: CanvasPatch): CanvasPatch {
    const next: CanvasPatch = { ...patch }
    if (patch.entry_id) next.entry_id = this.resolveId(patch.entry_id)
    const fields = { ...(patch.fields ?? {}) }
    delete fields.id
    for (const key of ['groups', 'threads']) {
      if (Array.isArray(fields[key])) {
        fields[key] = (fields[key] as unknown[]).map((id) => this.resolveId(String(id)))
      }
    }
    for (const key of ['from_id', 'to_id']) {
      if (typeof fields[key] === 'string') fields[key] = this.resolveId(fields[key] as string)
    }
    if (Object.keys(fields).length) next.fields = fields
    else delete next.fields
    return next
  }

  // ── 撤销 / 重做 ──

  undoBlocker(): string | null {
    const top = this.undoStack[this.undoStack.length - 1]
    if (!top) return t('undo.empty', undefined, this.messages)
    if (top.command.settled && !top.command.settled()) {
      return t('undo.unsettled', undefined, this.messages)
    }
    if (top.command.content && !top.landed) return t('undo.unlanded', undefined, this.messages)
    return null
  }

  canUndo(): boolean {
    return this.undoStack.length > 0 && !this.undoBlocker()
  }

  canRedo(): boolean {
    return this.redoStack.length > 0 && !this.undoBlocker()
  }

  undo(write?: WritePatch): Promise<void> {
    const blocker = this.undoBlocker()
    if (blocker) {
      this.notice = { kind: 'refused', text: blocker }
      this.emit()
      return Promise.resolve()
    }
    const item = this.undoStack.pop() as StackItem
    item.command.revert(this.state)
    this.redoStack.push(item)
    this.dirty = this.anyUnlanded() || item.command.content
    this.emit()

    const patches = item.command.patchFor('revert')
    if (!item.command.content || !patches.length || !write) return Promise.resolve()
    this.saving = true
    this.queue = this.queue.then(async () => {
      for (const patch of patches) {
        try {
          await this.land(item, patch, write, 'revert', false)
        } catch (error) {
          this.notice = {
            kind: 'refused',
            text: t('notice.undoFailed', { detail: this.detailOf(error) }, this.messages),
          }
        }
      }
      this.saving = false
      this.emit()
    })
    return this.queue
  }

  redo(write?: WritePatch): Promise<void> {
    const item = this.redoStack.pop()
    if (!item) return Promise.resolve()
    item.command.apply(this.state)
    this.undoStack.push(item)
    this.emit()
    const patches = item.command.patchFor('apply')
    if (!item.command.content || !patches.length || !write) return Promise.resolve()
    this.queue = this.queue.then(async () => {
      let creates = 0
      for (const patch of patches) {
        const primary = patch.action === 'create' && creates++ === 0
        try {
          // `land` 里那一步 `adopt` 是重做**必须**的：撤销已经把它删掉过一次，
          // 盘上这次重建回来又是新号 —— 不接住，本地就还挂着那个已经不存在的号。
          await this.land(item, patch, write, 'apply', primary)
        } catch (error) {
          this.notice = {
            kind: 'refused',
            text: t('notice.redoFailed', { detail: this.detailOf(error) }, this.messages),
          }
        }
      }
      this.emit()
    })
    return this.queue
  }

  // ── 只动展示层：视角不进撤销栈，坐标与折叠进 ──

  setViewport(viewport: CanvasViewport): void {
    this.state = { ...this.state, view: { ...this.state.view, viewport } }
    this.emit()
  }

  setViewState(view: CanvasViewState): void {
    this.state = { ...this.state, view: {
      viewport: view.viewport,
      positions: { ...view.positions },
      collapsed: { ...view.collapsed },
      grid: view.grid ?? false,
      unassignedOnly: view.unassignedOnly ?? false,
    } }
    this.emit()
  }

  /**
   * 网格底纹 = **纯视觉**：与视角同一个待遇 —— 不进撤销栈、不发补丁、不算脏。
   * 它不参与任何落点判定（吸附只有对齐那一套）。
   */
  setGrid(on: boolean): void {
    if ((this.state.view.grid ?? false) === on) return
    this.state = { ...this.state, view: { ...this.state.view, grid: on } }
    this.emit()
  }

  /**
   * 「只看待归组的」= **纯视觉**（与 `setGrid` 同一个待遇）：它只改"哪些卡淡一档"，
   * 不改一个字节的内容，也不进撤销栈 —— ⌘Z 撤的是作者对内容做过的动作，不是他在看什么。
   */
  setUnassignedOnly(on: boolean): void {
    if ((this.state.view.unassignedOnly ?? false) === on) return
    this.state = { ...this.state, view: { ...this.state.view, unassignedOnly: on } }
    this.emit()
  }

  positionOf(id: string): CanvasPoint | undefined {
    return this.state.view.positions[id]
  }

  isCollapsed(id: string): boolean {
    return !!this.state.view.collapsed[id]
  }

  viewState(): CanvasViewState {
    return this.state.view
  }

  moveLive(id: string, to: CanvasPoint): void {
    this.moveLiveMany({ [id]: to })
  }

  moveLiveMany(positions: Record<string, CanvasPoint>): void {
    this.state = {
      ...this.state,
      view: { ...this.state.view, positions: { ...this.state.view.positions, ...positions } },
    }
    this.emit()
  }

  dropManualPositions(ids: string[]): void {
    if (!ids.length) return
    const next = { ...this.state.view.positions }
    let changed = false
    for (const id of ids) {
      if (id in next) {
        delete next[id]
        changed = true
      }
    }
    if (!changed) return
    this.state = { ...this.state, view: { ...this.state.view, positions: next } }
    this.emit()
  }

  commitPayload(id: string, payload: Record<string, unknown>): void {
    const merge = (list: CanvasNodeData[]): CanvasNodeData[] =>
      list.map((node) => (node.id === id ? { ...node, payload: { ...(node.payload ?? {}), ...payload } } : node))
    this.state = {
      ...this.state,
      events: merge(this.state.events),
      groups: merge(this.state.groups),
      threads: merge(this.state.threads),
    }
    this.emit()
  }

  reload(data: CanvasData): void {
    this.state = {
      events: data.events.map(cloneNode),
      edges: data.edges.map((edge) => ({ ...edge })),
      groups: data.groups.map(cloneNode),
      threads: data.threads.map(cloneNode),
      view: this.state.view,
      selection: [],
    }
    this.undoStack = []
    this.redoStack = []
    this.dirty = false
    this.saving = false
    this.emit()
  }
}

/** 造一份本地副本：Store 里的东西不许与 props 里那一份共用引用。 */
function cloneNode(node: CanvasNodeData): CanvasNodeData {
  return {
    ...node,
    cells: { ...node.cells },
    groupIds: node.groupIds ? [...node.groupIds] : undefined,
    threadIds: node.threadIds ? [...node.threadIds] : undefined,
    payload: node.payload,
  }
}
