/**
 * 数据层 · 投影 ↔ Store 的那一次转换（**唯一一处**）
 *
 * `GET /api/outline` 交的是后端 `outline_view.to_api()` 那份**作者面投影**：
 * 每条是一个 `cells: [{key,label,text,blank}]` 数组。而 Store 里要的是
 * 一个能被命令改的形状（`cells: Record<key, text>`）。
 *
 * ⚠️ 为什么必须有一个明确的转换、且只有一处：
 * · 不转换 ⇒ 命令得去改数组里的某一项，`key` 与"这一格叫什么"就散进视图层；
 * · 转两遍（面板一份、画布一份）⇒ 两处对同一份读数各自容错，迟早一边认 `null`
 *   一边认 `undefined`（那正是 `entryAdoption.ts` 头部记过的那类折叠错误）。
 *
 · 反向没有"整个形状拼回去"那一只：画布**从不拼整份文档**，
 * 每次只交"这一条、这几格"（`EntryPatch`）。整份 PUT 那条路仍然只有它自己会用 ——
 * 前端一旦开始倒推整份，"大纲的形状"就在浏览器里有了第二个家。
 */
import type { CanvasNode } from './outlineCanvas.types.ts'
import type { OutlineRowView, OutlineView } from '@/types/outline.types'

function toNode(row: OutlineRowView, kind: 'event' | 'volume', source: string | null): CanvasNode {
  const cells: Record<string, string> = {}
  for (const cell of row.cells) cells[cell.key] = cell.text
  return {
    id: row.id,
    kind,
    cells,
    inVolumes: [...(row.in_volumes ?? [])],
    // 投影交 `null` 是"没记过"，`undefined` 才是"这条读路没交出这一格"。
    // 这里**不折叠**它们：`row` 里压根没有这个键时保持 undefined，让界面能说出"读不到"。
    adoption: 'adoption' in row ? row.adoption : undefined,
    source,
  }
}

/**
 * 整份投影 → Store 那两份列表。
 *
 * ⚠️ `source` 不在投影里（`_row_to_dict` 交 id/label/cells/adoption/in_volumes）。
 * 这里**不猜**它是 user 还是 agent：待批那一条已经足够说话（`adoption === 'pending'`
 * 就是"agent 的建议、作者还没批"），而"作者自己写的"与"采纳链写进来的"在画布上
 * 不需要区别对待。所以 `source` 只能是 `null`（读不到），不许在这里编一个值填上 ——
 * 那是契约 30 禁的那类冒充（把"我们没交"读成"它是某某"）。
 */
export function openView(view: OutlineView): {
  events: CanvasNode[]
  volumes: CanvasNode[]
  cellLabels: OutlineView['cell_labels']
} {
  return {
    events: (view.events ?? []).map((row) => toNode(row, 'event', null)),
    volumes: (view.volumes ?? []).map((row) => toNode(row, 'volume', null)),
    cellLabels: view.cell_labels ?? { events: [], volumes: [] },
  }
}
