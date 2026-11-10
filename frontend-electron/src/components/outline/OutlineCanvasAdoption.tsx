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
 *
 * ⚠️ 待采纳的改法那一族（v1.28）**不跟上面这条回写**：采纳换掉的是内容那几格，
 * 只在本地把 `proposed_edit` 清掉就等于让屏幕上继续挂着作者早先那一版 —— 所以这里的
 * `onProposalResolved` 一路指回画布那扇窗口自己那条重读路（`outlineApi.getOutline`）。
 */
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
  ProposalRowBadge,
} from '@/components/bible/AdoptionMark'
import {
  adoptionBadge,
  isPendingAdoption,
  type EntryAdoption,
  type ProposalSlot,
} from '@/lib/entryAdoption'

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

/** 同一条纪律管着改法那一格：`null`=没人提过改法，`undefined`=这条读路没交出这一格。 */
function proposalOf(node: CanvasNodeData): ProposalSlot {
  return node.payload?.proposed_edit as ProposalSlot
}

/**
 * 头部那两枚徽标：「待批」只给待批画，「待采纳改法」只给真挂着改法的那条画。
 *
 * 改法这一枚**只有徽标、没有按钮**（行的位置放不下"改哪一格、改成什么"），
 * 定夺那块住在底部那一行（`CanvasNodeStatus` —— 卡底与抽屉底部共用这一只插槽）。
 */
export function CanvasNodeBadge({ node }: { node: CanvasNodeData }) {
  const badge = adoptionBadge(adoptionOf(node))
  return (
    <>
      {badge && (
        <span className="shrink-0 rounded-md bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-warning">
          {badge}
        </span>
      )}
      <ProposalRowBadge grid="outline" proposal={proposalOf(node)} />
    </>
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

/**
 * 底部那一行：状态那句 +（这一条挂着改法时）那块定夺。
 *
 * 三态三句话照旧（读不到那一格时也要说出来，不许装作"没记过"）。定夺那块摆在这里而不是
 * 头部那一行，是因为头部只放得下一枚按钮。⚠️ 组件给项目的只有这三个位置，卡底与抽屉底共用
 * 这一只插槽 —— 抽屉是那块真正读得全的地方（卡有 `NODE_MAX_H` 封顶，装不下会被裁掉）。
 *
 * ⚠️ `onProposalResolved` 是**必需**的：处置成功之后要让屏幕跟着磁盘走
 * （`ProposalDecision` 只清自己那一格，被采纳换掉的内容那几格得靠重读 `GET /api/outline` 换回来）。
 */
export function CanvasNodeStatus({
  node,
  onProposalResolved,
}: {
  node: CanvasNodeData
  onProposalResolved: () => void
}) {
  return (
    <>
      <AdoptionStateLine adoption={adoptionOf(node)} />
      <ProposalDecision
        grid="outline"
        entryId={node.id}
        proposal={proposalOf(node)}
        onResolved={onProposalResolved}
      />
    </>
  )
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
