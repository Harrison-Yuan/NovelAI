/**
 * 引擎层 · 自动布局（**按数据形状算，不引图库**）
 *
 * 为什么这里不引 `dagre` 那类分层图布局器、也不写"树形递归"：
 * 那两种吃的都是**父子边**。而这一层的数据是**两条平列** ——
 * 一条队列（`sequence`，列表位置就是顺序）加一组横道（`lane`），
 * 归属是行身上的 `laneIds` **标签（0/1/N 个）**。要喂给树形布局就必须先造出父子，
 * 而造父子就是把数据拍成另一副形状（组件的输入里根本没有 `parent` 这个键）。
 *
 * 于是这里的投影是两个坐标，各自来自数据里一件真实的事：
 *
 * · **x = 这一行在队列里的位置** ⇒ 一条从左到右的链，读它就是读顺序；
 * · **y = 它挂在哪条横道上**（横道按平表顺序排；`laneIds` 为空的那行进「没归属」道）。
 *
 * 一行挂多条横道时只**画**在它的第一条标签那一道，其余归属用连线指过去 ——
 * 这是"多归属"的诚实画法：**节点是一个，归属是多个**，
 * 不复制成两个假节点，也不逼数据去选一个归属。
 *
 * 手动拖过的行走 `manual`：布局算出来的只是**投影**，用户摆过的位置覆盖它，
 * 而两者都不进内容（那是展示层那一半，落点由调用方定）。
 */
import type { CanvasNodeData, CanvasPoint } from '../types.ts'
import type { Lane } from './dragMath.ts'

export const NODE_W = 240
const GAP_X = 48
const LANE_H = 208
/** 收起之后那一道只有一行：带子缩到这么高，里面的事件不画（条数写在带子名字后面）。 */
const LANE_COLLAPSED_H = 76
const LANE_PAD = 24
/** 行卡在带子里的顶边距（与 `LANE_PAD` 分开：那张横道卡坐在带上，行卡要再往下让一截）。 */
const ROW_TOP = 64
/** 卡头的固定高度（标题那一行 + 卡身留白）。 */
const HEAD_H = 44
/** 一行文字的高度（`font-size: 11px` × `line-height: 1.6`，向上取整到 18）。 */
const LINE_H = 18
/** 格与格之间。 */
const CELL_GAP = 4
/** 「落在 …」那一行归属标签。 */
const LANE_TAG_H = 16
/** 一格大约放得下几个汉字（卡宽 240 减两侧留白）。估不准时宁可多算一行。 */
const CHARS_PER_LINE = 18
/** 横道左边留给那一行横道自己的卡（它就是这一道的名字）。 */
const HEADER_W = 200
export const ORIGIN_X = 32
export const ORIGIN_Y = 32
/** 「没归属」那条横道的 id（它不是一条横道，但行总得有个 y）。 */
const UNPLACED = '__unplaced__'

export interface LayoutNode {
  id: string
  kind: 'sequence' | 'lane'
  x: number
  y: number
  width: number
  height: number
  /** 这一行在它自己那条横道里的序号（画链线时用来找端点）。 */
  laneOrder: number
}

/** 链的一段：`from` 之后紧跟 `to`（列表位置相邻，**不是**父子）。 */
export interface ChainLink {
  from: string
  to: string
}

/** 一行对**非首要归属**那条横道的连线（多归属的诚实画法）。 */
export interface LabelLink {
  row: string
  lane: string
}

export interface Layout {
  nodes: LayoutNode[]
  lanes: Lane[]
  chain: ChainLink[]
  labels: LabelLink[]
  /** 队列按列表位置的 id 串（视图层按它编号，界面上说"第几行"）。 */
  order: string[]
}

interface LayoutInput {
  sequence: CanvasNodeData[]
  /** 横道那张平表。这一格的名字与 `CanvasState.lane` 一致（同一个东西不许有两个叫法）。 */
  lane: CanvasNodeData[]
  collapsed: Record<string, boolean>
  /** 用户手动摆过的（覆盖投影）；**只在前端这一侧**。 */
  manual?: Record<string, CanvasPoint>
}

/** 一格大约几行：换行按段算，段内按字数折行（至少一行）。 */
function wrappedLines(text: string): number {
  if (!text) return 1
  return text
    .split('\n')
    .reduce((n, para) => n + Math.max(1, Math.ceil([...para].length / CHARS_PER_LINE)), 0)
}

/**
 * 一张卡的高度：**按内容估**，不再按"有几格"算死。
 *
 * 旧算法（`HEAD + 格数 × 30`）在五格写满、每格换行时会把真实高度少算几十像素，
 * 而带子之间的间距按固定高算 ⇒ 卡直接压到下一道的卡上（写作场景必然遇到）。
 * ⚠️ 估高了只是多留一点空白，估矮了是两张卡叠在一起 —— 代价不对称，
 * 所以字数一律向上取整、每格至少一行（空着的那格也要占一行位置）。
 */
function nodeHeight(collapsed: boolean, node: CanvasNodeData): number {
  if (collapsed) return 34
  const texts = Object.values(node.cells)
  const lines = texts.length ? texts.reduce((n, text) => n + wrappedLines(text), 0) : 1
  const gaps = Math.max(0, texts.length - 1) * CELL_GAP
  const tag = node.laneIds.length ? LANE_TAG_H : 0
  return HEAD_H + lines * LINE_H + gaps + tag
}

/**
 * 算一遍布局。**纯函数**：同样的输入必给同样的坐标（判据直接 `deepEqual` 一份手算的表）。
 */
export function layoutOutline(input: LayoutInput): Layout {
  const manual = input.manual ?? {}
  const laneIds = new Set<string>()
  for (const lane of input.lane) laneIds.add(lane.id)

  // 1) 每一行先定它落在哪一道：第一个**还在的**标签；一个都没有 ⇒ 「没归属」道。
  const rowsByLane = new Map<string, CanvasNodeData[]>()
  const order: string[] = []
  for (const row of input.sequence) {
    order.push(row.id)
    const lane = row.laneIds.find((id) => laneIds.has(id)) ?? UNPLACED
    const bucket = rowsByLane.get(lane)
    if (bucket) bucket.push(row)
    else rowsByLane.set(lane, [row])
  }

  // 2) 横道顺序 = 平表顺序，「没归属」道排最后（它不是一条横道，只是没归属的行的落点）。
  const laneOrder: string[] = [...input.lane.map((lane) => lane.id)]
  if (rowsByLane.has(UNPLACED)) laneOrder.push(UNPLACED)

  const widest = Math.max(1, ...[...rowsByLane.values()].map((rows) => rows.length))
  const laneWidth = HEADER_W + GAP_X + widest * (NODE_W + GAP_X) + LANE_PAD
  // ⚠️ 高度**逐道累加**，不是 `下标 × 固定高`：收起的那一道矮，用大字卡又比默认高，
  // 用乘法算会让它下面所有道都留一段假空白（或者反过来，让卡压到下一道上）
  const laneById = new Map(input.lane.map((lane) => [lane.id, lane]))
  const lanes: Lane[] = []
  let cursorY = ORIGIN_Y
  for (const id of laneOrder) {
    const collapsed = id !== UNPLACED && !!input.collapsed[id]
    const laneNode = id === UNPLACED ? undefined : laneById.get(id)
    // 这一道要装得下两样：它自己那张卡，以及这一道里**最高的那张行卡**
    const laneCardH = laneNode ? nodeHeight(collapsed, laneNode) : 0
    const tallestRow = (rowsByLane.get(id) ?? []).reduce(
      (tallest, row) => Math.max(tallest, nodeHeight(!!input.collapsed[row.id], row)),
      0
    )
    const height = collapsed
      ? LANE_COLLAPSED_H
      : Math.max(LANE_H, LANE_PAD + laneCardH + LANE_PAD, ROW_TOP + tallestRow + LANE_PAD)
    lanes.push({
      laneId: id === UNPLACED ? null : id,
      x: ORIGIN_X,
      y: cursorY,
      width: laneWidth,
      height,
      collapsed,
      count: rowsByLane.get(id)?.length ?? 0,
    })
    cursorY += height + LANE_PAD
  }

  const nodes: LayoutNode[] = []

  // 3) 横道自己的卡：每道左端。它的 x 不参与链（链只连队列那列），但用户能拖。
  input.lane.forEach((lane, row) => {
    const box = lanes[row]
    const hand = manual[lane.id]
    nodes.push({
      id: lane.id,
      kind: 'lane',
      x: hand ? hand.x : box.x + LANE_PAD,
      y: hand ? hand.y : box.y + LANE_PAD,
      width: HEADER_W - GAP_X,
      height: nodeHeight(!!input.collapsed[lane.id], lane),
      laneOrder: row,
    })
  })

  // 4) 队列里的卡：x 由**它在队列里的位置**决定（不是它在那道里的序号），
  //    这样"从左到右读一遍"永远等于"按列表顺序读一遍"，与它挂在哪条横道无关。
  input.sequence.forEach((row, index) => {
    const laneId = row.laneIds.find((id) => laneIds.has(id)) ?? UNPLACED
    // 收起的那一道：行**不画**（条数写在带子上）。数据一条都没少 ——
    // 跳转那一路会先把那道展开，否则"搜到了却跳不过去"就是新的死路。
    if (laneId !== UNPLACED && input.collapsed[laneId]) return
    const box = lanes[laneOrder.indexOf(laneId)]
    const inLane = rowsByLane.get(laneId) ?? []
    const hand = manual[row.id]
    nodes.push({
      id: row.id,
      kind: 'sequence',
      x: hand ? hand.x : ORIGIN_X + LANE_PAD + HEADER_W + index * (NODE_W + GAP_X),
      y: hand ? hand.y : box.y + ROW_TOP,
      width: NODE_W,
      height: nodeHeight(!!input.collapsed[row.id], row),
      laneOrder: inLane.findIndex((e) => e.id === row.id),
    })
  })

  // 5) 链：列表顺序上相邻的两行（**不是**父子边）。
  const chain: ChainLink[] = []
  for (let i = 0; i + 1 < order.length; i += 1) chain.push({ from: order[i], to: order[i + 1] })

  // 6) 多归属：除首要那一条之外，其余各给一条连线。
  const labels: LabelLink[] = []
  for (const row of input.sequence) {
    const primary = row.laneIds.find((id) => laneIds.has(id))
    for (const laneId of row.laneIds) {
      if (!laneIds.has(laneId) || laneId === primary) continue
      labels.push({ row: row.id, lane: laneId })
    }
  }

  return { nodes, lanes, chain, labels, order }
}

/** 「一键整理排版」要清掉的手动偏移：返回**没有**任何手动位置的布局。 */
export function autoLayout(input: Omit<LayoutInput, 'manual'>): Layout {
  return layoutOutline({ ...input, manual: {} })
}
