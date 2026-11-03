/**
 * 数据层 · 命令（命令模式 + 不可变快照，两样一起用）
 *
 * 铁律在这里的形状：**视图层一个动作都不许直接改状态**，它只能造一条命令交给 Store。
 * 每条命令自带三件事：
 * · `apply` 先把受影响的那三张列表**原样抄一份**（快照），再算新状态 ——
 *   于是 `revert` 就是"把快照放回去"，不需要为每种动作再写一条逆向逻辑（那最容易写歪）；
 * · `content` 说这次动的是**盘上的内容**还是只动画布。只有前者才落后端、才算脏、
 *   才会在失败时回滚；后者（拖坐标、折叠、缩放）是展示层投影，本地可撤销、永不进盘；
 * · `patchFor(phase)` 给出这一次要发给后端的那几格补丁 —— 按相位算，不是挂一条固定的。
 *
 * ⚠️ 两处"撤销不回来"必须说得出为什么，而不是让 ⌘Z 静默失灵：
 * · 新建那条**回执还没到**：撤一个不知道有没有写进盘的东西，撤完界面与盘各说一套；
 * · **删掉一卷**：卷的编号由后端起，撤销只能建出一卷新号，而指向它的那些标签得逐条重写 ——
 *   半吊子的"撤销"会让画布上的归属与盘上的不一致，那比不给撤销更坏。
 * 两条都由 `undoBlocker()` 端出一句人话，工具条上看得见。
 */
import type { CanvasCommand, CanvasKind, CanvasNode, MutableState, Point } from './outlineCanvas.types.ts'

const collectionOf = (kind: CanvasKind): 'events' | 'volumes' =>
  kind === 'event' ? 'events' : 'volumes'

/** 受影响面很小，就整片抄三张表：列表顺序与格子文本都在这里面（**不抄视图态**——
 *  撤销一次改文字不该把作者摆好的坐标也退回上一个版本，那是两件事）。 */
interface Snapshot {
  events: CanvasNode[]
  volumes: CanvasNode[]
}

function capture(state: MutableState): Snapshot {
  return { events: [...state.events], volumes: [...state.volumes] }
}

function restore(state: MutableState, snap: Snapshot): void {
  state.events = snap.events
  state.volumes = snap.volumes
}

const listOf = (state: MutableState, kind: CanvasKind): CanvasNode[] =>
  kind === 'event' ? state.events : state.volumes

/**
 * 改一格文本 —— 作者面唯一允许的"覆盖"。
 *
 * 空串是合法值：作者把一格清空，与"这一格没填过"在盘上是同一件事。
 * ⚠️ 这条通路**不许**顺带改 `adoption`：那一格的家在打标那枚按钮
 * （`POST /api/bible/entry/adoption`），后端 `outline_edit._reject_system_fields` 收到就报错。
 */
export function updateCell(kind: CanvasKind, id: string, key: string, text: string): CanvasCommand {
  let snap: Snapshot | null = null
  let previous = ''
  return {
    label: '改一格内容',
    content: true,
    apply(state) {
      snap = capture(state)
      const found = listOf(state, kind).find((node) => node.id === id)
      previous = found?.cells[key] ?? ''
      state.events = state.events.map((node) =>
        node.id === id ? { ...node, cells: { ...node.cells, [key]: text } } : node
      )
      state.volumes = state.volumes.map((node) =>
        node.id === id ? { ...node, cells: { ...node.cells, [key]: text } } : node
      )
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      const value = phase === 'apply' ? text : previous
      if (phase === 'revert' && !snap) return []
      return [{ collection: collectionOf(kind), action: 'update', entry_id: id, fields: { [key]: value } }]
    },
  }
}

/** 改一条事件的归属标签（拖进/拖出某一卷 = 改这个列表，**不是**改父子）。 */
export function setVolumes(id: string, inVolumes: string[]): CanvasCommand {
  let snap: Snapshot | null = null
  let previous: string[] = []
  const next = [...inVolumes]
  return {
    label: '改落在哪几卷',
    content: true,
    apply(state) {
      snap = capture(state)
      previous = [...(state.events.find((node) => node.id === id)?.inVolumes ?? [])]
      state.events = state.events.map((node) =>
        node.id === id ? { ...node, inVolumes: [...next] } : node
      )
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (phase === 'revert' && !snap) return []
      const labels = phase === 'apply' ? next : previous
      return [{ collection: 'events', action: 'update', entry_id: id, fields: { in_volumes: labels } }]
    },
  }
}

/**
 * 新建一条（事件或卷）。
 *
 * ⚠️ `id` 由后端起（`outline_edit.next_entry_id`）：回执回来之前这条在本地挂一个临时号，
 * 期间不许撤销它；它自己那一次写入在队列里排在最前，所以后面那些"指着临时号"的补丁
 * 由 Store 的别名表换成真号才发出（**两处排号迟早排出两个 `ev_004`**，编号的家只有一个）。
 *
 * `fields` 里只放**这一格声明过的键**（模型外的一律不发 —— 后端当场拒，而拒之前
 * 我们已经在请求体里造了一个没人认的键，那正是 N34 那本坏文件的形状）。
 */
export function createNode(
  kind: CanvasKind,
  tempId: string,
  fields: Record<string, string>,
  labels: string[] = [],
  at?: number
): CanvasCommand {
  let real = ''
  let index = 0
  const createFields = { ...fields }
  const blank: CanvasNode = {
    id: tempId, kind, cells: createFields, inVolumes: [...labels],
    adoption: 'pending', source: null,
  }
  return {
    label: kind === 'event' ? '新建一条事件' : '新建一卷',
    content: true,
    tempId,
    settled: () => !!real,
    adopt(receipt, state) {
      real = receipt.entry_id
      const renamed = (list: CanvasNode[]): CanvasNode[] =>
        list.map((node) => (node.id === tempId ? { ...node, id: real, adoption: receipt.adoption } : node))
      state.events = renamed(state.events)
      state.volumes = renamed(state.volumes)
      // 别的条目身上如果刚挂了这个临时号（作者手快，新建一卷的同时就拖了一条事件进去），一起换成真号
      const fix = (list: CanvasNode[]): CanvasNode[] =>
        list.map((node) => (node.inVolumes.includes(tempId)
          ? { ...node, inVolumes: node.inVolumes.map((v) => (v === tempId ? real : v)) }
          : node))
      state.events = fix(state.events)
    },
    apply(state) {
      const node = { ...blank, id: real || tempId }
      index = at === undefined ? state.events.length : Math.max(0, Math.min(at, state.events.length))
      if (kind === 'event') {
        state.events = [...state.events.slice(0, index), node, ...state.events.slice(index)]
      } else {
        state.volumes = [...state.volumes, node]
      }
    },
    revert(state) {
      const id = real || tempId
      state.events = state.events.filter((node) => node.id !== id)
      state.volumes = state.volumes.filter((node) => node.id !== id)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return [{ collection: collectionOf(kind), action: 'create', fields: createFields,
                  ...(at === undefined ? {} : { to_index: at }) }]
      }
      // 撤销一次新建 = 请盘上把它删掉；还没回执 ⇒ 盘上没有东西可删（`undoBlocker` 那一头拦着）
      return real ? [{ collection: collectionOf(kind), action: 'delete', entry_id: real }] : []
    },
  }
}

/**
 * 删一条。
 *
 * 事件：撤销能建回来（**内容一样、编号会变** —— 那可以接受，因为现跑过：
 * `in_volumes` 引的是**卷** id，没有任何下游坐标拿事件 id 当外键，
 * 这件事由后端那条 `test_nothing_downstream_uses_the_event_id_as_a_coordinate` 钉着，
 * 它一红，这里就必须跟着变严）。
 * 卷：撤销**不**给（见文件头那条 ⚠️）。
 */
export function deleteNode(kind: CanvasKind, id: string): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: CanvasNode | null = null
  let index = -1
  const stripped: Array<[string, string[]]> = []
  return {
    label: kind === 'event' ? '删掉一条事件' : '删掉一卷',
    content: true,
    revertible: kind === 'event',
    apply(state) {
      snap = capture(state)
      const list = listOf(state, kind)
      index = list.findIndex((node) => node.id === id)
      gone = index >= 0 ? list[index] : null
      stripped.length = 0
      if (kind === 'event') {
        state.events = list.filter((node) => node.id !== id)
      } else {
        state.volumes = list.filter((node) => node.id !== id)
        // 界面上先把这朵标签也摘掉，与后端 `unlinked` 那一步同形（不是"等刷新再看"）
        state.events = state.events.map((node) => {
          if (!node.inVolumes.includes(id)) return node
          stripped.push([node.id, [...node.inVolumes]])
          return { ...node, inVolumes: node.inVolumes.filter((v) => v !== id) }
        })
      }
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return [{ collection: collectionOf(kind), action: 'delete', entry_id: id }]
      }
      if (!snap || !gone || index < 0) return []
      const row = gone as CanvasNode
      const fields: Record<string, string> = { ...row.cells }
      return [{ collection: collectionOf(kind), action: 'create', fields, to_index: index }]
    },
    /** 撤销删事件之后盘上那一条是**新号**：本地这一条的 id 要跟着认回来，否则选区会指向一条不存在的。 */
    adopt(receipt, state) {
      const fresh = receipt.entry_id
      state.events = state.events.map((node) => (node.id === id ? { ...node, id: fresh } : node))
      state.volumes = state.volumes.map((node) => (node.id === id ? { ...node, id: fresh } : node))
    },
  }
}

/**
 * 挪位置 = 改**列表顺序**（那本身就是叙事顺序）。
 *
 * ⚠️ 没有、也不许新增 `order` 这一格：本体那天刻意不存它 ——
 * 存了就会有一天"字段说 3、位置在 5"两个答案同时在场（N46 同一形状）。
 * 回执里的 `shifted` 给出每一条的新位置，Store 用它校正，不自己算。
 */
export function moveNode(kind: CanvasKind, id: string, to: number): CanvasCommand {
  let snap: Snapshot | null = null
  let from = -1
  let target = to
  return {
    label: '挪叙事顺序',
    content: true,
    apply(state) {
      snap = capture(state)
      const list = listOf(state, kind)
      from = list.findIndex((node) => node.id === id)
      if (from < 0) return
      target = Math.max(0, Math.min(to, list.length - 1))
      const next = [...list]
      const [row] = next.splice(from, 1)
      next.splice(target, 0, row)
      if (kind === 'event') state.events = next
      else state.volumes = next
    },
    revert(state) {
      if (snap) restore(state, snap)
      target = from
    },
    patchFor(phase) {
      if (from < 0) return []
      const where = phase === 'apply' ? target : from
      return [{ collection: collectionOf(kind), action: 'move', entry_id: id, to_index: where }]
    },
  }
}

// ── 以下三条只动展示层：`content: false` ⇒ 不落后端、不进脏标记，但照样可撤销 ──

/**
 * 拖动一个节点。
 *
 * ⚠️ 这里的坐标是**画布坐标系**里的量：视图层交给 Store 之前，屏幕位移已经由
 * `dragMath.dragTo` 除过当前 `scale`。这一格存 localStorage，**永不进 `outline.json`**。
 */
export function setPosition(id: string, from: Point | undefined, to: Point): CanvasCommand {
  return {
    label: '挪画布上的位置',
    content: false,
    apply(state) {
      state.view.positions = { ...state.view.positions, [id]: to }
    },
    revert(state) {
      const next = { ...state.view.positions }
      if (from) next[id] = from
      else delete next[id]
      state.view.positions = next
    },
    patchFor: () => [],
  }
}

/**
 * 一键整理排版 = **把手动坐标整片清掉**，布局自己算回来。
 *
 * ⚠️ 注意它做的事是"丢掉投影"，不是"重排内容"：列表顺序一个字节都不动，
 * 所以它 `content: false`、不落后端、可以撤销（作者摆好的位置是他自己的东西，
 * 一键毁掉却不给退路，那是把画布变成一台只会覆写的机器）。
 */
export function clearPositions(before: Record<string, Point>): CanvasCommand {
  return {
    label: '一键整理排版',
    content: false,
    apply(state) {
      state.view = { ...state.view, positions: {} }
    },
    revert(state) {
      state.view = { ...state.view, positions: { ...before } }
    },
    patchFor: () => [],
  }
}

export function setCollapsed(id: string, before: boolean, to: boolean): CanvasCommand {
  return {
    label: to ? '收起这一条' : '展开这一条',
    content: false,
    apply(state) {
      state.view.collapsed = { ...state.view.collapsed, [id]: to }
    },
    revert(state) {
      state.view.collapsed = { ...state.view.collapsed, [id]: before }
    },
    patchFor: () => [],
  }
}

// 视角（平移/缩放）**没有命令**：它不进撤销栈 —— ⌘Z 要撤的是作者对大纲做过的动作，
// 不是"他刚才看哪儿"。把视角混进那张栈，作者按三次 ⌘Z 会有两次花在滚世界上，
// 而他会以为内容被撤销了。所以走 `store.setViewport` 那一只直接覆盖视图态的口。
