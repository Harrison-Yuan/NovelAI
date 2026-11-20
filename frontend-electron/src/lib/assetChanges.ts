/**
 * 作者资产改动卡的判据（纯函数，可单测：`npm run test:lib`）
 *
 * 这一格回答的是作者报的那件事（launch-checklist L0-8）：**让 AI 重设大纲和设定之后，
 * 看不出改了什么、新的是什么**。刀 1 让每次覆盖都留下可复原的基线，但"能复原"不等于
 * "看得见"——这里是"看得见"那一半。
 *
 * 三条不能省的规矩：
 *
 * 1. **界面不判射程。** "哪个文件算作者资产"只有一个产地（后端 `world_bible/assets.py`），
 *    这里读的是它算好的两个结果：`counts.asset_writes`（要不要画这张卡）与
 *    `changes`（画哪几行）。前端再拼一遍 `world_bible/outline.json` 这种字符串，
 *    就会有两把尺子迟早各判各的——而这两处判错的方向相反：一处漏画卡，一处凭空画卡。
 * 2. **几种"没有差异"是不同的事实，各说各的话。** 把 `no_baselines`（这套留档机制里
 *    没有它的基线）或 `baseline_missing`（那一版已被淘汰）说成"没有改动"，等于替 AI 向作者
 *    保证"这一版什么都没改"——这正是这一格要回答的问题本身，骗一次就整格作废。
 *    `no_baselines` 尤其只许说**机制之内**的事：刀 1 之前那些改动本来就没有档。
 * 3. **没有改前的两档各说各话。** 本轮新建的那一行不给"看改了什么"（它没有改前可比）；
 *    早于留档机制的那几笔也不给，但它**不许被说成"新建"** —— 那句是在一份早就存在的
 *    大纲上替 AI 领功，而这一格的存在理由正是别这么干。画一个点了开不出东西的按钮，
 *    比不画更糟（作者会以为系统坏了）。
 *
 * 数据形状的唯一权威在后端 `app/services/world_bible/changes.py`（AssetChange /
 * AssetChangeReport），字段改一处两边要一起动（有跨语言封条实抓字段名）。
 */
import type { AssetChange, AssetDiffResult } from '@/api/project.api'
import type { TurnView } from '@/types/transcript.types'

/**
 * 这一轮有没有改动作者资产（决定这张卡出不出现，零请求）。
 *
 * 读的是投影现数好的 `counts.asset_writes`：它只数**作者资产**，不数 agent 自己的账本
 * （`追踪/*.md` 那种）。差别很要紧——账本几乎每轮都写，都算会让每张卡都出现、
 * 又多数是空的，而空卡教会人的是"这一格不用看"。
 */
export function turnMayTouchAssets(turn: TurnView): boolean {
  return (turn.counts?.['asset_writes'] ?? 0) > 0
}

/** 一行概要：这份资产在这一轮里的下落 */
export function assetRowLine(change: AssetChange): string {
  if (change.net === 'no_before') {
    return `${change.label} · 本轮新建，没有改前可比`
  }
  // 早于留档机制的那几笔：说得出"写了几次"，说不出"改前是哪一版"。
  // 这一行**不许**长成上面那句（"新建"）——那是在已有的大纲上替 AI 领功。
  if (change.net === 'unrecorded') {
    return `${change.label} · 本轮写了 ${change.writes} 次，但系统里没有动手前那一版`
  }
  if (change.writes > 1) {
    return `${change.label} · 本轮写了 ${change.writes} 次，对比的是动手前那一版`
  }
  return `${change.label} · 与动手前那一版对比`
}

/** 这一行有没有可展开的内容（没有就别画 affordance——点了开不出东西比没有按钮更糟） */
export function assetRowExpandable(change: AssetChange): boolean {
  return change.net === 'modified' && !!change.baseline
}

/**
 * 那一行的悬停说明（有/没有可展开内容，各自一句）。
 *
 * 它原来是一句写死在组件里的"这一份是本轮新建的"——那是第四处判 `net` 的地方，
 * 而它恰好把 `unrecorded` 也说成了"新建"。文案的产地必须与行内容的产地在同一处，
 * 否则改状态的人看不到这句、说假话的人以为自己没改代码。
 */
export function assetRowHint(change: AssetChange): string {
  if (assetRowExpandable(change)) return '展开看与动手前那一版的逐行差异'
  if (change.net === 'no_before') {
    return '这一份是本轮新建的，没有改前可比 · 内容在它自己的面板里'
  }
  return '这几笔写入没有留下动手前那一版（留档机制之后才开始记） · 内容在它自己的面板里'
}

/**
 * 卡顶那句总结。空串 = 什么都没记到，界面该整张不画（不是画一张"没有改动"的卡：
 * 出现判据已经说了"这一轮动过作者资产"，再说一句"什么都没改"是自相矛盾的假话，
 * 而矛盾一定被作者读成 bug）。
 *
 * 三档各归各桶，用的是**逐值相等**而不是"不是新建就算改了"：
 * 后者会把 `unrecorded` 塞进"改了"那一桶，等于把一句没有依据的话混进有依据的那句里。
 */
export function assetSummaryLine(changes: AssetChange[]): string {
  if (!changes.length) return ''
  const created = changes.filter((c) => c.net === 'no_before').map((c) => c.label)
  const modified = changes.filter((c) => c.net === 'modified').map((c) => c.label)
  const unrecorded = changes.filter((c) => c.net === 'unrecorded').map((c) => c.label)
  const parts: string[] = []
  if (modified.length) parts.push(`改了 ${modified.join('、')}`)
  if (created.length) parts.push(`新建了 ${created.join('、')}`)
  if (unrecorded.length) parts.push(`改过但改前没有留档的 ${unrecorded.join('、')}`)
  return `这次任务动了 ${changes.length} 份作者资产：${parts.join('，')}`
}

/**
 * 展开之后那句"这一格没有可展示的差异"怎么说（reason 各族一条）。
 * 返回空串 = 有差异，正常画 diff。
 */
export function assetReasonLine(result: AssetDiffResult): string {
  switch (result.reason) {
    case 'no_baselines':
      // 这句话只说机制之内的事：基线是刀 1 才开始落的，作者书里更早的改动本来就没有档。
      // 说成「它从没被改过」就是一句盘上数据反得了的谎（v5.4 只读终验抓到的形状）。
      return '这份资产没有留下可对照的旧版：留档机制启用以来它没被整份盖写过（更早的改动不留档，不等于没改过）。'
    case 'baseline_missing':
      return '要看的那一版已经不在历史里了（每份资产只保留最近 10 版基线）。'
    case 'current_missing':
      return '改前的那一版还在，但作品里这份资产本体已不在盘上了（被外部删除或移走）。'
    case 'unchanged':
      return '这一版与动手前那一版一字不差——这次写入没有改变内容。'
    default:
      return ''
  }
}
