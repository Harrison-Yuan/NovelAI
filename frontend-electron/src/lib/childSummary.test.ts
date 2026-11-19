/**
 * `childSummary.ts` 的化身测试 —— `npm run test:lib`
 *
 * 数字来自子那条投影（P0-1 的读盘路径），这里只做"报了没报"的加和与措辞。
 * 钉的重点正是那几种会说假话的边界：没报过数 ≠ 0、中途打断过 ≠ 没收尾。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { formatChildSummary, summarizeChild } from './childSummary.ts'
import type { TurnView } from '@/types/transcript.types'

function turn(over: Partial<TurnView> = {}): TurnView {
  return {
    turn: 1,
    user_text: '',
    nodes: [],
    answer: '',
    status: 'completed',
    counts: {},
    started_ts: '',
    ended_ts: '',
    metadata: {},
    ...over,
  } as TurnView
}

// 真实一次委派的子投影实测值（session_1_…_sub_94d963d8）：1 轮 / 3 次 read_file / 31028 tokens
const REAL_CHILD = [turn({ counts: { tool_calls: 3, notices: 0 }, metadata: { tokens: 31028 } })]

describe('汇总数字', () => {
  test('一次真实委派的子投影：3 步 · 31k tokens · 已完成', () => {
    assert.equal(formatChildSummary(summarizeChild(REAL_CHILD)), '3 步 · 31k tokens · 已完成')
  })

  test('多轮要加总，不只看第一轮', () => {
    const s = summarizeChild([
      turn({ turn: 1, counts: { tool_calls: 2 }, metadata: { tokens: 1000 } }),
      turn({ turn: 2, counts: { tool_calls: 5 }, metadata: { tokens: 2500 } }),
    ])
    assert.equal(s.steps, 7)
    assert.equal(s.tokens, 3500)
  })

  test('没报过的数不是 0：句子里不能凭空长出"0 步"', () => {
    const s = summarizeChild([turn({})])
    assert.equal(s.steps, null)
    assert.equal(s.tokens, null)
    assert.equal(formatChildSummary(s), '已完成')
  })

  test('报过 0 步就照说 0 步（这与"没报过"是两句话）', () => {
    const s = summarizeChild([turn({ counts: { tool_calls: 0 } })])
    assert.equal(s.steps, 0)
    assert.equal(formatChildSummary(s), '0 步 · 已完成')
  })
})

describe('进行中 / 没收尾 / 已完成', () => {
  test('最后一轮没有终态 = 进行中', () => {
    const s = summarizeChild([turn({ status: null })])
    assert.equal(s.running, true)
    assert.equal(formatChildSummary(s), '进行中')
  })

  test('什么轮都没有 = 进行中（还没开始不等于已完成）', () => {
    const s = summarizeChild([])
    assert.equal(s.running, true)
  })

  test('中途一轮被取消、后面又跑完一轮 = 已完成（"没收尾"在这里是假话）', () => {
    const s = summarizeChild([
      turn({ turn: 1, status: 'interrupted' }),
      turn({ turn: 2, status: 'completed' }),
    ])
    assert.equal(s.running, false)
    assert.equal(s.broken, false)
    assert.equal(formatChildSummary(s), '已完成')
  })

  test('最后一轮撞上限没收尾 = 没收尾', () => {
    assert.equal(formatChildSummary(summarizeChild([turn({ status: 'truncated' })])), '没收尾')
    assert.equal(formatChildSummary(summarizeChild([turn({ status: 'failed' })])), '没收尾')
    assert.equal(formatChildSummary(summarizeChild([turn({ status: 'interrupted' })])), '没收尾')
  })
})

describe('token 数的写法', () => {
  test('1000 以下照写，整千不带 .0，非整千留一位', () => {
    const withTokens = (n: number) =>
      formatChildSummary(summarizeChild([turn({ metadata: { tokens: n } })]))
    assert.equal(withTokens(512), '512 tokens · 已完成')
    assert.equal(withTokens(1000), '1k tokens · 已完成')
    assert.equal(withTokens(1500), '1.5k tokens · 已完成')
    assert.equal(withTokens(31028), '31k tokens · 已完成')
  })
})
