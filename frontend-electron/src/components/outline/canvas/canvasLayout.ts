/**
 * 引擎层 · 自动布局（**按本体算，不引 dagre**）
 *
 * 为什么这里不引 `dagre` 也不写"树形递归"（作者原话给的两个选项，我改了第三条）：
 * 那两种布局吃的都是**父子边**。而我们的本体是**两条平列** ——
 * 一条事件队列（`events`，列表位置就是叙事顺序）加一张卷的平表（`volumes`），
 * 归属是事件身上的 `in_volumes` **标签（0/1/N 个）**。要喂给树形布局就必须先造出父子，
 * 而造父子就是"用大纲适配可视化"（作者那句硬约束直接否掉）。
 *
 * 于是这里的投影是两个坐标，各自来自本体里一件真实的事：
 *
 * · **x = 这条事件在队列里的位置** ⇒ 一条从左到右的链，读它就是读叙事顺序；
 * · **y = 它落在哪一卷**（卷按平表顺序排成横道；`in_volumes` 为空的那条进「未定卷」道）。
 *
 * 一条事件属于多卷时只**画**在它的第一条标签那一道，其余归属用连线指过去 ——
 * 这是"多父"这件事的诚实画法：**节点是一个，归属是多个**，不复制成两个假节点，
 * 也不逼本体去选一个爹。
 *
 * 手动拖过的节点走 `manual`：布局算出来的只是**投影**，作者摆过的位置覆盖它，
 * 而两者都不写进 `outline.json`（`outline_edit.py` 那侧有写侧闸门，这里是不往上发的那一半）。
 */
import type { CanvasNode, Point } from './outlineCanvas.types.ts'
import type { Lane } from './dragMath.ts'

export const NODE_W = 240
const GAP_X = 48
const LANE_H = 208
const LANE_PAD = 24
/** 横道左边留给卷那一行（卷卡住在那儿，它就是这一道的名字）。 */
const HEADER_W = 200
export const ORIGIN_X = 32
export const ORIGIN_Y = 32
/** 「未定卷」那条横道的 id（它没有卷，但事件总得有个 y）。 */
const UNPLACED = '__unplaced__'

export interface LayoutNode {
  id: string
  kind: 'event' | 'volume'
  x: number
  y: number
  width: number
  height: number
  /** 事件在它自己那条横道里的序号（画链线时用来找端点）。 */
  laneOrder: number
}

/** 叙事链的一段：`from` 之后紧跟 `to`（列表位置相邻，不是父子）。 */
export interface ChainLink {
  from: string
  to: string
}

/** 一条事件对**非首要归属**那一卷的连线（多父的诚实画法）。 */
export interface LabelLink {
  event: string
  volume: string
}

export interface Layout {
  nodes: LayoutNode[]
  lanes: Lane[]
  chain: ChainLink[]
  labels: LabelLink[]
  /** 事件按叙事顺序的 id 串（视图层按它编号，界面上说"第几拍"）。 */
  order: string[]
}

interface LayoutInput {
  events: CanvasNode[]
  volumes: CanvasNode[]
  collapsed: Record<string, boolean>
  cellCount: number
  /** 作者手动摆过的（覆盖投影）；**只住前端**。 */
  manual?: Record<string, Point>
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
  const laneOf = new Map<string, string>()
  for (const volume of input.volumes) laneOf.set(volume.id, volume.id)

  // 1) 每条事件先定它落在哪一道：第一个**还在的**标签；一个都没有 ⇒ 「未定卷」道。
  const eventsByLane = new Map<string, CanvasNode[]>()
  const order: string[] = []
  for (const event of input.events) {
    order.push(event.id)
    const lane = event.inVolumes.find((id) => laneOf.has(id)) ?? UNPLACED
    const bucket = eventsByLane.get(lane)
    if (bucket) bucket.push(event)
    else eventsByLane.set(lane, [event])
  }

  // 2) 横道顺序 = 卷的平表顺序，「未定卷」道排最后（它不是一卷，只是没归属的东西的落点）。
  const laneIds: string[] = [...input.volumes.map((v) => v.id)]
  if (eventsByLane.has(UNPLACED)) laneIds.push(UNPLACED)

  const widest = Math.max(1, ...[...eventsByLane.values()].map((rows) => rows.length))
  const laneWidth = HEADER_W + GAP_X + widest * (NODE_W + GAP_X) + LANE_PAD
  const lanes: Lane[] = laneIds.map((id, row) => ({
    volumeId: id === UNPLACED ? null : id,
    x: ORIGIN_X,
    y: ORIGIN_Y + row * (LANE_H + LANE_PAD),
    width: laneWidth,
    height: LANE_H,
  }))

  const nodes: LayoutNode[] = []

  // 3) 卷卡：横道左端。它的 x 不参与叙事链（链只连事件），但作者能拖。
  input.volumes.forEach((volume, row) => {
    const lane = lanes[row]
    const hand = manual[volume.id]
    nodes.push({
      id: volume.id,
      kind: 'volume',
      x: hand ? hand.x : lane.x + LANE_PAD,
      y: hand ? hand.y : lane.y + LANE_PAD,
      width: HEADER_W - GAP_X,
      height: nodeHeight(!!input.collapsed[volume.id], input.cellCount),
      laneOrder: row,
    })
  })

  // 4) 事件卡：x 由**它在队列里的位置**决定（不是它在道内的序号），
  //    这样"从左到右读一遍"永远等于"按叙事顺序读一遍"，与它落在哪一卷无关。
  input.events.forEach((event, index) => {
    const laneId = event.inVolumes.find((id) => laneOf.has(id)) ?? UNPLACED
    const laneIndex = laneIds.indexOf(laneId)
    const lane = lanes[laneIndex]
    const inLane = eventsByLane.get(laneId) ?? []
    const hand = manual[event.id]
    nodes.push({
      id: event.id,
      kind: 'event',
      x: hand ? hand.x : ORIGIN_X + LANE_PAD + HEADER_W + index * (NODE_W + GAP_X),
      y: hand ? hand.y : lane.y + 64,
      width: NODE_W,
      height: nodeHeight(!!input.collapsed[event.id], input.cellCount),
      laneOrder: inLane.findIndex((e) => e.id === event.id),
    })
  })

  // 5) 链：叙事顺序上相邻的两条（**不是**父子边）。
  const chain: ChainLink[] = []
  for (let i = 0; i + 1 < order.length; i += 1) chain.push({ from: order[i], to: order[i + 1] })

  // 6) 多归属：除首要那一卷之外，其余各给一条连线。
  const labels: LabelLink[] = []
  for (const event of input.events) {
    const primary = event.inVolumes.find((id) => laneOf.has(id))
    for (const volumeId of event.inVolumes) {
      if (!laneOf.has(volumeId) || volumeId === primary) continue
      labels.push({ event: event.id, volume: volumeId })
    }
  }

  return { nodes, lanes, chain, labels, order }
}

/** 「一键整理排版」要清掉的手动偏移：返回**没有**任何手动位置的布局。 */
export function autoLayout(input: Omit<LayoutInput, 'manual'>): Layout {
  return layoutOutline({ ...input, manual: {} })
}
