/**
 * 引擎层 · 搜索命中（**纯函数**，视图层只把输入递进来、把结果画出来）
 *
 * 为什么这一族判断住在引擎层而不是组件里：它是这块画布上唯一一处"读全部格子文本"的判断，
 * 写成纯函数就能被 `engine.test.ts` 直接跑（不需要渲染夹具）—— 而没有测试的搜索代码
 * 是**已经在付账的复杂度**（`viewportCull.ts` 头部那条同一立场）。
 *
 * 四条口径，每条都挡一种具体的骗人形状：
 *
 * · **只搜调用方那份 schema 声明过的格**。数据里可能出现名单外的键（`payload` 就是），
 *   把它们也算进命中，等于让"界面上看不见的东西"能跳过去 —— 作者跳到一条卡片上
 *   却找不到被点亮的那一行，那比搜不到更难查。
 * · **空输入 = 零命中**，不演成"全部匹配"。把空串当通配会让计数从 0 突然变成 46，
 *   而作者以为是他刚敲的那两个字找到了 46 条。
 * · **大小写不敏感**（中文不受影响，拉丁混排的书名/人名常撞大小写）。
 * · **一行只出一条命中**，取那份名单里**第一个**命中的格，且 `headline` 那一格优先。
 *   同一行两格都写着那个词时列两条，作者连按两次回车会停在**同一条卡片**上两次 —— 那是计数在说谎。
 *
 * 返回的顺序 = 队列的列表位置在前、横道按平表顺序在后：
 * 逐条跳着走就是"从左到右读一遍这张画布"，与它自己的读法一致（x 来自队列位置、y 来自归属）。
 */
import type { CanvasColumn, CanvasNodeData, CanvasSchema } from '../types.ts'

export interface SearchHit {
  id: string
  column: CanvasColumn
  /** 命中的那一格（高亮靠它，别在视图层再猜一次"哪一格是标题"）。 */
  cellKey: string
}

export interface SearchInput {
  events: CanvasNodeData[]
  groups: CanvasNodeData[]
  threads: CanvasNodeData[]
  schema: CanvasSchema
  query: string
}

/** 一行里第一个命中的格：`headline` 优先，其余按那份名单的顺序。 */
function firstHit(row: CanvasNodeData, keys: string[], headline: string, needle: string): string | undefined {
  const order = [headline, ...keys.filter((key) => key !== headline)]
  for (const key of order) {
    const text = row.cells[key]
    if (text && text.toLowerCase().includes(needle)) return key
  }
  return undefined
}

export function searchNodes(input: SearchInput): SearchHit[] {
  const needle = input.query.trim().toLowerCase()
  if (!needle) return []

  const out: SearchHit[] = []
  const eventKeys = input.schema.event.cells.map((cell) => cell.key)
  const groupKeys = input.schema.group.cells.map((cell) => cell.key)
  const threadKeys = input.schema.thread.cells.map((cell) => cell.key)

  for (const row of input.events) {
    const key = firstHit(row, eventKeys, input.schema.event.headline, needle)
    if (key) out.push({ id: row.id, column: 'event', cellKey: key })
  }
  for (const group of input.groups) {
    const key = firstHit(group, groupKeys, input.schema.group.headline, needle)
    if (key) out.push({ id: group.id, column: 'group', cellKey: key })
  }
  for (const thread of input.threads) {
    const key = firstHit(thread, threadKeys, input.schema.thread.headline, needle)
    if (key) out.push({ id: thread.id, column: 'thread', cellKey: key })
  }
  return out
}

/**
 * 逐条跳：`at` 是当前停在第几个命中上（0 基，`-1` = 还没跳过），返回下一个的下标。
 *
 * **到尽头就回绕**（ ⇧Enter 反向同理）：搜索是"在这本书里找那几处"，
 * 停在最后一条不回绕会让作者按了没反应，而画布上按一个键没反应是最容易被当成 bug 的那件事。
 * 回绕本身**要说出来**（视图层那句"已是最后一条，回到第一条"），不许静默。
 */
export function stepHit(total: number, at: number, step: number): number {
  if (total <= 0) return -1
  if (at < 0) return step > 0 ? 0 : total - 1
  // `+ total` 把负数抬进同余类（JS 的 `%` 对负数给负余数）；步长只可能是 ±1，一次就够
  return (at + step + total) % total
}
