/**
 * `childFetch.ts` 的化身测试 —— `node --experimental-strip-types --test src/lib/childFetch.test.ts`
 *
 * 钉的是"回看历史时展开委派格，到底该不该去读子那条流"。
 * 反面案例就是这次要修的病：判据含糊过一次，展开只剩一个 session id（读没读过都说不出）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  forgetChild,
  markFailed,
  markFilled,
  requestChild,
  type ChildStates,
} from './childFetch.ts'

const NO_FLIGHT: ReadonlySet<string> = new Set()
const KID = 'session_1_A_sub_deadbeef'

describe('展开委派格 → 读盘', () => {
  test('第一次展开必须去读', () => {
    const r = requestChild({}, KID, NO_FLIGHT)
    assert.equal(r.read, true)
    assert.equal(r.states[KID], 'loading')
  })

  test('在途时再展开不许变成第二个请求', () => {
    const r = requestChild({ [KID]: 'idle' }, KID, new Set([KID]))
    assert.equal(r.read, false)
  })

  test('loading / ready 都不再读 —— ready 包含"实时补丁正在写那一格"', () => {
    for (const state of ['loading', 'ready'] as const) {
      const r = requestChild({ [KID]: state }, KID, NO_FLIGHT)
      assert.equal(r.read, false, `${state} 时不该再发 GET`)
      assert.equal(r.states[KID], state, '拒绝时不许改判据')
    }
  })

  test('failed 可以再读（界面上那个「再读一次」按的就是这条）', () => {
    const r = requestChild(markFailed({}, KID), KID, NO_FLIGHT)
    assert.equal(r.read, true)
    assert.equal(r.states[KID], 'loading')
  })

  test('没有 session id 就没有可读的东西', () => {
    const r = requestChild({}, '', NO_FLIGHT)
    assert.equal(r.read, false)
  })

  test('判据不改调用方那份 states（React state 必须换对象而不是就地改）', () => {
    const before: ChildStates = { other: 'ready' }
    const r = requestChild(before, KID, NO_FLIGHT)
    assert.deepEqual(before, { other: 'ready' })
    assert.notEqual(r.states, before)
  })
})

describe('那一格里有没有东西', () => {
  test('填上就是 ready：与"从没读过"必须能分开', () => {
    const filled = markFilled({}, KID)
    assert.equal(filled[KID], 'ready')
    assert.equal(requestChild(filled, KID, NO_FLIGHT).read, false)
  })

  test('实时流每帧都填同一格也只改一次（同值就还原对象，省掉一次重渲染）', () => {
    const once = markFilled({}, KID)
    assert.equal(markFilled(once, KID), once)
  })

  test('清空桶必须连"读过了"一起清空', () => {
    // 否则回到父那一格再展开，界面会拿 ready + 空 turns 说话：
    // "它没留下过程" —— 而真相是"这里还没看过"
    const filled = markFilled({}, KID)
    const forgotten = forgetChild(filled, KID)
    assert.equal(KID in forgotten, false)
    assert.equal(requestChild(forgotten, KID, NO_FLIGHT).read, true)
  })

  test('forget 一个本来就没有的格子，还原对象', () => {
    const states: ChildStates = { other: 'ready' }
    assert.equal(forgetChild(states, KID), states)
  })
})
