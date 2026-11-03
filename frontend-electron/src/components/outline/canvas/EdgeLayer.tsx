/**
 * 视图层 · 连线（画在节点**底下**的一层 SVG）
 *
 * 为什么不用 `<canvas>` 画线：画上去就点不着（作者要能选中一条链、要看这一拍接的是谁）。
 * 为什么不用 DOM 拼线：斜的、弯的、跨横道的都要靠 transform 硬凑，而 SVG 天生是画路径的。
 * 为什么这层在容器**里面**而不是外面：它必须吃同一个矩阵 —— 线与节点永远对得上，
 * 缩放时不需要重算任何一条路径（只有那一个 `transform` 变）。
 *
 * 两种线，各说本体里一件真实的事：
 * · **叙事链**（实线 + 箭头）：队列里相邻的两条。它**不是**父子边 ——
 *   它就是"列表位置 +1"这件事画出来；
 * · **归属**（虚线）：一条事件对**它不是首要归属**的那些卷。首要那一卷它已经站在那条道里了。
 *   这条线的存在本身就在解释"为什么这个节点只出现一次"：**节点是一个，归属是多个**。
 *
 * ⚠️ 路径全部由 Store 里的数据算，视图层不含任何判断（铁律）。
 */
import { memo } from 'react'
import type { ChainLink, LabelLink, LayoutNode } from './canvasLayout'

interface EdgeLayerProps {
  nodes: LayoutNode[]
  chain: ChainLink[]
  labels: LabelLink[]
  /** 选中的那条：它的进出一条线加粗（作者要看得见"这一步接的是谁、下一步是谁"）。 */
  selected: string | null
  /** 世界坐标里的一条卷道顶端 y（虚线要连到那一卷的卡片）。 */
  width: number
  height: number
}

function anchor(node: LayoutNode): { left: [number, number]; right: [number, number]; top: [number, number] } {
  return {
    left: [node.x, node.y + node.height / 2],
    right: [node.x + node.width, node.y + node.height / 2],
    top: [node.x + node.width / 2, node.y],
  }
}

/** 一条从左到右的贝塞尔：网文读的是"接下来"，所以链永远向右走；回头的折线留给跨道的那几条。 */
function chainPath(from: LayoutNode, to: LayoutNode): string {
  const [x1, y1] = anchor(from).right
  const [x2, y2] = anchor(to).left
  const dx = Math.max(48, Math.abs(x2 - x1) / 2)
  if (x2 >= x1) {
    return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`
  }
  // 往回走（撤销过一次 move 之后会出现）：绕到下面去，不穿过任何一张卡
  const dip = Math.max(y1, y2) + 56
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x1 + dx} ${dip}, ${(x1 + x2) / 2} ${dip} C ${x2 - dx} ${dip}, ${x2 - dx} ${y2}, ${x2} ${y2}`
}

/** 归属线：从事件卡的底边垂到那一卷的卡片右边。虚线 —— 它是标签，不是下一步。 */
function labelPath(event: LayoutNode, volume: LayoutNode): string {
  const [x1, y1] = [event.x + event.width / 2, event.y + event.height]
  const [x2, y2] = [volume.x + volume.width, volume.y + volume.height / 2]
  const mid = (y1 + y2) / 2
  return `M ${x1} ${y1} C ${x1} ${mid}, ${x2 - 40} ${mid}, ${x2} ${y2}`
}

export const EdgeLayer = memo(function EdgeLayer({
  nodes, chain, labels, selected, width, height,
}: EdgeLayerProps) {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  return (
    <svg
      className="absolute left-0 top-0 pointer-events-none"
      width={width}
      height={height}
      style={{ overflow: 'visible' }}
      aria-hidden="true"
    >
      <defs>
        <marker id="canvas-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0 0 L8 4 L0 8 z" className="fill-line-1 dark:fill-slate-500" />
        </marker>
      </defs>

      {chain.map((link) => {
        const from = byId.get(link.from)
        const to = byId.get(link.to)
        if (!from || !to) return null
        const hot = selected === link.from || selected === link.to
        return (
          <path
            key={`${link.from}->${link.to}`}
            d={chainPath(from, to)}
            className={hot ? 'stroke-accent' : 'stroke-line-1 dark:stroke-slate-600'}
            strokeWidth={hot ? 2 : 1.4}
            fill="none"
            markerEnd="url(#canvas-arrow)"
          />
        )
      })}

      {labels.map((link: LabelLink) => {
        const event = byId.get(link.event)
        const volume = byId.get(link.volume)
        if (!event || !volume) return null
        return (
          <path
            key={`${link.event}~${link.volume}`}
            d={labelPath(event, volume)}
            className="stroke-ink-tertiary"
            strokeWidth={1}
            strokeDasharray="4 4"
            fill="none"
            opacity={0.7}
          />
        )
      })}
    </svg>
  )
})
