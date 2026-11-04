/**
 * 数据层 · 命令（命令模式 + 不可变快照，两样一起用）
 *
 * 铁律在这里的形状：**视图层一个动作都不许直接改状态**，它只能造一条命令交给 Store。
 * 每条命令自带三件事：
 * · `apply` 先把受影响的那两张表**原样抄一份**（快照），再算新状态 ——
 *   于是 `revert` 就是"把快照放回去"，不需要为每种动作再写一条逆向逻辑（那最容易写歪）；
 * · `content` 说这次动的是**内容**还是只动画布。只有前者才发补丁、才算脏、
 *   才会在失败时回滚；后者（拖坐标、折叠）是展示层投影，本地可撤销、永不进内容；
 * · `patchFor(phase)` 给出这一次要发给调用方的那几格补丁 —— 按相位算，不是命令身上挂一条固定的。
 *
 * ⚠️ 这里**没有一格写着调用方的字段名**。发出去的 `collection` 与 `fields` 里的键
 * 全部取自 `CanvasSchema`（`collection` / `tagField`），措辞全部取自 `messages`。
 * 于是同一只文件可以服务于"事件 + 卷"，也可以服务于别的两列形状 —— 换的只是那份 schema。
 *
 * ⚠️ 一处"撤销不回来"必须说得出为什么，而不是让 ⌘Z 静默失灵：
 * · 新建那条**回执还没到**：撤一个不知道有没有写进去的东西，撤完界面与存储各说一套。
 * 由 `undoBlocker()` 端出一句人话，工具条上看得见。
 *
 * ⚠️ 「删掉一条横道」从前也在这张"撤不回来"的名单里（编号由调用方起、指向它的标签得逐条重写）。
 * 现在不在了，但不是放宽：`deleteNode` 重建成新号之后用 `followUp` 把标签一条条改回去，
 * 于是"撤销"真的成立 —— 一次点击删、⌘Z 一次退回来。
 */
import type {
  CanvasColumn, CanvasCommand, CanvasNodeData, CanvasPatch, CanvasPointMove, CanvasReceipt,
  CanvasSchema, CanvasState, CanvasPoint,
} from '../types.ts'
import type { CanvasMessages } from '../messages.ts'
import { t } from '../messages.ts'

/** 造一条命令要的两样：那份形状 + 那套措辞。都由组件的 props 传进来。 */
export interface CommandContext {
  schema: CanvasSchema
  messages?: CanvasMessages
}

/** 受影响面很小，就整片抄两张表：列表顺序与格子文本都在这里面（**不抄视图态**——
 *  撤销一次改文字不该把用户摆好的坐标也退回上一个版本，那是两件事）。 */
interface Snapshot {
  sequence: CanvasNodeData[]
  lane: CanvasNodeData[]
}

function capture(state: CanvasState): Snapshot {
  return { sequence: [...state.sequence], lane: [...state.lane] }
}

function restore(state: CanvasState, snap: Snapshot): void {
  state.sequence = snap.sequence
  state.lane = snap.lane
}

const listOf = (state: CanvasState, column: CanvasColumn): CanvasNodeData[] => state[column]

/** 这一列发补丁时那个 `collection` 叫什么（**产地在 schema，不在这里**）。 */
const collectionOf = (ctx: CommandContext, column: CanvasColumn): string =>
  ctx.schema[column].collection

/** 一行"挂在哪些横道上"在补丁里那个键叫什么（同上，本项目交 `in_volumes`）。 */
function tagFieldOf(ctx: CommandContext): string | undefined {
  return ctx.schema.sequence.tagField
}

/** 这一列对作者叫什么（'一条事件' / '一卷'）：只进措辞，不进逻辑。 */
const nounOf = (ctx: CommandContext, column: CanvasColumn): string => ctx.schema[column].noun

/**
 * 改一格文本。
 *
 * 空串是合法值：把一格清空与"这一格没填过"在存储里是同一件事。
 * ⚠️ 这条通路**不许**顺带改 `payload`：那一格是调用方的东西（本项目里它是采纳态），
 * 只有调用方自己那扇门能翻 —— 混进内容补丁就等于给它养出第二个家。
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
      state.sequence = edit(state.sequence)
      state.lane = edit(state.lane)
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
 * 改一行的归属标签（拖进/拖出某一条横道 = 改这个列表，**不是**改父子）。
 *
 * ⚠️ 只有**队列那一列**有归属；`id` 不在这张表里时**一个字节都不许动、也不许发补丁**。
 * 少了这道闸的形状很具体（作者真撞上过）：拖一张横道卡自己，视图层那条归属判断发出
 * `{collection:'events', entry_id:'vol_001', …}`，后端在 events 里找不到 `vol_001`，
 * 回一句「先刷新画布」—— 而画布上刚被拖的是**卷**，那句话把人指到了错的方向。
 * 若只让 `patchFor` 返回空、却照改本地，那就是更坏的另一种：画布上有归属、盘上没有，
 * 下一次重新读数那条标签自己消失（"读不懂 ≠ 没有"那一族）。
 */
export function setLanes(ctx: CommandContext, id: string, laneIds: string[]): CanvasCommand {
  let snap: Snapshot | null = null
  let previous: string[] = []
  /** 这一条到底在不在队列里：不在就什么都不做（`apply` 与 `patchFor` 共用这一个判据）。 */
  let found = false
  const next = [...laneIds]
  const collection = collectionOf(ctx, 'sequence')
  const tagField = tagFieldOf(ctx)
  return {
    label: t('cmd.setLanes', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      const row = state.sequence.find((node) => node.id === id)
      found = !!row
      if (!row) return
      previous = [...row.laneIds]
      state.sequence = state.sequence.map((node) =>
        node.id === id ? { ...node, laneIds: [...next] } : node
      )
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      // 不在队列里 ⇒ 没有可发的（横道卡不该有归属）
      if (!found) return []
      // 没声明 `tagField` = 调用方不要这一格：标签只活在画布上，**一个字节都不发**
      if (!tagField) return []
      if (phase === 'revert' && !snap) return []
      const labels = phase === 'apply' ? next : previous
      return [{ collection, action: 'update', entry_id: id, fields: { [tagField]: labels } }]
    },
  }
}

/**
 * 新建一行（两张表都行）。
 *
 * ⚠️ `id` 由调用方起：回执回来之前这条在本地挂一个临时号，期间不许撤销它；
 * 它自己那一次写入在队列里排在最前，所以后面那些"指着临时号"的补丁由 Store 的别名表
 * 换成真号才发出（**两处排号迟早排出两个同号**，编号的家只有一个）。
 *
 * `fields` 里只放**这份 schema 声明过的键**：没声明过的一律不发 ——
 * 调用方多半当场拒，而拒之前我们已经在请求体里造了一个没人认的键。
 */
export function createNode(
  ctx: CommandContext,
  column: CanvasColumn,
  tempId: string,
  fields: Record<string, string>,
  laneIds: string[] = [],
  at?: number
): CanvasCommand {
  let real = ''
  let index = 0
  const createFields = { ...fields }
  const collection = collectionOf(ctx, column)
  const tagField = tagFieldOf(ctx)
  const blank: CanvasNodeData = { id: tempId, cells: createFields, laneIds: [...laneIds] }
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
      state.sequence = renamed(state.sequence)
      state.lane = renamed(state.lane)
      // 别的行身上如果刚挂了这个临时号（手快，新建一条横道的同时就把一行拖了进去），一起换成真号
      if (column === 'lane') {
        state.sequence = state.sequence.map((node) => (node.laneIds.includes(tempId)
          ? { ...node, laneIds: node.laneIds.map((v) => (v === tempId ? real : v)) }
          : node))
      }
    },
    apply(state) {
      const node = { ...blank, id: real || tempId }
      index = at === undefined ? state.sequence.length : Math.max(0, Math.min(at, state.sequence.length))
      if (column === 'sequence') {
        state.sequence = [...state.sequence.slice(0, index), node, ...state.sequence.slice(index)]
      } else {
        state.lane = [...state.lane, node]
      }
    },
    revert(state) {
      const id = real || tempId
      state.sequence = state.sequence.filter((node) => node.id !== id)
      state.lane = state.lane.filter((node) => node.id !== id)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        const fields: Record<string, unknown> = { ...createFields }
        if (tagField && laneIds.length) fields[tagField] = [...laneIds]
        return [{
          collection,
          action: 'create',
          fields,
          ...(at === undefined ? {} : { to_index: at }),
        }]
      }
      // 撤销一次新建 = 请存储把它删掉；还没回执 ⇒ 那边没有东西可删（`undoBlocker` 那一头拦着）
      return real ? [{ collection, action: 'delete', entry_id: real }] : []
    },
  }
}

/**
 * 删一行（一条或一批）。
 *
 * 队列那一列：撤销能建回来（**内容一样、编号会变** —— 那可以接受，
 * 因为归属标签引的是**横道** id，没有任何下游东西拿队列行的 id 当外键；
 * 这件事在本项目由后端那条 `test_nothing_downstream_uses_the_event_id_as_a_coordinate` 钉着，
 * 它一红，这里就必须跟着变严）。
 *
 * 横道那一列：撤销 = **重建成新号 + 把别处身上的标签改回新号**（`followUp`）——
 * 新号要等回执回来才知道，所以"补标签"那一步只能跟在 create 后面发。
 * ⚠️ 这一条曾经是"撤销不回来、所以要按两下"；作者这一口要求"能点一次绝不点两次"，
 * 而办法不是去掉确认，是**让撤销真的成立**（见 `impact-surface` §三十五）。
 */
export function deleteNode(ctx: CommandContext, column: CanvasColumn, id: string): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: CanvasNodeData | null = null
  let index = -1
  /** 删横道时被摘掉的那些行（撤销要把标签补回去）—— `apply` 那一刻抄下来。 */
  let stripped: Array<{ id: string; laneIds: string[] }> = []
  const collection = collectionOf(ctx, column)
  const tagField = tagFieldOf(ctx)
  return {
    label: t('cmd.delete', { noun: nounOf(ctx, column) }, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      const list = listOf(state, column)
      index = list.findIndex((node) => node.id === id)
      gone = index >= 0 ? list[index] : null
      if (column === 'sequence') {
        state.sequence = list.filter((node) => node.id !== id)
      } else {
        stripped = state.sequence
          .filter((node) => node.laneIds.includes(id))
          .map((node) => ({ id: node.id, laneIds: [...node.laneIds] }))
        state.lane = list.filter((node) => node.id !== id)
        // 界面上先把这些标签也摘掉，与调用方那一步同形（不是"等刷新再看"）
        state.sequence = state.sequence.map((node) => (
          node.laneIds.includes(id) ? { ...node, laneIds: node.laneIds.filter((v) => v !== id) } : node
        ))
      }
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return [{ collection, action: 'delete', entry_id: id }]
      }
      if (!snap || !gone || index < 0) return []
      const row = gone as CanvasNodeData
      const fields: Record<string, unknown> = { ...row.cells }
      if (tagField && row.laneIds.length) fields[tagField] = [...row.laneIds]
      const back: CanvasPatch = { collection, action: 'create', fields }
      if (column === 'sequence') back.to_index = index
      return [back]
    },
    /** 撤销删除之后存储里那一条是**新号**：本地这一条（以及指向它的标签）要跟着认回来。 */
    adopt(receipt, state) {
      const fresh = receipt.entry_id
      if (!fresh) return
      const rename = (list: CanvasNodeData[]): CanvasNodeData[] =>
        list.map((node) => (node.id === id ? { ...node, id: fresh } : node))
      state.sequence = rename(state.sequence)
      state.lane = rename(state.lane)
      // 横道重建成新号 ⇒ 别处事件身上那个旧标签也要改认新号，否则画布上"归到一条不存在的横道"
      const remap = (list: CanvasNodeData[]): CanvasNodeData[] =>
        list.map((node) => (node.laneIds.includes(id)
          ? { ...node, laneIds: node.laneIds.map((v) => (v === id ? fresh : v)) }
          : node))
      state.sequence = remap(state.sequence)
    },
    /**
     * 撤销"删掉一卷"的最后一步：把那些被摘掉标签的行改回**新号**。
     *
     * ⚠️ 只有在 `adopt` 之后才拿得到新号（`create` 的回执），所以这件事不能写进
     * `patchFor('revert')` 那一批里 —— 那批是在发 create 之前就算好的。
     */
    followUp(receipt, phase) {
      if (phase !== 'revert' || column !== 'lane') return []
      const fresh = receipt.entry_id
      if (!fresh || !tagField || !stripped.length) return []
      return stripped.map((item) => ({
        collection: collectionOf(ctx, 'sequence'),
        action: 'update' as const,
        entry_id: item.id,
        fields: { [tagField]: item.laneIds.map((v) => (v === id ? fresh : v)) },
      }))
    },
  }
}

/**
 * 一次删掉**一批**（框选之后按一次 Delete）。
 *
 * 一批 = **一条撤销**：每条各发一个 `delete`，撤销时按**原位**逐条重建
 * （`to_index` 用当初那一格），重建回来的编号会变 —— 与单条删除同一套口径。
 */
export function deleteMany(ctx: CommandContext, ids: string[]): CanvasCommand {
  let snap: Snapshot | null = null
  let gone: Array<{ node: CanvasNodeData; index: number }> = []
  /** 撤销时重建的顺序（与 `patchFor('revert')` 发出的顺序一致，`adopt` 按它认新号）。 */
  let rebuild: string[] = []
  const collection = collectionOf(ctx, 'sequence')
  const tagField = tagFieldOf(ctx)
  const wanted = new Set(ids)
  return {
    label: t('cmd.delete', { noun: nounOf(ctx, 'sequence') }, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      gone = state.sequence
        .map((node, index) => ({ node, index }))
        .filter((item) => wanted.has(item.node.id))
      state.sequence = state.sequence.filter((node) => !wanted.has(node.id))
    },
    revert(state) {
      if (snap) restore(state, snap)
      rebuild = [...gone].sort((a, b) => a.index - b.index).map((item) => item.node.id)
    },
    patchFor(phase) {
      if (phase === 'apply') {
        return gone.map((item) => ({ collection, action: 'delete' as const, entry_id: item.node.id }))
      }
      return [...gone]
        .sort((a, b) => a.index - b.index)
        .map((item) => {
          const fields: Record<string, unknown> = { ...item.node.cells }
          if (tagField && item.node.laneIds.length) fields[tagField] = [...item.node.laneIds]
          return { collection, action: 'create' as const, fields, to_index: item.index }
        })
    },
    /** 重建回来的每一条都是新号：按**发出顺序**一条一条认回来。 */
    adopt(receipt, state) {
      const old = rebuild.shift()
      const fresh = receipt.entry_id
      if (!old || !fresh) return
      state.sequence = state.sequence.map((node) => (node.id === old ? { ...node, id: fresh } : node))
    },
  }
}

/**
 * 一次改**一批**行的归属（框选之后拖进一张横道卡 / 拖进「没归属」道）。
 *
 * 一批 = **一条撤销**：每条各发一个 `update`，只是标签那一格。
 */
export function setLanesMany(
  ctx: CommandContext, changes: Array<{ id: string; laneIds: string[] }>
): CanvasCommand {
  let snap: Snapshot | null = null
  /** 每一行的"改前 / 改后"：`apply` 那一刻抄下来，两个相位各取一边。 */
  let previous: Array<{ id: string; before: string[]; after: string[] }> = []
  const collection = collectionOf(ctx, 'sequence')
  const tagField = tagFieldOf(ctx)
  return {
    label: t('cmd.setLanes', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      previous = []
      const wanted = new Map(changes.map((change) => [change.id, [...change.laneIds]]))
      state.sequence = state.sequence.map((node) => {
        const next = wanted.get(node.id)
        if (!next) return node
        previous.push({ id: node.id, before: [...node.laneIds], after: [...next] })
        return { ...node, laneIds: [...next] }
      })
    },
    revert(state) {
      if (snap) restore(state, snap)
    },
    patchFor(phase) {
      if (!tagField) return []
      return previous.map((item) => ({
        collection,
        action: 'update' as const,
        entry_id: item.id,
        fields: { [tagField]: [...(phase === 'apply' ? item.after : item.before)] },
      }))
    },
  }
}

/**
 * 挪位置 = 改**列表顺序**（那本身就是这一列的顺序）。
 *
 * ⚠️ 没有、也不许新增 `order` 这一格：顺序是列表位置，存了就会有一天
 * "字段说 3、位置在 5"两个答案同时在场。
 * 回执里的 `shifted` 给出每一条的新位置，Store 用它校正，不自己算。
 *
 * 两列都开放：队列换的是叙事顺序，横道换的是它在那张平表里的位置（= 它排在第几道）。
 *
 * ⚠️ `dropPositions` 是"**这次重排让谁的手动坐标失效**"：横道一换位，它下面所有道的 y
 * 都跟着动，而手动坐标是**绝对世界坐标** ⇒ 不丢就会"卡留在原来那道里、标签却说它在另一卷"。
 * 由调用方按数据算（它知道哪几条挂了这些横道），命令自己不猜布局。
 */
export function moveNode(
  ctx: CommandContext, column: CanvasColumn, id: string, to: number, dropPositions: string[] = []
): CanvasCommand {
  let snap: Snapshot | null = null
  let viewBefore: Record<string, CanvasPoint> | null = null
  let from = -1
  let target = to
  const collection = collectionOf(ctx, column)
  return {
    label: t('cmd.move', undefined, ctx.messages),
    content: true,
    apply(state) {
      snap = capture(state)
      if (dropPositions.length) {
        viewBefore = { ...state.view.positions }
        const next = { ...state.view.positions }
        for (const id of dropPositions) delete next[id]
        state.view.positions = next
      }
      const list = listOf(state, column)
      from = list.findIndex((node) => node.id === id)
      if (from < 0) return
      target = Math.max(0, Math.min(to, list.length - 1))
      const next = [...list]
      const [row] = next.splice(from, 1)
      next.splice(target, 0, row)
      state[column] = next
    },
    revert(state) {
      if (snap) restore(state, snap)
      // 重排撤回去了 ⇒ 那些坐标也该回来（否则撤销之后内容对了、位置却回不来）
      if (viewBefore) state.view.positions = viewBefore
      target = from
    },
    patchFor(phase) {
      if (from < 0) return []
      const where = phase === 'apply' ? target : from
      return [{ collection, action: 'move', entry_id: id, to_index: where }]
    },
  }
}

// ── 以下三条只动展示层：`content: false` ⇒ 不发补丁、不进脏标记，但照样可撤销 ──

/**
 * 挪位置（一条或一批）。
 *
 * ⚠️ 这里的坐标是**画布坐标系**里的量：视图层交给 Store 之前，屏幕位移已经由
 * `dragMath.dragTo` 除过当前 `scale`。这一格进视图态，**永不被当成内容发出去**。
 *
 * 一批 = **一条撤销**：框选五张一起拖，⌘Z 该一次退回去，而不是按五次。
 */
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
        // `from` 缺省 = 这一条本来没有手动坐标：撤销要把那一格**删掉**，让它回到布局算出来的位置
        if (move.from) next[move.id] = move.from
        else delete next[move.id]
      }
      state.view.positions = next
    },
    patchFor: () => [],
  }
}

/**
 * 一键整理排版 = **把手动坐标整片清掉**，布局自己算回来。
 *
 * ⚠️ 注意它做的事是"丢掉投影"，不是"重排内容"：列表顺序一个字节都不动，
 * 所以它 `content: false`、不发补丁、可以撤销（用户摆好的位置是他自己的东西，
 * 一键毁掉却不给退路，那是把画布变成一台只会覆写的机器）。
 */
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

/**
 * 一次收起 / 展开**一批**（工具条那枚「全部收起」）：一批 = 一条撤销。
 *
 * `before` 由调用方现读（它才知道这一列有哪几条）—— 命令自己翻不到"上一刻谁收着"。
 */
export function setCollapsedMany(
  before: Record<string, boolean>, to: boolean, messages?: CanvasMessages
): CanvasCommand {
  return {
    label: t(to ? 'cmd.collapse' : 'cmd.expand', undefined, messages),
    content: false,
    apply(state) {
      const next = { ...state.view.collapsed }
      for (const id of Object.keys(before)) next[id] = to
      state.view.collapsed = next
    },
    revert(state) {
      state.view.collapsed = { ...state.view.collapsed, ...before }
    },
    patchFor: () => [],
  }
}

// 视角（平移/缩放）**没有命令**：它不进撤销栈 —— ⌘Z 要撤的是用户对内容做过的动作，
// 不是"他刚才看哪儿"。把视角混进那张栈，按三次 ⌘Z 会有两次花在滚世界上，
// 而用户会以为内容被撤销了。所以走 `store.setViewport` 那一只直接覆盖视图态的口。
