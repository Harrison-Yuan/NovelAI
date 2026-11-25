/**
 * 数据层 · 命令（命令模式 + 不可变快照）
 *
 * 铁律：**视图层一个动作都不许直接改状态**，它只能造一条命令交给 Store。
 * 每条命令自带三件事：
 * · `apply` 先把四张表**原样抄一份**（快照），再算新状态 —— `revert` 就是"把快照放回去"；
 * · `content` 说这次动的是**内容**还是只动画布。只有前者才发补丁、才算脏；后者（拖坐标、折叠）
 *   是展示层投影，本地可撤销、永不进内容；
 * · `patchFor(phase)` 给出这一次要发给调用方的那几格补丁 —— 按相位算，不是挂一条固定的。
 *
 * ⚠️ 这里**没有一格写着调用方的字段名**。发出去的 `collection` 与 `fields` 里的键全部取自
 * `CanvasSchema`，措辞取自 `messages`。于是同一只文件可以服务于"事件 + 分组 + 线"这套形状，
 * 也可以服务于别的三分类形状 —— 换的只是那份 schema。
 *
 * ⚠️ v3 的四类条目（事件 / 边 / 分组 / 线）各自的删法不同，因为引用方向不同：
 * · 删**事件** ⇒ 连带删掉所有指着它的边（否则就是指向不存在节点的边）；
 * · 删**分组** ⇒ 连带摘掉事件身上那条 `groupIds` 标签；
 * · 删**线** ⇒ 连带摘掉事件身上那条 `threadIds` 标签；
 * · 删**边** ⇒ 直接删。
 * 撤销"删分组 / 删线"要重建成**新号**，再把事件身上被摘掉的标签改回新号（`followUp`）——
 * 新号要等 `create` 的回执回来才知道，所以那一步只能跟在 create 后面发。
 */
import type {
  CanvasColumn, CanvasCommand, CanvasEdge, CanvasNodeData, CanvasPatch, CanvasPoint,
  CanvasPointMove, CanvasReceipt, CanvasSchema, CanvasState,
} from '../types.ts'
import type { CanvasMessages } from '../messages.ts'
import { t } from '../messages.ts'

/** 造一条命令要的两样：那份形状 + 那套措辞。都由组件的 props 传进来。 */
export interface CommandContext {
  schema: CanvasSchema
  messages?: CanvasMessages
}

/** 受影响面很小，就整片抄四张表（**不抄视图态**——撤销改文字不该把坐标也退回去，那是两件事）。 */
interface Snapshot {
  events: CanvasNodeData[]
  edges: CanvasEdge[]
  groups: CanvasNodeData[]
  threads: CanvasNodeData[]
}

function capture(state: CanvasState): Snapshot {
  return {
    events: [...state.events],
    edges: [...state.edges],
    groups: [...state.groups],
    threads: [...state.threads],
  }
}

function restore(state: CanvasState, snap: Snapshot): void {
  state.events = snap.events
  state.edges = snap.edges
  state.groups = snap.groups
  state.threads = snap.threads
}

const listOf = (state: CanvasState, column: CanvasColumn): CanvasNodeData[] =>
  column === 'event' ? state.events : column === 'group' ? state.groups : state.threads

/** 这一列发补丁时那个 `collection` 叫什么（**产地在 schema，不在这里**）。 */
const collectionOf = (ctx: CommandContext, column: CanvasColumn): string =>
  ctx.schema[column].collection

/** 这一列对作者叫什么：只进措辞，不进逻辑。 */
const nounOf = (ctx: CommandContext, column: CanvasColumn): string => ctx.schema[column].noun

/**
 * 把一条事件**重建回盘上**要交的格：九格文本 + 归属标签 + 标章。
 *
 * ⚠️ 这三样必须一次交齐。`cells` 结构上只装得下九格（`CanvasNodeData` 里
 * `groupIds` / `threadIds` / `payload.chapters` 都在它外面），所以只抄 `cells` 的重建
 * 会建出一张"内容与标签都对、归属与标章全空"的卡：撤销那一刻画布看着完好（状态是整片快照
 * 放回去的），下一次重新读数就少了标签与标章 —— 与 d9ae2e019 修掉的"只重建卡片、因果链整段
 * 消失"是同一个形状，那一刀修的是边，这里补上剩下三格。
 *
 * 空数组**不交**（交上去等于把那一格显式清空，而 `create` 那一侧本来就没有归属）。
 */
function rebuildEventFields(node: CanvasNodeData): Record<string, unknown> {
  return {
    ...node.cells,
    ...(node.groupIds?.length ? { groups: [...node.groupIds] } : {}),
    ...(node.threadIds?.length ? { threads: [...node.threadIds] } : {}),
    ...(node.chapters?.length ? { chapters: [...node.chapters] } : {}),
  }
}

/**
 * 改一格文本。空串是合法值（把一格清空与"没填过"在存储里是同一件事）。
 * ⚠️ 这条通路**不许**顺带改 `payload`：那一格是调用方的东西，只有调用方自己那扇门能翻。
 */
export function updateCell(
  ctx: CommandContext, column: CanvasColumn, id: string, key: string, text: string
): CanvasCommand {
  let snap: Snapshot | null = null
  let previous = ''
  const collection = collectionOf(ctx, column)
  return {
    label: t('cmd.updateCell', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      const found = listOf(state, column).find((node) => node.id === id)
      previous = found?.cells[key] ?? ''
      const edit = (list: CanvasNodeData[]): CanvasNodeData[] =>
        list.map((node) => (node.id === id ? { ...node, cells: { ...node.cells, [key]: text } } : node))
      state.events = edit(state.events)
      state.groups = edit(state.groups)
      state.threads = edit(state.threads)
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      const value = phase === 'apply' ? text : previous
      if (phase === 'revert' && !snap) return []
      return [{ collection, action: 'update', entry_id: id, fields: { [key]: value } }]
    },
  }
}

/**
 * 改一场戏的归属标签（`groupIds` = 属于哪些分组，`threadIds` = 落在哪些线）。
 * ⚠️ 只有**事件**有归属；`id` 不在事件表里时一个字节都不许动、也不许发补丁。
 */
export function setTags(
  ctx: CommandContext, attr: 'groupIds' | 'threadIds', id: string, values: string[]
): CanvasCommand {
  let snap: Snapshot | null = null
  let previous: string[] = []
  let found = false
  const next = [...values]
  const collection = collectionOf(ctx, 'event')
  const field = attr === 'groupIds' ? 'groups' : 'threads'
  return {
    label: t('cmd.setLanes', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      const row = state.events.find((node) => node.id === id)
      found = !!row
      if (!row) return
      previous = [...(row[attr] ?? [])]
      state.events = state.events.map((node) =>
        node.id === id ? { ...node, [attr]: [...next] } : node
      )
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (!found) return []
      if (phase === 'revert' && !snap) return []
      const labels = phase === 'apply' ? next : previous
      return [{ collection, action: 'update', entry_id: id, fields: { [field]: labels } }]
    },
  }
}

/** 一次改**一批**事件的归属（框选之后一起归到某分组 / 某线）。一批 = 一条撤销。 */
export function setTagsMany(
  ctx: CommandContext, attr: 'groupIds' | 'threadIds', changes: Array<{ id: string; values: string[] }>
): CanvasCommand {
  let snap: Snapshot | null = null
  let previous: Array<{ id: string; before: string[]; after: string[] }> = []
  const collection = collectionOf(ctx, 'event')
  const field = attr === 'groupIds' ? 'groups' : 'threads'
  return {
    label: t('cmd.setLanes', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      previous = []
      const wanted = new Map(changes.map((change) => [change.id, [...change.values]]))
      state.events = state.events.map((node) => {
        const next = wanted.get(node.id)
        if (!next) return node
        previous.push({ id: node.id, before: [...(node[attr] ?? [])], after: [...next] })
        return { ...node, [attr]: [...next] }
      })
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      return previous.map((item) => ({
        collection,
        action: 'update' as const,
        entry_id: item.id,
        fields: { [field]: [...(phase === 'apply' ? item.after : item.before)] },
      }))
    },
  }
}

/**
 * 新建一条（事件 / 分组 / 线）。
 * ⚠️ `id` 由调用方起：回执回来之前这条挂一个临时号，期间不许撤销它。
 * 归属标签不在这里带 —— 新建之后再 `setTags`，一次动作一件事。
 */
export function createNode(
  ctx: CommandContext, column: CanvasColumn, tempId: string, fields: Record<string, string>
): CanvasCommand {
  let real = ''
  const createFields = { ...fields }
  const collection = collectionOf(ctx, column)
  return {
    label: t('cmd.create', { noun: nounOf(ctx, column) }, ctx.messages),
    content: true,
    tempId,
    settled: () => !!real,
    adopt(receipt: CanvasReceipt, state: CanvasState) {
      real = receipt.entry_id ?? real
      const merged = receipt.node ?? {}
      const renamed = (list: CanvasNodeData[]): CanvasNodeData[] =>
        list.map((node) => (node.id === tempId ? { ...node, ...merged, id: real } : node))
      state.events = renamed(state.events)
      state.groups = renamed(state.groups)
      state.threads = renamed(state.threads)
    },
    apply(state) {
      const node: CanvasNodeData = { id: real || tempId, cells: createFields }
      if (column === 'event') state.events = [...state.events, node]
      else if (column === 'group') state.groups = [...state.groups, node]
      else state.threads = [...state.threads, node]
    },
    revert(state) {
      const id = real || tempId
      state.events = state.events.filter((node) => node.id !== id)
      state.groups = state.groups.filter((node) => node.id !== id)
      state.threads = state.threads.filter((node) => node.id !== id)
    },
    patchFor(phase) {
      if (phase === 'apply') return [{ collection, action: 'create', fields: { ...createFields } }]
      return real ? [{ collection, action: 'delete', entry_id: real }] : []
    },
  }
}

/**
 * 新建一条因果边（分叉 / 合入 / 主线）。
 * `main` = 是不是主线边（读者读的顺序）。主线边整体要构成单一路径，那条不变量由后端判。
 */
export function createEdge(
  ctx: CommandContext, tempId: string, from: string, to: string, main: boolean
): CanvasCommand {
  let real = ''
  // 边是四类条目之一，但没有自己的 schema 列（`CanvasSchema` 只有 event/group/thread），
  // 所以它的 `collection` 固定叫 'edges'（与 `deleteEdge` 同一处产地）。
  const collection = 'edges'
  return {
    label: t('cmd.create', { noun: '一条边' }, ctx.messages),
    content: true,
    tempId,
    settled: () => !!real,
    adopt(receipt: CanvasReceipt, state: CanvasState) {
      real = receipt.entry_id ?? real
      state.edges = state.edges.map((edge) => (edge.id === tempId ? { ...edge, id: real } : edge))
    },
    apply(state) {
      state.edges = [...state.edges, { id: real || tempId, from, to, main }]
    },
    revert(state) {
      const id = real || tempId
      state.edges = state.edges.filter((edge) => edge.id !== id)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return [{ collection, action: 'create', fields: { from_id: from, to_id: to, main } }]
      }
      return real ? [{ collection, action: 'delete', entry_id: real }] : []
    },
  }
}

/**
 * 在一条已有的因果边**中间**插一场戏（线上那枚「＋」）。
 *
 * 一次动作 = **一条撤销**：删掉原来那条边、建一张空卡、再建两条边把它夹在中间。
 * 拆成三次 `dispatch` 的话 ⌘Z 要按三次，而作者眼里这是"插了一条"。
 *
 * 补丁按后端能逐条吃下的顺序发：删旧边 → 建卡 → 建两条新边；
 * 撤销反过来：删两条新边 → 删卡 → 把旧边建回来（新号，靠 `adopt` 接住）。
 *
 * ⚠️ 本地号在 `apply` 里一律用**临时号**，回执回来由 `adopt` 换真号 ——
 * 撤销之后再重做时，别名表会把临时号指向这一次新建回来的真号（不能留上一次那个已删的）。
 * ⚠️ 三个新建的回执顺序是固定的（与 `patchFor('apply')` 里的 create 顺序一致），
 * `adopt` 按发送顺序认领。
 */
export function insertEventBetween(
  ctx: CommandContext,
  tempEventId: string,
  fields: Record<string, string>,
  spec: { from: string; to: string; main: boolean; tempLeftId: string; tempRightId: string }
): CanvasCommand {
  let snap: Snapshot | null = null
  let removed: CanvasEdge | null = null
  let localEvent = tempEventId
  let localLeft = spec.tempLeftId
  let localRight = spec.tempRightId
  /** 还没收到回执的那几个 create（按发送顺序）。空 = 这一条已经落定，可以撤销。 */
  let awaiting: Array<'event' | 'left' | 'right' | 'restored'> = []
  const collection = collectionOf(ctx, 'event')

  /** 把一个号换成真号：卡片本身、以及边的两端（新卡刚建出来时两端指的是它）。 */
  const rename = (state: CanvasState, from: string, to: string): void => {
    state.events = state.events.map((node) => (node.id === from ? { ...node, id: to } : node))
    state.edges = state.edges.map((edge) => ({
      ...edge,
      id: edge.id === from ? to : edge.id,
      from: edge.from === from ? to : edge.from,
      to: edge.to === from ? to : edge.to,
    }))
  }

  return {
    label: t('cmd.insertBetween', { noun: nounOf(ctx, 'event') }, ctx.messages),
    content: true,
    tempId: tempEventId,
    settled: () => awaiting.length === 0,
    apply(state) {
      snap = capture(state)
      // 重做时这里要回到临时号：上一次那三个真号已经被撤销删掉了
      localEvent = tempEventId
      localLeft = spec.tempLeftId
      localRight = spec.tempRightId
      removed = state.edges.find((edge) => edge.from === spec.from && edge.to === spec.to) ?? null
      if (removed) state.edges = state.edges.filter((edge) => edge.id !== removed!.id)
      state.events = [...state.events, { id: localEvent, cells: { ...fields } }]
      state.edges = [
        ...state.edges,
        { id: localLeft, from: spec.from, to: localEvent, main: spec.main },
        { id: localRight, from: localEvent, to: spec.to, main: spec.main },
      ]
      awaiting = ['event', 'left', 'right']
    },
    revert(state) {
      if (snap) restore(state, snap)
      awaiting = removed ? ['restored'] : []
    },
    adopt(receipt, state) {
      const kind = awaiting.shift()
      const fresh = receipt.entry_id
      if (!kind || !fresh) return
      if (kind === 'event') {
        rename(state, localEvent, fresh)
        localEvent = fresh
      } else if (kind === 'left') {
        rename(state, localLeft, fresh)
        localLeft = fresh
      } else if (kind === 'right') {
        rename(state, localRight, fresh)
        localRight = fresh
      } else if (removed) {
        // 撤销之后重建的那条旧边：本地按它原来的号换回新号
        rename(state, removed.id, fresh)
      }
    },
    patchFor(phase) {
      if (phase === 'apply') {
        const patches: CanvasPatch[] = []
        if (removed) patches.push({ collection: 'edges', action: 'delete', entry_id: removed.id })
        patches.push({ collection, action: 'create', fields: { ...fields } })
        patches.push({
          collection: 'edges', action: 'create',
          fields: { from_id: spec.from, to_id: localEvent, main: spec.main },
        })
        patches.push({
          collection: 'edges', action: 'create',
          fields: { from_id: localEvent, to_id: spec.to, main: spec.main },
        })
        return patches
      }
      const patches: CanvasPatch[] = [
        { collection: 'edges', action: 'delete', entry_id: localLeft },
        { collection: 'edges', action: 'delete', entry_id: localRight },
        { collection, action: 'delete', entry_id: localEvent },
      ]
      if (removed) {
        patches.push({
          collection: 'edges', action: 'create',
          fields: { from_id: removed.from, to_id: removed.to, main: removed.main },
        })
      }
      return patches
    },
  }
}

/** 粘贴进来的一条：九格 + 归属标签 + 落在哪（坐标是展示层，跟着命令一起挪）。
 *
 * ⚠️ 这里**没有** `chapters`，不是漏了：标章说的是"这一场已经写进了第几章"，
 * 而复制出来的那一场还一个字都没写。把它一起抄过去等于凭空多出一条
 * "第 3 章里有两场"的假账，而 agent 正是照着这条数它的因果图的。
 * （`groupIds` / `threadIds` 反过来是该抄的 —— 归属是哪一卷/哪条线，复制品仍在同一条线上。）
 */
export interface PasteEvent {
  tempId: string
  cells: Record<string, string>
  groupIds?: string[]
  threadIds?: string[]
  at?: CanvasPoint
}

/**
 * 粘贴一批事件（剪贴板里的是**内容 + 标签**，不含边）。
 *
 * 一次粘贴 = **一条撤销**：不管粘了几条，⌘Z 一次退干净。拆成 N 次 `createNode` 的话，
 * 粘十条就要按十次撤销。
 *
 * 标签随 `create` 一起交（`fields.groups` / `fields.threads`）：标签引的是**已有的**分组/线 id，
 * 粘贴不复制分组与线本身。分成"先建再改标签"两步的话，中途失败会留下一条没归属的残卡。
 * 坐标与选区是展示层：`apply` 里挂在临时号上，`adopt` 换真号时一起改名（与 Store 那一处同口径）。
 */
export function pasteEvents(ctx: CommandContext, items: PasteEvent[]): CanvasCommand {
  let snap: Snapshot | null = null
  /** 这一批当前用的号（临时号 → 真号，随回执逐个换）。 */
  let local = items.map((item) => item.tempId)
  /** 还没收到回执的那些（按发送顺序）。空 = 可以撤销。 */
  let awaiting: string[] = []
  const collection = collectionOf(ctx, 'event')

  /** 临时号换真号时，挂在它身上的坐标与选区一起换（与 `CanvasStore.renameViewKeys` 同口径）。 */
  const renameView = (state: CanvasState, from: string, to: string): void => {
    const positions = { ...state.view.positions }
    if (from in positions) {
      positions[to] = positions[from]!
      delete positions[from]
    }
    state.view = { ...state.view, positions }
    state.selection = state.selection.map((id) => (id === from ? to : id))
  }

  return {
    label: t('cmd.paste', { n: items.length }, ctx.messages),
    content: true,
    settled: () => awaiting.length === 0,
    apply(state) {
      snap = capture(state)
      local = items.map((item) => item.tempId)
      state.events = [
        ...state.events,
        ...items.map((item) => ({
          id: item.tempId,
          cells: { ...item.cells },
          groupIds: item.groupIds ? [...item.groupIds] : undefined,
          threadIds: item.threadIds ? [...item.threadIds] : undefined,
        })),
      ]
      const positions = { ...state.view.positions }
      for (const item of items) if (item.at) positions[item.tempId] = item.at
      state.view = { ...state.view, positions }
      awaiting = items.map((item) => item.tempId)
    },
    revert(state) {
      // 内容走快照；坐标与选区是展示层，快照不抄它们，这里把当次写进去的收回来
      if (snap) restore(state, snap)
      const positions = { ...state.view.positions }
      for (const id of local) delete positions[id]
      state.view = { ...state.view, positions }
      state.selection = state.selection.filter((id) => !local.includes(id))
      awaiting = []
    },
    adopt(receipt, state) {
      const from = awaiting.shift()
      const fresh = receipt.entry_id
      if (!from || !fresh) return
      state.events = state.events.map((node) => (node.id === from ? { ...node, id: fresh } : node))
      renameView(state, from, fresh)
      local = local.map((id) => (id === from ? fresh : id))
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return items.map((item) => ({
          collection,
          action: 'create' as const,
          fields: {
            ...item.cells,
            ...(item.groupIds?.length ? { groups: [...item.groupIds] } : {}),
            ...(item.threadIds?.length ? { threads: [...item.threadIds] } : {}),
          },
        }))
      }
      return local.map((id) => ({ collection, action: 'delete' as const, entry_id: id }))
    },
  }
}

/**
 * 删一条（事件 / 分组 / 线 / 边）。引用方向决定连带清理（见模块头）。
 * 撤销 = 重建成**新号**：删分组/线时把事件身上被摘的标签改回新号（`followUp`）；
 * 删事件时被连带删掉的边要**一起建回来**（`followUp` 建边、`adoptFollowUp` 接新号）——
 * 只重建卡片的话，因果链会在下一次重新读数时整段消失。
 */
export function deleteNode(ctx: CommandContext, column: CanvasColumn, id: string): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: CanvasNodeData | null = null
  let stripped: Array<{ id: string; values: string[] }> = []
  /** 这一条当前的号：撤销/重做会把它换成重建回来的新号，后续动作必须认新的那个。 */
  let liveId = id
  /** 这一轮 apply 摘的是哪个号的标签（撤销时按它换回新号）。 */
  let strippedFrom = id
  /** 删事件时被连带删掉的边（内容快照里有，盘上没有）。 */
  let cutEdges: CanvasEdge[] = []
  /** 这一轮 apply 删的是哪个号 —— 撤销时按它把边的两端换成新号。 */
  let cutFrom = id
  /** 撤销时要换新号的边，按 `followUp` 发出的顺序排队。 */
  let restoreQueue: CanvasEdge[] = []
  const collection = collectionOf(ctx, column)
  const attr = column === 'group' ? 'groupIds' : 'threadIds'
  const field = column === 'group' ? 'groups' : 'threads'
  return {
    label: t('cmd.delete', { noun: nounOf(ctx, column) }, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      const list = listOf(state, column)
      gone = list.find((node) => node.id === liveId) ?? null
      if (column === 'event') {
        cutFrom = liveId
        cutEdges = state.edges.filter((edge) => edge.from === liveId || edge.to === liveId)
        state.events = state.events.filter((node) => node.id !== liveId)
        // 删事件连带删所有指着它的边
        state.edges = state.edges.filter((edge) => edge.from !== liveId && edge.to !== liveId)
      } else if (column === 'group' || column === 'thread') {
        strippedFrom = liveId
        stripped = state.events
          .filter((node) => (node[attr] ?? []).includes(liveId))
          .map((node) => ({ id: node.id, values: [...(node[attr] ?? [])] }))
        const list2 = listOf(state, column)
        if (column === 'group') state.groups = list2.filter((node) => node.id !== liveId)
        else state.threads = list2.filter((node) => node.id !== liveId)
        state.events = state.events.map((node) =>
          (node[attr] ?? []).includes(liveId)
            ? { ...node, [attr]: (node[attr] ?? []).filter((v: string) => v !== liveId) }
            : node
        )
      }
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (phase === 'apply') return [{ collection, action: 'delete', entry_id: liveId }]
      if (!snap || !gone) return []
      return [{
        collection,
        action: 'create',
        // 事件要连标签与标章一起重建；分组/线没有这三格，交 `cells` 就够
        fields: column === 'event' ? rebuildEventFields(gone) : { ...gone.cells },
      }]
    },
    adopt(receipt, state) {
      const fresh = receipt.entry_id
      if (!fresh) return
      const previous = liveId
      liveId = fresh
      const rename = (list: CanvasNodeData[]): CanvasNodeData[] =>
        list.map((node) => (node.id === previous ? { ...node, id: fresh } : node))
      state.events = rename(state.events)
      state.groups = rename(state.groups)
      state.threads = rename(state.threads)
      // 分组/线重建成新号 ⇒ 别处事件身上那个旧标签也要改认新号
      if (column === 'group' || column === 'thread') {
        state.events = state.events.map((node) =>
          (node[attr] ?? []).includes(previous)
            ? {
                ...node,
                [attr]: (node[attr] ?? []).map((v: string) => (v === previous ? fresh : v)),
              }
            : node
        )
      }
      // 事件重建成新号 ⇒ 本地那些边的两端跟着改，否则边指向一个已经不在的号
      if (column === 'event') {
        state.edges = state.edges.map((edge) => ({
          ...edge,
          from: edge.from === previous ? fresh : edge.from,
          to: edge.to === previous ? fresh : edge.to,
        }))
      }
    },
    adoptFollowUp(receipt, state) {
      if (column !== 'event') return
      const edge = restoreQueue.shift()
      const fresh = receipt.entry_id
      if (!edge || !fresh) return
      state.edges = state.edges.map((item) => (item.id === edge.id ? { ...item, id: fresh } : item))
    },
    followUp(receipt, phase) {
      if (phase !== 'revert') return []
      if (column === 'event') {
        const fresh = receipt.entry_id
        if (!fresh || !cutEdges.length) return []
        restoreQueue = [...cutEdges]
        return cutEdges.map((edge) => ({
          collection: 'edges',
          action: 'create' as const,
          fields: {
            from_id: edge.from === cutFrom ? fresh : edge.from,
            to_id: edge.to === cutFrom ? fresh : edge.to,
            main: edge.main,
          },
        }))
      }
      if (column !== 'group' && column !== 'thread') return []
      const fresh = receipt.entry_id
      if (!fresh || !stripped.length) return []
      return stripped.map((item) => ({
        collection: collectionOf(ctx, 'event'),
        action: 'update' as const,
        entry_id: item.id,
        fields: { [field]: item.values.map((v) => (v === strippedFrom ? fresh : v)) },
      }))
    },
  }
}

/** 删一条边。 */
export function deleteEdge(ctx: CommandContext, id: string): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: CanvasEdge | null = null
  const collection = 'edges'
  return {
    label: t('cmd.delete', { noun: '一条边' }, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      gone = state.edges.find((edge) => edge.id === id) ?? null
      state.edges = state.edges.filter((edge) => edge.id !== id)
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (phase === 'apply') return [{ collection, action: 'delete', entry_id: id }]
      if (!snap || !gone) return []
      return [{ collection, action: 'create', fields: { from_id: gone.from, to_id: gone.to, main: gone.main } }]
    },
    adopt(receipt, state) {
      const fresh = receipt.entry_id
      if (!fresh) return
      state.edges = state.edges.map((edge) => (edge.id === id ? { ...edge, id: fresh } : edge))
    },
  }
}

/** 一次删掉**一批**事件（框选之后按一次 Delete）。一批 = 一条撤销，撤销按原位逐条重建。 */
export function deleteMany(ctx: CommandContext, ids: string[]): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: Array<{ node: CanvasNodeData; index: number }> = []
  let rebuild: string[] = []
  /** 这一批当前的号（撤销/重做会逐个换成重建回来的新号）。 */
  const liveIds = new Set(ids)
  /** 被连带删掉的边，以及它们的旧号 → 重建回来的新号。 */
  let cutEdges: CanvasEdge[] = []
  let renamed = new Map<string, string>()
  /** 撤销时边要等**所有卡片**都回来才建得出来（两端可能都在这一批里）。 */
  let edgesPending = false
  let restoreQueue: CanvasEdge[] = []
  const collection = collectionOf(ctx, 'event')
  return {
    label: t('cmd.delete', { noun: nounOf(ctx, 'event') }, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      gone = state.events.map((node, index) => ({ node, index })).filter((item) => liveIds.has(item.node.id))
      cutEdges = state.edges.filter((edge) => liveIds.has(edge.from) || liveIds.has(edge.to))
      state.events = state.events.filter((node) => !liveIds.has(node.id))
      state.edges = state.edges.filter((edge) => !liveIds.has(edge.from) && !liveIds.has(edge.to))
    },
    revert(state) {
      if (snap) restore(state, snap)
      rebuild = [...gone].sort((a, b) => a.index - b.index).map((item) => item.node.id)
      renamed = new Map()
      edgesPending = cutEdges.length > 0
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return gone.map((item) => ({ collection, action: 'delete' as const, entry_id: item.node.id }))
      }
      return [...gone].sort((a, b) => a.index - b.index).map((item) => ({
        collection, action: 'create' as const, fields: rebuildEventFields(item.node),
      }))
    },
    adopt(receipt, state) {
      const old = rebuild.shift()
      const fresh = receipt.entry_id
      if (!old || !fresh) return
      state.events = state.events.map((node) => (node.id === old ? { ...node, id: fresh } : node))
      liveIds.delete(old)
      liveIds.add(fresh)
      renamed.set(old, fresh)
      // 边的两端跟着换；另一端若还没回来，等它自己那一轮 adopt 再换
      state.edges = state.edges.map((edge) => ({
        ...edge,
        from: renamed.get(edge.from) ?? edge.from,
        to: renamed.get(edge.to) ?? edge.to,
      }))
    },
    adoptFollowUp(receipt, state) {
      const edge = restoreQueue.shift()
      const fresh = receipt.entry_id
      if (!edge || !fresh) return
      state.edges = state.edges.map((item) => (item.id === edge.id ? { ...item, id: fresh } : item))
    },
    followUp(_receipt, phase) {
      if (phase !== 'revert' || !edgesPending || rebuild.length) return []
      edgesPending = false
      restoreQueue = [...cutEdges]
      return cutEdges.map((edge) => ({
        collection: 'edges',
        action: 'create' as const,
        fields: {
          from_id: renamed.get(edge.from) ?? edge.from,
          to_id: renamed.get(edge.to) ?? edge.to,
          main: edge.main,
        },
      }))
    },
  }
}

// ── 以下只动展示层：`content: false` ⇒ 不发补丁、不进脏标记，但照样可撤销 ──

/** 挪位置（一条或一批）。坐标是**画布坐标系**里的量，进视图态，**永不被当成内容发出去**。 */
export function setPositions(moves: CanvasPointMove[]): CanvasCommand {
  return {
    label: t('cmd.setPosition'),
    content: false,
    apply(state) {
      const next = { ...state.view.positions }
      for (const move of moves) next[move.id] = move.to
      state.view.positions = next
    },
    revert(state) {
      const next = { ...state.view.positions }
      for (const move of moves) {
        if (move.from) next[move.id] = move.from
        else delete next[move.id]
      }
      state.view.positions = next
    },
    patchFor: () => [],
  }
}

/** 一键整理排版 = 把手动坐标整片清掉，布局自己算回来。 */
export function clearPositions(before: Record<string, CanvasPoint>): CanvasCommand {
  return {
    label: t('cmd.clearPositions'),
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

export function setCollapsed(id: string, before: boolean, to: boolean, messages?: CanvasMessages): CanvasCommand {
  return {
    label: t(to ? 'cmd.collapse' : 'cmd.expand', undefined, messages),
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

// 视角（平移/缩放）**没有命令**：它不进撤销栈 —— ⌘Z 要撤的是内容动作，不是"刚才看哪儿"。
