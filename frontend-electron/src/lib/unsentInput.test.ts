/**
 * `unsentInput.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是两件会静默丢东西的事：把作者刚打的新的一句盖掉，
 * 以及把"跑到一半断了"错判成"没送出去"从而诱导重发。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { isUnsentFailure, planUnsentRestore } from './unsentInput.ts'

const UNSENT = '把第三章的结尾改紧凑一点\n别动伏笔'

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
