/**
 * 画布节点卡上那三个**本项目自己的**位置（画布组件的插槽实现）
 *
 * 上一版这些零件直接长在 `canvas/CanvasNode.tsx` 里，于是那块画布认识"采纳态"这件事 ——
 * 想开源就得先把它从项目里摘出来。现在组件只留三个空位（`renderNodeBadge` /
 * `renderNodeActions` / `renderNodeStatus`），里面画什么由这里决定。
 *
 * ⚠️ 三件规矩跟着零件一起搬到这里，一条都没少：
 * · 判断与措辞一律走 `lib/entryAdoption`（那只产地），这里只接线；
 * · 翻完那一格**按回执回写**本地那一行（`commit`），不重拉整张列表、也不自己判成败 ——
 *   写入是 `AdoptionFlipButton` 里那扇门（`bibleAdoptionApi.set`）的事，画布只负责重画；
 * · `commit` **不发内容补丁**：那一格的家不在条目级编辑通路上（后端 `outline_edit` 收到就报错）。
 *   这条线原来由画布数据层守着，现在它压根不知道有这一格 ⇒ 更不可能顺手带上。
 */
import { AdoptionFlipButton, AdoptionStateLine } from '@/components/bible/AdoptionMark'
import { adoptionBadge, isPendingAdoption, type EntryAdoption } from '@/lib/entryAdoption'

import type { CanvasNodeData } from './canvas/types.ts'
import type { CanvasNodeSlotContext } from './canvas/props.ts'

/**
 * `payload` 是组件的黑盒：本项目知道自己往里塞了什么（`outlineCanvasBridge.ts` 那一头放的）。
 *
 * ⚠️ 这里**不许把 `null` 折成 `undefined`**：`null` 是"没记过"（agent 读得到），
 * `undefined` 是"这一格没交"（读不到，按钮要 disable）。折起来就把一件真实的事说反了。
 */
function adoptionOf(node: CanvasNodeData): EntryAdoption {
  return node.payload?.adoption as EntryAdoption
}

/** 头部那枚「待批」：只给待批画，其余什么都不画（有标记就该是异常）。 */
export function CanvasNodeBadge({ node }: { node: CanvasNodeData }) {
  const badge = adoptionBadge(adoptionOf(node))
  if (!badge) return null
  return (
    <span className="shrink-0 rounded-md bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-warning">
      {badge}
    </span>
  )
}

/**
 * 右上角那枚「采纳 / 退回待批」（第 29 格那枚按钮）。
 *
 * ⚠️ 写入**不在这里也不在画布里**：`AdoptionFlipButton` 自己走 `bibleAdoptionApi.set`
 * 那一扇门（失败时 `client.ts` 已经按状态码把后端原文 toast 出来了），
 * 它成功后回调到这一句 `applyAdoption` ⇒ 这里只把结果重画进那一行。
 * 于是画布组件从头到尾不知道有"采纳态"这一格，也不可能把它混进条目级编辑那条通路。
 */
export function CanvasNodeActions({
  node,
  ctx,
}: {
  node: CanvasNodeData
  ctx: CanvasNodeSlotContext
}) {
  const adoption = adoptionOf(node)
  // 只读那一档：连"能不能批"这扇门都不给（`AdoptionFlipButton` 自己不认识只读，
  // 给它套一个 disabled 会留下"按不动但看起来能按"那种骗人的形状）
  if (ctx.readOnly) return null
  const applyAdoption = (next: EntryAdoption) => ctx.commit({ adoption: next })
  return (
    <AdoptionFlipButton
      grid="outline"
      entryId={node.id}
      adoption={adoption}
      onFlipped={(next) => applyAdoption(next)}
    />
  )
}

/** 底部那一行状态话（三态三句话；读不到那一格时也要说出来，不许装作"没记过"）。 */
export function CanvasNodeStatus({ node }: { node: CanvasNodeData }) {
  return <AdoptionStateLine adoption={adoptionOf(node)} />
}

/**
 * 待批的那几条（读数）。
 *
 * 判 pending 只有一个家：`isPendingAdoption`（这里不许再 `=== 'pending'` 一遍，
 * 那条封条在 `lib/entryAdoption.test.ts` 里钉着）。它只被下面那枚组件用，不外泄
 * —— 一个文件同时导出组件与工具会让 React Fast Refresh 整只文件重载。
 */
function pendingCount(rows: {
  events: CanvasNodeData[]
  groups: CanvasNodeData[]
  threads: CanvasNodeData[]
}): number {
  return [...rows.events, ...rows.groups, ...rows.threads].filter((node) =>
    isPendingAdoption(adoptionOf(node))
  ).length
}

/** 工具条右侧那句「N 条待批」。 */
export function CanvasPendingCount({
  rows,
}: {
  rows: { events: CanvasNodeData[]; groups: CanvasNodeData[]; threads: CanvasNodeData[] }
}) {
  const pending = pendingCount(rows)
  if (!pending) return null
  return (
    <span
      className="text-warning"
      title="这些是 agent 建的建议，agent 自己读不到；点节点上那枚「采纳」才进上下文"
    >
      {pending} 条待批
    </span>
  )
}
