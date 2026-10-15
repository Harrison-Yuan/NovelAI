/**
 * `unsentInput.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是两件会静默丢东西的事：把作者刚打的新的一句盖掉，
 * 以及把"跑到一半断了"错判成"没送出去"从而诱导重发。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import { isUnsentFailure, planUnsentRestore, streamBreakNotice } from './unsentInput.ts'

const UNSENT = '把第三章的结尾改紧凑一点\n别动伏笔'

/** 读组件源码时只留代码、剥掉注释（与 `modelCatalog.test.ts` 里那个同名函数同一条规矩：
 *  **认动作不认文本提及**——把调用删掉、注释留着，"必须存在"那几条就会照样绿）。 */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

describe('上一条没送出去时怎么处理输入框', () => {
  test('输入框空着：原文放回，作者直接重发', () => {
    assert.deepEqual(planUnsentRestore('', UNSENT), { kind: 'restore', text: UNSENT })
  })

  test('只有空白（作者顺手敲了个空格）也算空着', () => {
    assert.deepEqual(planUnsentRestore('   \n ', UNSENT), { kind: 'restore', text: UNSENT })
  })

  test('原文一字不改地退回：换行与首尾空格是作者自己排的', () => {
    const raw = '  带前导空格\n第二行  '
    assert.deepEqual(planUnsentRestore('', raw), { kind: 'restore', text: raw })
  })

  test('作者已经在打下一句：不许盖掉它 —— 宁可丢上一条也不能吃掉眼前的字', () => {
    assert.deepEqual(planUnsentRestore('那先把第四章', UNSENT), { kind: 'keep' })
  })
})

describe('什么才算"没送出去"', () => {
  test('一帧都没收到 = 后端没开始处理这一轮', () => {
    assert.equal(isUnsentFailure(false), true)
  })

  test('收到过任何一帧就不是没送出去：那是断流，后端还在写', () => {
    assert.equal(isUnsentFailure(true), false, '把这种也算未送达，作者会重发一遍，同一句话长出两轮')
  })
})

/**
 * 第 6 格剩下的那一半（b2 同批定形）：一轮跑到中途断流，界面怎么说。
 *
 * 在这一格之前，那条路径上作者看到的是 `sse.client.ts` 原样透出的英文
 * （`Failed to fetch` / `HTTP error! status: 500`），而且屏幕上那一轮**永远没有终态**
 * ——硬中断既不写 `assistant/message` 也不写 `turn/end`，闭合要等下一次有人打开这条流。
 */
describe('断流那一半（第 6 格）', () => {
  test('那句话与「没送出去」那句不是同一句：两档要说两件不同的事', () => {
    const unsent = '后端没有应答（多半正在重启）。原文已退回输入框，稍等一下再发一次。'
    assert.notEqual(streamBreakNotice(), unsent)
  })

  test('不许把断流说成"没送出去"：那句不许出现"退回输入框"这种承诺', () => {
    // 断流那一轮已经进去了，原文也不在作者手里（输入框是发送时清空的）——
    // 说"已退回"就是假话，说"请重发"会让同一句话长出两轮
    assert.doesNotMatch(streamBreakNotice(), /^原文已退回/)
    assert.match(streamBreakNotice(), /没有退回输入框/, '要正面说一句：这句不在输入框里，别照着上一条重发')
  })

  test('要回答"稿子还在不在"：改过的部分在盘上，没说完的回答没留下', () => {
    const text = streamBreakNotice()
    assert.match(text, /不是稿子丢了/)
    assert.match(text, /留在原处/)
    assert.match(text, /查看改动或撤回/, '要给下一步：那一轮的改动卡就是"我到底改了什么"的答案')
    // 反向：硬中断不写 `assistant/message`，那半段回答确实不在事实源里，不许写成"还能继续看"
    assert.doesNotMatch(text, /回答已保存|可以继续查看/, '那半段回答从未进过事件流，这句会是假话')
    assert.match(text, /没写进记录/)
  })

  test('封条：ChatPanel 接的是 onStreamBreak 这个名字，那句人话也在里面', () => {
    const src = codeOnly(readFileSync(
      fileURLToPath(new URL('../components/chat/ChatPanel.tsx', import.meta.url)),
      'utf8',
    ))
    // `onStreamBreak` 认成"改个名也算命中"是第一轮变异教我的：
    // 写成 `onStreamBreakDisabled:` 时旧的那条 /onStreamBreak/ 照样绿。
    assert.match(src, /onStreamBreak:\s*\(\)\s*=>/, '没有接到这个回调——断流又变回一句英文')
    assert.match(src, /streamBreakNotice\(\)/, '那句人话没被用上')
  })

  test('封条：断流之后真的会去复核那份权威投影（而且等得起后端收尾）', () => {
    const src = codeOnly(readFileSync(
      fileURLToPath(new URL('../hooks/useChatStream.ts', import.meta.url)),
      'utf8',
    ))
    // 认**形状**不认提及：旧的那条 /onStreamBreak…hydrate(/ 在把守卫改成 `if (false)` 之后仍然绿，
    // 因为 `hydrate(` 还在文本里。这里钉的是"这一轮还在场才折"那一层守卫本身。
    assert.match(
      src,
      /if \(streamGenRef\.current === brokenGen\) void hydrate\(/,
      '断流后那次复核没了守卫或压根不发：那一轮永远没有终态，也没有"查看改动 / 撤回"',
    )

    // 延迟必须是**正数**：0 毫秒等于抢在后端把这条会话从取消树上摘掉之前去读，
    // 那一刻它还判定"有活写入方"，未闭合的轮不会被补成 interrupted——读一次、白读一次。
    const delay = /const STREAM_BREAK_HYDRATE_DELAY_MS = (\d+)/.exec(src)
    assert.ok(delay, '没读到那个延迟常量——选择器失效了，这条封条就成了摆设')
    const ms = Number(delay[1])
    assert.ok(ms > 0 && ms <= 2000, `断流复核的延迟是 ${ms}ms：0 是白读，太长作者已经走开了`)
  })
})
