/**
 * 数据层 · Store（画布这一次会话的唯一真值）
 *
 * 铁律的形状化：
 * · 视图层**只**读 `getState()` 画东西，**只**经 `dispatch()` 改东西；
 * · 引擎层（viewport / drag / layout / 裁切）是纯函数，不含状态，谁都能拿去算；
 * · 落盘只在 `dispatch` 里发生，且**顺序与作者动作一致**（一条 promise 链）。
 *
 * 两份状态、两种归宿，这条线不许模糊：
 * · `events` / `volumes` / `cellLabels` = **内容的本地副本**，权威是 `outline.json`
 *   （作者 2026-11-03 裁的：「大纲的真值只住 outline.json，md 只是伴生产物」）⇒ 每次内容动作发一条补丁；
 * · `view`（视口、坐标、折叠）= **展示层投影**，只住 localStorage ⇒ 一个字节都不许往外发。
 *
 * ⚠️ 落盘失败必须**回滚这一次动作**并把后端那句话原样端出来。不回滚的后果是这一口最坏的一种：
 * 作者看见画布上有、盘上没有，下一次 `GET` 一刷新那一格自己消失，而没人跟他说过为什么
 * （"读不懂 ≠ 没有"那一族的老形状）。
 */
import type {
  CanvasCommand, CanvasKind, CanvasNode, CanvasViewState, EntryPatch, EntryPatchReceipt,
  MutableState, Point, Viewport, OutlineView,
} from './outlineCanvas.types.ts'
import type { EntryAdoption } from '../../../lib/entryAdoption'
import { IDENTITY } from './viewportMath.ts'
import { openView } from './projection.ts'

/** 画布要的那一次写：由调用方注入（视图层不 import api 文件，测试里塞一只假的）。 */
export type WriteEntry = (patch: EntryPatch) => Promise<EntryPatchReceipt>
/** 打标那枚按钮要的那一次写（后端只有 `POST /bible/entry/adoption` 这一扇门能翻那一格）。 */
export type WriteAdoption = (entryId: string, to: 'approved' | 'pending') => Promise<void>

interface StoreNotice {
  kind: 'saved' | 'refused'
  text: string
}

interface StackItem {
  command: CanvasCommand
  /** 这一次是否真的落到了盘上（没落上的内容命令不许撤销，只能等它落完）。 */
  landed: boolean
}

const EMPTY_VIEW: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  missing_cells: [],
  events: [],
  volumes: [],
  unknown_keys: [],
  event_count: 0,
  volume_count: 0,
  pending_count: 0,
  cell_labels: { events: [], volumes: [] },
}

export class OutlineCanvasStore {
  private state: MutableState

  private undoStack: StackItem[] = []

  private redoStack: StackItem[] = []

  private listeners = new Set<() => void>()

  /** 临时号 → 后端起的真号。发补丁前都过一遍这张表（**编号的家只有一个**）。 */
  private aliases = new Map<string, string>()

  private queue: Promise<void> = Promise.resolve()

  notice: StoreNotice | null = null

  dirty = false

  saving = false

  constructor(view: OutlineView | null | undefined, stored?: Partial<CanvasViewState>) {
    const opened = openView(view ?? EMPTY_VIEW)
    this.state = {
      events: opened.events,
      volumes: opened.volumes,
      cellLabels: opened.cellLabels,
      view: {
        viewport: stored?.viewport ?? IDENTITY,
        positions: stored?.positions ?? {},
        collapsed: stored?.collapsed ?? {},
      },
      selection: null,
    }
  }

  // ── 视图层唯一的读口 ──

  getState(): MutableState {
    return this.state
  }

  subscribe(fn: () => void): () => void {
    this.listeners.add(fn)
    return () => { this.listeners.delete(fn) }
  }

  private emit(): void {
    this.listeners.forEach((fn) => fn())
  }

  select(id: string | null): void {
    if (this.state.selection === id) return
    // 选区既不是内容也不是布局：它不进撤销栈（撤销一次改字不该顺手改他选了哪一条）
    this.state = { ...this.state, selection: id }
    this.emit()
  }

  resolveId(id: string): string {
    return this.aliases.get(id) ?? id
  }

  nodeById(id: string): CanvasNode | undefined {
    return this.state.events.find((n) => n.id === id) ?? this.state.volumes.find((n) => n.id === id)
  }

  kindOf(id: string): CanvasKind | null {
    if (this.state.events.some((n) => n.id === id)) return 'event'
    if (this.state.volumes.some((n) => n.id === id)) return 'volume'
    return null
  }

  /** 新建那条在回执回来之前挂的是临时号 —— 界面上要画成"还没落到盘上"那副样子。 */
  isProvisional(id: string): boolean {
    return id.startsWith('tmp:')
  }

  // ── 视图层唯一的写口 ──

  /**
   * 走一条命令。内容命令在本方法返回时**只是本地状态**，落盘在队列里排队；
   * 失败会回滚本地状态并把后端那句拒绝留在 `notice` 里。
   */
  dispatch(command: CanvasCommand, write?: WriteEntry): Promise<void> {
    command.apply(this.state)

    if (!command.content) {
      // 只动画布：进本地撤销栈，不落后端、不置脏
      this.undoStack.push({ command, landed: true })
      this.redoStack = []
      this.emit()
      return Promise.resolve()
    }

    const item: StackItem = { command, landed: false }
    this.undoStack.push(item)
    this.redoStack = []
    this.dirty = true
    this.saving = true
    this.emit()

    if (!write) {
      // 没接到写口 = 这次改不会进盘。**必须说出来**，不许静默当成"保存好了"
      this.saving = false
      this.notice = { kind: 'refused', text: '这次改动没落盘：画布没接到写通路' }
      this.emit()
      return Promise.resolve()
    }

    this.queue = this.queue.then(() => this.persist(item, write))
    return this.queue
  }

  private async persist(item: StackItem, write: WriteEntry): Promise<void> {
    for (const patch of item.command.patchFor('apply')) {
      const sent = this.resolvePatch(patch)
      try {
        const receipt = await write(sent)
        if (sent.action === 'create' && item.command.adopt) item.command.adopt(receipt, this.state)
        if (sent.action === 'create' && item.command.tempId) {
          this.aliases.set(item.command.tempId, receipt.entry_id)
        }
        if (Object.keys(receipt.shifted ?? {}).length) this.applyShifted(receipt.shifted)
      } catch (error) {
        const at = this.undoStack.indexOf(item)
        if (at >= 0) this.undoStack.splice(at, 1)
        item.command.revert(this.state)
        this.saving = false
        this.dirty = this.anyUnlanded()
        this.notice = { kind: 'refused', text: reasonOf(error) }
        this.emit()
        return
      }
    }
    item.landed = true
    this.saving = false
    this.dirty = this.anyUnlanded()
    this.notice = { kind: 'saved', text: `${item.command.label}：已写进大纲` }
    this.emit()
  }

  private anyUnlanded(): boolean {
    return this.undoStack.some((entry) => entry.command.content && !entry.landed)
  }

  /**
   * 发出去之前把临时号换成后端起的真号。
   *
   * ⚠️ `in_volumes` 里也要换：那里引的是**卷 id**，作者新建一卷的同时就把一条事件拖进去时,
   * 那串标签上还挂着临时号 —— 发出去盘上就会多一条指向不存在的东西的标签（比拒收更坏，
   * 因为后端**不校验标签**：归属是标签式的，0/1/N 都合法）。
   */
  private resolvePatch(patch: EntryPatch): EntryPatch {
    const next: EntryPatch = { ...patch }
    if (patch.entry_id) next.entry_id = this.resolveId(patch.entry_id)
    const fields = { ...(patch.fields ?? {}) }
    // `id` 不归这条通路写（后端 `editable_fields` 里没有它），前端也不该发出去
    delete fields.id
    if (Array.isArray(fields.in_volumes)) {
      fields.in_volumes = fields.in_volumes.map((id) => this.resolveId(String(id)))
    }
    if (Object.keys(fields).length) next.fields = fields
    else delete next.fields
    return next
  }

  /**
   * `move` 的回执给出被挪那一段每一条的**新位置**，Store 按它重排，不自己算。
   *
   * 为什么非要按回执：中间那几条各挪了一格，前端按 pop 之前那份顺序算会差一格 ——
   * 顺序画错一格，作者看到的"下一步"就不是盘上的下一步（后端那条
   * `test_the_move_receipt_hands_out_every_position_that_shifted` 钉的是同一件事的另一头）。
   */
  private applyShifted(shifted: Record<string, number>): void {
    const wanted = new Map(Object.entries(shifted))
    const reorder = (list: CanvasNode[]): CanvasNode[] => {
      const touched = list.filter((node) => wanted.has(node.id))
      if (!touched.length) return list
      const rest = list.filter((node) => !wanted.has(node.id))
      const out = [...rest]
      const bySlot = [...touched].sort((a, b) => (wanted.get(a.id) ?? 0) - (wanted.get(b.id) ?? 0))
      for (const node of bySlot) out.splice(wanted.get(node.id) ?? out.length, 0, node)
      return out.length === list.length ? out : list
    }
    this.state = { ...this.state, events: reorder(this.state.events), volumes: reorder(this.state.volumes) }
  }

  // ── 撤销 / 重做 ──

  /**
   * 撤销做不做得成；做不成的那**三种**都要说得出为什么，不许让 ⌘Z 静默失灵：
   * · 栈是空的；
   * · 栈顶那一条还没落到盘上（撤一个不知道有没有写进盘的东西，撤完界面与盘各说一套）；
   * · 栈顶是"删掉一卷"（卷号由后端起，撤销只能建出一卷新号，而被摘掉的那些标签对不上新号）。
   */
  undoBlocker(): string | null {
    const top = this.undoStack[this.undoStack.length - 1]
    if (!top) return '没有可撤销的动作了'
    if (top.command.settled && !top.command.settled()) {
      return '刚新建的那一条还没等到后端的回执 —— 等它落盘，或让它落盘之后再撤'
    }
    if (top.command.revertible === false) {
      return '删掉一卷不能撤销：卷的编号由后端起，撤销只能建出一卷新号，而刚才被摘掉的那些归属标签对不上新号'
    }
    if (top.command.content && !top.landed) return '这一次还没落到盘上，等它落完再撤'
    return null
  }

  canUndo(): boolean {
    return this.undoStack.length > 0 && !this.undoBlocker()
  }

  canRedo(): boolean {
    return this.redoStack.length > 0 && !this.undoBlocker()
  }

  undo(write?: WriteEntry): Promise<void> {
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
        const sent = this.resolvePatch(patch)
        try {
          const receipt = await write(sent)
          if (sent.action === 'create' && item.command.adopt) item.command.adopt(receipt, this.state)
          if (Object.keys(receipt.shifted ?? {}).length) this.applyShifted(receipt.shifted)
        } catch (error) {
          // 撤销没写成 = 盘上仍是撤销前的样子，而本地已经撤了 ⇒ 这句必须让作者看见
          this.notice = { kind: 'refused', text: '撤销没写成，画布上这一次先按撤掉显示：' + reasonOf(error) }
        }
      }
      this.saving = false
      this.emit()
    })
    return this.queue
  }

  redo(write?: WriteEntry): Promise<void> {
    const item = this.redoStack.pop()
    if (!item) return Promise.resolve()
    item.command.apply(this.state)
    this.undoStack.push(item)
    this.emit()
    const patches = item.command.patchFor('apply')
    if (!item.command.content || !patches.length || !write) return Promise.resolve()
    this.queue = this.queue.then(async () => {
      for (const patch of patches) {
        try {
          await write(this.resolvePatch(patch))
        } catch (error) {
          this.notice = { kind: 'refused', text: '重做没写成：' + reasonOf(error) }
        }
      }
      this.emit()
    })
    return this.queue
  }

  // ── 只动画布：视角不进撤销栈，坐标与折叠进 ──

  /** 平移与缩放：覆盖视角，**不**进撤销栈（理由见 `canvasCommands.setViewport` 那段注释）。 */
  setViewport(viewport: Viewport): void {
    this.state = { ...this.state, view: { ...this.state.view, viewport } }
    this.emit()
  }

  positionOf(id: string): Point | undefined {
    return this.state.view.positions[id]
  }

  isCollapsed(id: string): boolean {
    return !!this.state.view.collapsed[id]
  }

  /** 视图态导出来给 localStorage（`viewStorage.ts`）；这份东西**永不进 `outline.json`**。 */
  viewState(): CanvasViewState {
    return this.state.view
  }

  /**
   * 拖动**过程中**的实时位置：直接写视图态，不产生撤销项。
   *
   * 一次拖动只该是一条撤销（不是六十条 —— 60fps 下每帧一条，⌘Z 要按一分钟才退出这一次拖动）。
   * 松手时视图层再派发那条 `setPosition` 命令，`from` 取起手那一格，栈里于是只有一条。
   * 这仍然守铁律：改的是 Store，视图只是随后重画。
   */
  moveLive(id: string, to: Point): void {
    this.state = {
      ...this.state,
      view: { ...this.state.view, positions: { ...this.state.view.positions, [id]: to } },
    }
    this.emit()
  }

  /**
   * 打标（第 29 格那枚按钮）。
   *
   * ⚠️ 它**不走 `dispatch`**：那一格的写入是另一扇门（`POST /bible/entry/adoption`）。
   * 把采纳态混进内容命令，"作者批没批"就有了第二个家 —— 后端
   * `outline_edit._reject_system_fields` 收到 `adoption` 直接报错，拦的正是这件事。
   * 成功之后按回执回写那一条，不在前端假定"我送什么回来什么"。
   */
  async setAdoption(entryId: string, to: EntryAdoption, write: WriteAdoption): Promise<boolean> {
    // 那一扇门只认两个值（后端 `Literal["approved","pending"]`）。`null` 是"没记过"、
    // `undefined` 是"这条读路没交出这一格"，两个都不是一次**可写的动作** ——
    // 按下去会把一条本来 agent 读得到的条目收走而界面从没显示过它的状态
    //（`lib/entryAdoption.adoptionBlocked` 记的就是这一步）。
    // ⚠️ 这个收口放在数据层而不是组件里：判 pending 只有一个家（前端那条封条钉着）。
    if (to !== 'approved' && to !== 'pending') {
      this.notice = { kind: 'refused', text: '这一条的采纳态读不到：先刷新画布，别按这里点' }
      this.emit()
      return false
    }
    try {
      await write(entryId, to)
    } catch (error) {
      this.notice = { kind: 'refused', text: reasonOf(error) }
      this.emit()
      return false
    }
    const flip = (list: CanvasNode[]): CanvasNode[] =>
      list.map((node) => (node.id === entryId ? { ...node, adoption: to } : node))
    this.state = { ...this.state, events: flip(this.state.events), volumes: flip(this.state.volumes) }
    this.notice = {
      kind: 'saved',
      text: to === 'approved' ? '已采纳：这一条进 agent 可读范围' : '已退回待批：agent 读不到这一条',
    }
    this.emit()
    return true
  }

  /** 重新读数（作者切走又切回来 / 后端报了"先刷新"之后）：栈清空，因为盘上那一份才是准。 */
  reload(view: OutlineView, stored?: Partial<CanvasViewState>): void {
    const opened = openView(view)
    this.state = {
      events: opened.events,
      volumes: opened.volumes,
      cellLabels: opened.cellLabels,
      view: {
        viewport: stored?.viewport ?? this.state.view.viewport,
        positions: stored?.positions ?? this.state.view.positions,
        collapsed: stored?.collapsed ?? this.state.view.collapsed,
      },
      selection: null,
    }
    this.undoStack = []
    this.redoStack = []
    this.dirty = false
    this.saving = false
    this.emit()
  }
}

/** 后端那句拒绝**原样**给作者看（409 的"先刷新"、400 的"是哪一格"都话里有话）。 */
function reasonOf(error: unknown): string {
  if (error instanceof Error && error.message) return error.message
  return '这一次没写进去：后端没答上来。画布上看到的还不算数。'
}
