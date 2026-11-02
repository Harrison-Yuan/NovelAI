/**
 * `assetChanges.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是"这一格会不会说谎"那几种形状：
 *  · 卡出现了却列不出东西（作者学会无视它，比没有这一格更糟）；
 *  · 把"那一版历史已不在盘上"说成"没有改动"（替 AI 向作者保证什么都没改）；
 *  · 给本轮新建的那一份挂一个点了开不出东西的按钮；
 *  · **界面自己判射程**（拼 `world_bible/xxx.json` 那种字符串）—— 判据只有一个产地，
 *    这里只搬它算好的结果。这一条用静态封条钉：源码里出现那个目录名就算红。
 *
 * 判据本身不住这里：射程在 `world_bible/assets.py`，聚合在 `world_bible/changes.py`，
 * 逐行差异在 `WorldBibleStorage.baseline_diff`（现算，前端不许再实现一套 diff）。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  assetReasonLine,
  assetRowExpandable,
  assetRowHint,
  assetRowLine,
  assetSummaryLine,
  turnMayTouchAssets,
} from './assetChanges.ts'

function codeOnly(relPath: string): string {
  const src = readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

function row(over: Record<string, unknown>) {
  return {
    module: 'outline',
    label: '大纲',
    path: '.novelai/world_bible/outline.json',
    writes: 1,
    baseline: 'outline_20261022_101010_123456_agent_write.json',
    net: 'modified',
    ...over,
  } as never
}

function turnWith(counts: Record<string, number>) {
  return { counts } as never
}

describe('卡的出现判据：只读投影现数好的那个数', () => {
  test('没数出来就不画卡', () => {
    assert.equal(turnMayTouchAssets(turnWith({})), false)
    assert.equal(turnMayTouchAssets(turnWith({ asset_writes: 0 })), false)
    assert.equal(turnMayTouchAssets(turnWith({ asset_writes: 2 })), true)
  })

  test('界面不判射程：源码里不许出现那个目录名或文件名', () => {
    // 判据有唯一产地（后端 assets.py）。这里一旦开始拼路径，就会有第二把尺子，
    // 而两处判错的方向相反：一处漏画卡（静默），一处凭空画卡（说谎）。
    const code = codeOnly('./assetChanges.ts')
    assert.ok(!code.includes('world_bible'), '射程判据漏进界面了')
    assert.ok(!code.includes('.json'), '界面不该认文件名')
    assert.ok(!/outline|worldbuilding|foreshadowing/.test(code), '不许在界面里列模块清单')
  })
})

describe('一行怎么说', () => {
  test('新建与改动是两句话', () => {
    assert.match(assetRowLine(row({ net: 'no_before', baseline: null })), /本轮新建/)
    assert.doesNotMatch(assetRowLine(row({ net: 'no_before', baseline: null })), /对比/)
    assert.match(assetRowLine(row({})), /动手前那一版/)
  })

  test('写了多次要说清对比的是哪一版', () => {
    const line = assetRowLine(row({ writes: 3 }))
    assert.match(line, /写了 3 次/)
    assert.match(line, /动手前那一版/, '基准不跟着后续写入换，措辞必须讲清楚')
  })

  test('本轮新建的那一行不给展开 affordance', () => {
    assert.equal(assetRowExpandable(row({ net: 'no_before', baseline: null })), false)
    assert.equal(assetRowExpandable(row({ baseline: null })), false)
    assert.equal(assetRowExpandable(row({})), true)
  })

  test('早于留档机制的那几笔，不许说成「本轮新建」', () => {
    // 只读终验在作者真实作品上抓到的形状：那部书里 8/8 条资产写入都没有 baseline 键。
    // 把它们并进 no_before，界面就会在一份早就存在的大纲上写一句「本轮新建」。
    const line = assetRowLine(row({ net: 'unrecorded', baseline: null, writes: 6 }))
    assert.doesNotMatch(line, /新建/, '没有坐标 ≠ 本轮新建：这句是在替 AI 领功')
    assert.match(line, /写了 6 次/, '写了几次是数得出的事实，照说')
    assert.match(line, /没有动手前那一版/, '说不出改前是哪一版，也要照说')
  })

  test('三种下落的悬停说明互不相同', () => {
    const hints = [
      assetRowHint(row({})),
      assetRowHint(row({ net: 'no_before', baseline: null })),
      assetRowHint(row({ net: 'unrecorded', baseline: null })),
    ]
    for (const h of hints) assert.ok(h.length > 0, '有一种下落没说话')
    assert.equal(new Set(hints).size, 3, '两种不同的事实共用了同一句话')
    assert.doesNotMatch(hints[2], /新建/)
  })
})

describe('总结句：空清单不许画一张空卡', () => {
  test('什么都没记到 → 空串（界面整张不画）', () => {
    assert.equal(assetSummaryLine([]), '')
  })

  test('改与新建分开数，不合并成含糊的"改动 N 处"', () => {
    const line = assetSummaryLine([
      row({ module: 'outline', label: '大纲' }),
      row({ module: 'characters', label: '角色', net: 'no_before', baseline: null }),
    ])
    assert.match(line, /改了 大纲/)
    assert.match(line, /新建了 角色/)
    assert.match(line, /2 份作者资产/)
  })

  test('没有留档的那一行不许混进「改了」那一桶', () => {
    // 「不是新建就算改了」是这句总结原来的写法：它把 unrecorded 划进"改了"，
    // 于是这一句声称系统知道改了什么 —— 而这一行恰恰说不出改前是哪一版。
    const line = assetSummaryLine([row({ net: 'unrecorded', baseline: null, label: '大纲' })])
    assert.doesNotMatch(line, /改了 大纲/)
    assert.doesNotMatch(line, /新建了 大纲/)
    assert.match(line, /留档/)
    assert.match(line, /1 份作者资产/)
  })
})

describe('几种"没有可比的那一版"各说各的话', () => {
  const lines = ([
    'no_baselines', 'baseline_missing', 'current_missing', 'unchanged',
  ] as const).map((reason) => assetReasonLine({ success: true, module: 'outline', reason }))

  test('四条互不相同，且都非空', () => {
    for (const line of lines) assert.ok(line.length > 0, '有一种"没有"没说清')
    assert.equal(new Set(lines).size, lines.length, '两种不同的事实共用了同一句话')
  })

  test('确有差异时返回空串（正常画 diff）', () => {
    assert.equal(assetReasonLine({ success: true, module: 'outline', diff: '@@ -1 +1 @@' }), '')
  })

  test('「没有基线」只说机制之内的事', () => {
    // 作者书里早于留档机制的改动本来就没档（v5.4 只读终验：真实作品 8/8 条如此）。
    // 一句"它从没被改过"会被他自己的事件流推翻 —— 这一格说谎比缺这一格更坏。
    assert.match(lines[0], /留档机制启用以来/)
    for (const forbidden of ['从没被改过', '从来没改过', '什么都没改']) {
      assert.ok(!lines[0].includes(forbidden), lines[0])
    }
  })

  test('只有真的两版相同才允许出现"一字不差"', () => {
    // 把"那一版已被淘汰"说成"一字不差"，等于替 AI 向作者保证这一版什么都没改，
    // 而那句谎恰好落在这一格要回答的问题上。
    for (const line of lines.slice(0, 3)) assert.ok(!line.includes('一字不差'), line)
    assert.ok(lines[3].includes('一字不差'))
  })
})

describe('卡挂在哪里、承诺到哪一步', () => {
  // 一次删改就能弄丢、且丢了不报错的东西：这一格没挂上，作者看到的还是"看不出改了什么"，
  // 而后端一切正常、测试全绿（这条链的实测形状正是 §6.11 那个"产物没有下家"）。
  test('改动卡真挂在每一轮的回答下方', () => {
    const panel = codeOnly('../components/chat/ChatPanel.tsx')
    assert.ok(panel.includes('<AssetChangeCard'), '卡片没挂进时间线，前面一切都白做')
    const card = codeOnly('../components/chat/AssetChangeCard.tsx')
    assert.ok(card.includes('turnMayTouchAssets'), '出现判据必须走 lib，不在组件里现判')
  })

  test('这张卡不承诺撤回（语义要等刀 3 定形）', () => {
    // 回退一次作者资产覆盖本身是一次覆盖：它得先回答"退到哪、算不算作者的本意"。
    // 画一个语义没定形的按钮，比缺一个按钮更糟——作者会按下它并相信它退干净了。
    const card = codeOnly('../components/chat/AssetChangeCard.tsx')
    for (const forbidden of ['rollback', 'Rollback', '撤回', 'Undo2']) {
      assert.ok(!card.includes(forbidden), `这张卡不该出现「${forbidden}」`)
    }
  })
})
