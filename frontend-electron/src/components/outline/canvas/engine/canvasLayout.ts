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
const LANE_PAD = 24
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

export interface LayoutCells {
  /** 队列那一列有几格（决定卡高，收起时只画 headline 那一格）。 */
  sequence: number
  /** 横道那一列有几格。 */
  lane: number
}

interface LayoutInput {
  sequence: CanvasNodeData[]
  /** 横道那张平表。这一格的名字与 `CanvasState.lane` 一致（同一个东西不许有两个叫法）。 */
  lane: CanvasNodeData[]
  collapsed: Record<string, boolean>
  /** 两列各自的格数：卡高按**自己那一列**算（写死一个数会让横道卡下面空出一段假空白）。 */
  cellCounts: LayoutCells
  /** 用户手动摆过的（覆盖投影）；**只在前端这一侧**。 */
  manual?: Record<string, CanvasPoint>
}

function nodeHeight(collapsed: boolean, cellCount: number): number {
  const ROW = 30
  const HEAD = 34
  return collapsed ? HEAD : HEAD + Math.max(1, cellCount) * ROW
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
  const lanes: Lane[] = laneOrder.map((id, row) => ({
    laneId: id === UNPLACED ? null : id,
    x: ORIGIN_X,
    y: ORIGIN_Y + row * (LANE_H + LANE_PAD),
    width: laneWidth,
    height: LANE_H,
  }))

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
      height: nodeHeight(!!input.collapsed[lane.id], input.cellCounts.lane),
      laneOrder: row,
    })
  })

  // 4) 队列里的卡：x 由**它在队列里的位置**决定（不是它在那道里的序号），
  //    这样"从左到右读一遍"永远等于"按列表顺序读一遍"，与它挂在哪条横道无关。
  input.sequence.forEach((row, index) => {
    const laneId = row.laneIds.find((id) => laneIds.has(id)) ?? UNPLACED
    const box = lanes[laneOrder.indexOf(laneId)]
    const inLane = rowsByLane.get(laneId) ?? []
    const hand = manual[row.id]
    nodes.push({
      id: row.id,
      kind: 'sequence',
      x: hand ? hand.x : ORIGIN_X + LANE_PAD + HEADER_W + index * (NODE_W + GAP_X),
      y: hand ? hand.y : box.y + 64,
      width: NODE_W,
      height: nodeHeight(!!input.collapsed[row.id], input.cellCounts.sequence),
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
