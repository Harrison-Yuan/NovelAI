/**
 * 数据层 · Store（画布这一次会话的唯一真值）
 *
 * 铁律的形状化：
 * · 视图层**只**读 `getState()` 画东西，**只**经 `dispatch()` 改东西；
 * · 引擎层（viewport / drag / layout / 裁切 / 键位）是纯函数，不含状态，谁都能拿去算；
 * · 发出补丁只在 `dispatch` 里发生，且**顺序与用户动作一致**（一条 promise 链）。
 *
 * 两份状态、两种归宿，这条线不许模糊：
 * · `sequence` / `lane` = **内容的本地副本**，权威在调用方存的那一份（本项目 = `outline.json`）
 *   ⇒ 每次内容动作发一条补丁给 `onPatch`；
 * · `view`（视口、坐标、折叠）= **展示层投影** ⇒ **一个字节都不许发给 `onPatch`**，
 *   只经 `onViewStateChange` 报给调用方（存哪儿是它的事）。
 *
 * ⚠️ 这一只文件里**没有**任何存储 API、任何 URL、任何领域字段名。
 * 它只知道两列的角色名（`sequence` / `lane`）、那份 `CanvasSchema`、和 `messages` 那套措辞。
 *
 * 落盘失败必须**回滚这一次动作**并把调用方那句话原样端出来。不回滚的后果是这一口最坏的一种：
 * 用户看见画布上有、存储里没有，下一次重新读数一刷新那一格自己消失，而没人跟他说过为什么
 * （"读不懂 ≠ 没有"那一族的老形状）。
 */
import type {
  CanvasColumn, CanvasCommand, CanvasData, CanvasNodeData, CanvasNotice, CanvasPatch,
  CanvasPoint, CanvasReceipt, CanvasSchema, CanvasState, CanvasViewport, CanvasViewState,
} from '../types.ts'
import type { CanvasMessages } from '../messages.ts'
import { t } from '../messages.ts'
import { IDENTITY } from '../engine/viewportMath.ts'

/** 那一次写：由调用方注入（组件不 import 任何 api 文件，测试里塞一只假的）。 */
export type WritePatch = (patch: CanvasPatch) => Promise<CanvasReceipt>

interface StackItem {
  command: CanvasCommand
  /** 这一次是否真的落上了（没落上的内容命令不许撤销，只能等它落完）。 */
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

  /** 只读那一档：内容命令一概不发（`dispatch` 里那一道闸是唯一判据，视图层的 disable 只是让它早点看得见）。 */
  readOnly = false

  constructor(data: CanvasData, viewState?: CanvasViewState, messages?: CanvasMessages) {
    this.schema = data.schema
    this.messages = messages
    this.state = {
      sequence: data.sequence.map(cloneNode),
      lane: data.lane.map(cloneNode),
      view: {
        viewport: viewState?.viewport ?? IDENTITY,
        positions: { ...(viewState?.positions ?? {}) },
        collapsed: { ...(viewState?.collapsed ?? {}) },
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

  /** 措辞换了（`messages` 是 props，随时可能变）：下一次造句子就用新的。 */
  setMessages(messages?: CanvasMessages): void {
    this.messages = messages
    this.emit()
  }

  /**
   * 只读那一档。
   *
   * 它**不是状态**（不进快照、不进撤销栈），是一条模式位：关掉之后内容命令一概不发。
   * 视图层那些 disable 只是让它早点看得见，真正的闸在这里 —— 两处都判就会有一天只关得上一处。
   */
  setReadOnly(on: boolean): void {
    if (this.readOnly === on) return
    this.readOnly = on
    this.emit()
  }

  /**
   * 换一片选区。**只在真的变了的时候通知**（`useStoreState` 靠对象身份判有没有变），
   * 否则一次 `pointermove` 里写一次同值选区就会让整棵树重画。
   */
  private setSelection(next: string[]): void {
    const cur = this.state.selection
    if (cur.length === next.length && cur.every((id, index) => id === next[index])) return
    // 选区既不是内容也不是布局：它不进撤销栈（撤销一次改字不该顺手改他选了哪一条）
    this.state = { ...this.state, selection: next }
    this.emit()
  }

  /** 单选：`null` = 清空（点空白、删完那一条之后）。 */
  select(id: string | null): void {
    this.setSelection(id ? [id] : [])
  }

  /** Shift / ⌘ 点选：已选就摘掉，没选就接到末尾（末尾 = 主选区）。 */
  toggleSelected(id: string): void {
    const cur = this.state.selection
    this.setSelection(cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id])
  }

  /** 框选：整片换掉（`additive` 那一支由调用方先拼好再交进来）。 */
  selectMany(ids: string[]): void {
    const seen = new Set<string>()
    this.setSelection(ids.filter((id) => {
      if (seen.has(id)) return false
      seen.add(id)
      return true
    }))
  }

  /** 某一条被删掉之后把它从选区里摘掉（其余的那几条还选着）。 */
  deselect(id: string): void {
    this.setSelection(this.state.selection.filter((x) => x !== id))
  }

  isSelected(id: string): boolean {
    return this.state.selection.includes(id)
  }

  /**
   * 主选区 = **最后一个被选中的**那一条。键盘（Tab / Enter / Delete / 方向键）与
   * 右上角那排动作认它 —— 多选时"删"仍然只删这一条，那排动作不替一批数据做主。
   */
  primarySelection(): string | null {
    const sel = this.state.selection
    return sel.length ? sel[sel.length - 1]! : null
  }

  resolveId(id: string): string {
    return this.aliases.get(id) ?? id
  }

  nodeById(id: string): CanvasNodeData | undefined {
    return this.state.sequence.find((n) => n.id === id) ?? this.state.lane.find((n) => n.id === id)
  }

  /** 这一行属于哪一列 —— **角色名**，与调用方那两列叫什么无关。 */
  columnOf(id: string): CanvasColumn | null {
    if (this.state.sequence.some((n) => n.id === id)) return 'sequence'
    if (this.state.lane.some((n) => n.id === id)) return 'lane'
    return null
  }

  /** 新建那条在回执回来之前挂的是临时号 —— 界面上要画成"还没落到盘上"那副样子。 */
  isProvisional(id: string): boolean {
    return id.startsWith('tmp:')
  }

  // ── 视图层唯一的写口 ──

  /**
   * 走一条命令。内容命令在本方法返回时**只是本地状态**，落盘在队列里排队；
   * 失败会回滚本地状态并把拒绝的那句话留在 `notice` 里。
   */
  dispatch(command: CanvasCommand, write?: WritePatch): Promise<void> {
    if (this.readOnly && command.content) {
      // 只读：本地状态一个字节都不动（动了就出现"画布上改了、盘上没改"那种骗人的形状）
      this.notice = { kind: 'refused', text: t('notice.readOnly', undefined, this.messages) }
      this.emit()
      return Promise.resolve()
    }
    command.apply(this.state)

    if (!command.content) {
      // 只动画布：进本地撤销栈，不发补丁、不置脏
      this.undoStack.push({ command, landed: true })
      this.redoStack = []
      this.emit()
      return Promise.resolve()
    }

    const item: StackItem = { command, landed: false }
    // ⚠️ 一条**内容命令**一个补丁都发不出去，只有两种来由，两种都**不许**报「已写入」：
    // · **那一条不在这张表里**（拖一张横道卡去改归属那种）：命令自己在 `apply` 里就什么都不改
    //   —— 所以这里也不回滚，回滚会把"本题就没动"又演成一次动作；
    // · **这一列本来没有这一格**（调用方没声明 `tagField`）：标签只活在画布上，本地照改、不发盘
    //   （那是"这一格不属于这份文件"，不是"这次没做成"）。
    // 两种都不该进撤销栈、不该举脏标记、更不该报一句「已写入」—— 那句话会让作者以为盘上也跟着变了。
    // 正常路径上这一支到不了（动作层各自有闸），它兜的是"闸漏了一处"。
    if (!command.patchFor('apply').length) return Promise.resolve()

    this.undoStack.push(item)
    this.redoStack = []
    this.dirty = true
    this.saving = true
    this.emit()

    if (!write) {
      // 没接到写口 = 这次改不会进存储。**必须说出来**，不许静默当成"保存好了"
      this.saving = false
      this.notice = { kind: 'refused', text: t('notice.noWrite', undefined, this.messages) }
      this.emit()
      return Promise.resolve()
    }

    this.queue = this.queue.then(() => this.persist(item, write))
    return this.queue
  }

  private async persist(item: StackItem, write: WritePatch): Promise<void> {
    for (const patch of item.command.patchFor('apply')) {
      const sent = this.resolvePatch(patch)
      try {
        const receipt = await write(sent)
        if (sent.action === 'create' && item.command.adopt) item.command.adopt(receipt, this.state)
        if (sent.action === 'create' && item.command.tempId) {
          this.aliases.set(item.command.tempId, receipt.entry_id ?? item.command.tempId)
        }
        if (receipt.shifted && Object.keys(receipt.shifted).length) this.applyShifted(receipt.shifted)
        await this.sendFollowUps(item.command, receipt, 'apply', write)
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
    this.notice = {
      kind: 'saved',
      text: t('notice.saved', { label: item.command.label }, this.messages),
    }
    this.emit()
  }

  /**
   * 一条命令的**后续补丁**（`followUp`）—— 只有"撤销删掉一卷"用它：
   * 新卷号是上一条 `create` 的产物，所以"把标签改回新号"只能在那之后发。
   */
  private async sendFollowUps(
    command: CanvasCommand, receipt: CanvasReceipt, phase: 'apply' | 'revert', write: WritePatch
  ): Promise<void> {
    if (!command.followUp) return
    for (const patch of command.followUp(receipt, phase)) {
      const sent = this.resolvePatch(patch)
      const extra = await write(sent)
      if (extra.shifted && Object.keys(extra.shifted).length) this.applyShifted(extra.shifted)
    }
  }

  private anyUnlanded(): boolean {
    return this.undoStack.some((entry) => entry.command.content && !entry.landed)
  }

  /**
   * 调用方那句拒绝**原样**端出来给用户看（409 的"先刷新"、400 的"是哪一格"都话里有话）；
   * 它一个字都没说时，才补上 `notice.noReply` 那一句 —— 不许留成空白横幅。
   */
  private detailOf(error: unknown): string {
    if (error instanceof Error && error.message) return error.message
    return t('notice.noReply', undefined, this.messages)
  }

  /**
   * 发出去之前把临时号换成调用方起的真号。
   *
   * ⚠️ 归属标签那一串里也要换：那里引的是**横道的 id**，用户新建一条横道的同时就把一行拖进去时，
   * 那串标签上还挂着临时号 —— 发出去就会多一条指向不存在的东西的标签（比拒收更坏，
   * 因为标签式归属 0/1/N 都合法，**接收那一头多半不校验**）。
   */
  private resolvePatch(patch: CanvasPatch): CanvasPatch {
    const next: CanvasPatch = { ...patch }
    if (patch.entry_id) next.entry_id = this.resolveId(patch.entry_id)
    const fields = { ...(patch.fields ?? {}) }
    // `id` 不归这条通路写（调用方不给），前端也不该发出去
    delete fields.id
    const tagField = this.schema.sequence.tagField
    if (tagField && Array.isArray(fields[tagField])) {
      fields[tagField] = (fields[tagField] as unknown[]).map((id) => this.resolveId(String(id)))
    }
    if (Object.keys(fields).length) next.fields = fields
    else delete next.fields
    return next
  }

  /**
   * `move` 的回执给出被挪那一段每一条的**新位置**，Store 按它重排，不自己算。
   *
   * 为什么非要按回执：中间那几条各挪了一格，前端按 pop 之前那份顺序算会差一格 ——
   * 顺序画错一格，用户看到的"下一步"就不是存储里的下一步。
   */
  private applyShifted(shifted: Record<string, number>): void {
    const wanted = new Map(Object.entries(shifted))
    const reorder = (list: CanvasNodeData[]): CanvasNodeData[] => {
      const touched = list.filter((node) => wanted.has(node.id))
      if (!touched.length) return list
      const rest = list.filter((node) => !wanted.has(node.id))
      const out = [...rest]
      const bySlot = [...touched].sort((a, b) => (wanted.get(a.id) ?? 0) - (wanted.get(b.id) ?? 0))
      for (const node of bySlot) out.splice(wanted.get(node.id) ?? out.length, 0, node)
      return out.length === list.length ? out : list
    }
    this.state = { ...this.state, sequence: reorder(this.state.sequence), lane: reorder(this.state.lane) }
  }

  // ── 撤销 / 重做 ──

  /**
   * 撤销做不做得成；做不成的**三种**都要说得出为什么，不许让 ⌘Z 静默失灵：
   * · 栈是空的；
   * · 栈顶那条的回执还没到（撤一个不知道有没有写进去的东西，撤完界面与存储各说一套）；
   * · 栈顶那条是内容命令、而它还没落上。
   *
   * ⚠️ 从前还有第四种「删掉一条横道撤不回来」（编号由调用方起、新号对不上旧号）——
   * 现在横道删除也走"重建成新号 + 把标签补回去"（`followUp`），于是那一条**消失了**，
   * 不是被放宽：它对应的那个"撤不回来"的事实已经不存在了。
   */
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
        const sent = this.resolvePatch(patch)
        try {
          const receipt = await write(sent)
          if (sent.action === 'create' && item.command.adopt) item.command.adopt(receipt, this.state)
          if (receipt.shifted) this.applyShifted(receipt.shifted)
          await this.sendFollowUps(item.command, receipt, 'revert', write)
        } catch (error) {
          // 撤销没写成 = 存储里仍是撤销前的样子，而本地已经撤了 ⇒ 这句必须让用户看见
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
      for (const patch of patches) {
        try {
          const receipt = await write(this.resolvePatch(patch))
          await this.sendFollowUps(item.command, receipt, 'apply', write)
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

  /** 平移与缩放：覆盖视角，**不**进撤销栈（理由见 `canvasCommands.ts` 末尾那段注释）。 */
  setViewport(viewport: CanvasViewport): void {
    this.state = { ...this.state, view: { ...this.state.view, viewport } }
    this.emit()
  }

  /**
   * 受控用法：调用方把整份视图态摆回来（"滚到第一条"、"重置视图"这类动作）。
   *
   * 与 `setViewport` 一样**不进撤销栈**：那两张栈装的是用户对内容做过的动作，
   * 不是"他刚才看哪儿、把东西摆成什么样"。
   */
  setViewState(view: CanvasViewState): void {
    this.state = { ...this.state, view: {
      viewport: view.viewport,
      positions: { ...view.positions },
      collapsed: { ...view.collapsed },
    } }
    this.emit()
  }

  positionOf(id: string): CanvasPoint | undefined {
    return this.state.view.positions[id]
  }

  isCollapsed(id: string): boolean {
    return !!this.state.view.collapsed[id]
  }

  /** 视图态导出来给调用方存（**永不进内容**）。 */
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
  moveLive(id: string, to: CanvasPoint): void {
    this.moveLiveMany({ [id]: to })
  }

  /** 一批实时位置：框选之后一起拖时**只通知一次**（逐条写会把整棵树重画 N 遍）。 */
  moveLiveMany(positions: Record<string, CanvasPoint>): void {
    this.state = {
      ...this.state,
      view: { ...this.state.view, positions: { ...this.state.view.positions, ...positions } },
    }
    this.emit()
  }

  /**
   * 丢掉这几条的手动坐标（**不进撤销栈**）：这是"这一次手势没有语义"的收尾。
   *
   * 两种来由：① 卷卡拖了一下但没换到别的位置 —— 它本来就没有"自由摆"这件事；
   * ② 小于 `CLICK_SLOP` 的那一下手抖已经把实时位置写进来了，那一次不该留下痕迹。
   */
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

  /**
   * 把某一条展开（跳转落进一条收起着的横道里的行时用）。
   * **不进撤销栈**：那是"看得见"的前提，不是作者对内容做的一次动作。
   */
  expandCollapsed(id: string): void {
    if (!this.state.view.collapsed[id]) return
    const next = { ...this.state.view.collapsed }
    delete next[id]
    this.state = { ...this.state, view: { ...this.state.view, collapsed: next } }
    this.emit()
  }

  /**
   * 调用方把某一行的 `payload` 换成新的一份（本项目 = 打完标之后按回执回写采纳态）。
   *
   * ⚠️ 它**不走 `dispatch`**：那一格的写入是调用方自己的另一扇门。
   * 把它混进内容补丁，"那一格"就有了两个家 —— 这里只做一件事：把已经落到那边去的读数
   * 重画进来。所以它不进撤销栈、不发补丁、也不算脏。
   */
  commitPayload(id: string, payload: Record<string, unknown>): void {
    const merge = (list: CanvasNodeData[]): CanvasNodeData[] =>
      list.map((node) => (node.id === id ? { ...node, payload: { ...(node.payload ?? {}), ...payload } } : node))
    this.state = { ...this.state, sequence: merge(this.state.sequence), lane: merge(this.state.lane) }
    this.emit()
  }

  /**
   * 重新读数（调用方刷新了 / 存储被别处改过之后）：栈清空，因为存储里那一份才是准。
   *
   * ⚠️ 视图态**保留**：视角与坐标是用户自己的东西，重新读一份内容不该把他摆的位置抹掉。
   */
  reload(data: CanvasData): void {
    this.state = {
      sequence: data.sequence.map(cloneNode),
      lane: data.lane.map(cloneNode),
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

/** 造一份本地副本：Store 里的东西不许与 props 里那一份共用引用（否则视图层能绕过 dispatch 改 props）。 */
function cloneNode(node: CanvasNodeData): CanvasNodeData {
  return { ...node, cells: { ...node.cells }, laneIds: [...node.laneIds], payload: node.payload }
}
