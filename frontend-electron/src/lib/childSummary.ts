/**
 * 委派卡片上那几个汇总数字 —— 从**子自己那份投影**现算，不从父侧的指针读。
 *
 * 为什么不能往指针里加字段：`DelegationPointer` 刻意只有指针（见 transcript.types.ts），
 * 子的账在子那条流里。父侧抄一份"几步、多少钱"就有了第二处真相，
 * 而子还在跑时父侧那份必然先变成假话 —— 这正是本次要修的病根的形状。
 * 所以这几个数字的来源只能是 P0-1 那条读盘路径拿回来的 `turns`。
 *
 * 只报后端已经报过的数：步数取 `counts.tool_calls`（折叠时算的那份），
 * 钱取 `metadata.tokens`。哪个turn 没带这个键，就当它**没说**（`null`），
 * 不当 0 —— "0 步"与"还不知道几步"在界面上是两句话。
 */
import type { TurnView } from '@/types/transcript.types'

/** 轮的终态。与后端 `turn/end` 的 status 同一份措辞；不在这里头的就是还没收尾。 */
const TERMINAL = new Set(['completed', 'failed', 'truncated', 'interrupted'])
const BROKEN = new Set(['failed', 'truncated', 'interrupted'])

export interface ChildSummary {
  turns: number
  /** 所有轮加起来的工具调用数；一格都没报过就是 null */
  steps: number | null
  /** 所有轮加起来的 token 数；一格都没记账就是 null */
  tokens: number | null
  running: boolean
  broken: boolean
}

export function summarizeChild(turns: TurnView[]): ChildSummary {
  let steps: number | null = null
  let tokens: number | null = null
  for (const turn of turns) {
    const reported = turn.counts?.tool_calls
    if (typeof reported === 'number') steps = (steps ?? 0) + reported
    const spent = turn.metadata?.tokens
    if (typeof spent === 'number') tokens = (tokens ?? 0) + spent
  }
  const last = turns[turns.length - 1]
  const lastStatus = last?.status ?? ''
  return {
    turns: turns.length,
    steps,
    tokens,
    // 结局只看**最后一轮**：轮是顺序推进的，中途一轮被打断、后面又跑完一轮，
    // 那时候说"没收尾"就是假话。
    running: !last || !TERMINAL.has(lastStatus),
    broken: BROKEN.has(lastStatus),
  }
}

/** 汇总数字 → 卡片上那一行。没有的数就不出现在句子里。 */
export function formatChildSummary(s: ChildSummary): string {
  const parts: string[] = []
  if (s.steps != null) parts.push(`${s.steps} 步`)
  if (s.tokens != null) parts.push(`${formatTokens(s.tokens)} tokens`)
  parts.push(s.running ? '进行中' : s.broken ? '没收尾' : '已完成')
  return parts.join(' · ')
}

function formatTokens(n: number): string {
  if (n < 1000) return String(n)
  const one = (n / 1000).toFixed(1)
  // 31.0k 写成 31k：多那一位小数没有信息量，只有噪音
  return one.endsWith('.0') ? `${one.slice(0, -2)}k` : `${one}k`
}
