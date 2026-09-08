/**
 * `sessionTabs.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"恢复出错误的 tab"那几种坏形状：串到别的作品、
 * 恢复已删章节、作者明明关掉了却又冒出来。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { MAX_WORKS, readTabs, sameTabs, shouldWriteTabs, writeTabs } from './sessionTabs.ts'

const WORK = 'a1b2c3'
const OTHER = 'x9y8z7'
const KNOWN = ['chapter_00001', 'chapter_00002', 'chapter_00003']

function snapshot(workId: string, ids: string[], activeId: string | null): string {
  return JSON.stringify({ [workId]: { ids, activeId } })
}

describe('读回上次开着的 tab', () => {
  test('只有这本书的快照会被用上（章节 id 每本书都有 chapter_00001）', () => {
    const raw = snapshot(WORK, KNOWN.slice(0, 2), 'chapter_00002')
    assert.deepEqual(readTabs(raw, WORK, KNOWN), { ids: KNOWN.slice(0, 2), activeId: 'chapter_00002' })
    assert.deepEqual(readTabs(raw, OTHER, ['chapter_00001']), { ids: [], activeId: null }, (
      '换作品时把上一本的 tab 搬过来 = 恢复出一堆指向别的书的入口'
    ))
  })

  test('被删掉的章节不恢复，也不许把激活位留在它身上', () => {
    const raw = snapshot(WORK, ['chapter_00001', 'chapter_00002', 'chapter_00009'], 'chapter_00009')
    const tabs = readTabs(raw, WORK, KNOWN)
    assert.deepEqual(tabs.ids, KNOWN.slice(0, 2), '第 9 章已经不存在了，不该留一个点开空白的 tab')
    assert.equal(tabs.activeId, 'chapter_00002', '激活那章没了就退回还活着的最后一个（不是第一个）')
  })

  test('激活章可以不在 tab 列表里（当前章节由别处直接置入是合法形状）', () => {
    const raw = snapshot(WORK, ['chapter_00001'], 'chapter_00003')
    assert.deepEqual(readTabs(raw, WORK, KNOWN), {
      ids: ['chapter_00001'],
      activeId: 'chapter_00003',
    }, '它确实存在，回退到最后那个 tab 反而改了作者当时的状态')
  })

  test('快照里重复的 id 只算一格（tab 条永不重复是 store 的规矩，读回来也得守住）', () => {
    const raw = JSON.stringify({ [WORK]: { ids: ['chapter_00001', 'chapter_00001'], activeId: null } })
    assert.deepEqual(readTabs(raw, WORK, KNOWN).ids, ['chapter_00001'])
  })

  test('一条记录都没有 = 没有快照，而不是崩', () => {
    for (const bad of [null, undefined, '', '{}', 'not json', '[]', 'null']) {
      assert.deepEqual(readTabs(bad, WORK, KNOWN), { ids: [], activeId: null }, `输入 ${bad}`)
    }
  })

  test('某一部作品的条目坏掉，不连累其它部', () => {
    const raw = JSON.stringify({
      [WORK]: { ids: ['chapter_00001'], activeId: 'chapter_00001' },
      broken: { ids: 'not an array' },
      alsobroken: null,
    })
    assert.deepEqual(readTabs(raw, WORK, KNOWN).ids, ['chapter_00001'])
    assert.deepEqual(readTabs(raw, 'broken', KNOWN), { ids: [], activeId: null })
  })

  test('没有 workId 就问不出任何东西（也不该去猜最近那本）', () => {
    assert.deepEqual(readTabs(snapshot(WORK, KNOWN, KNOWN[0]), '', KNOWN), {
      ids: [], activeId: null,
    })
  })
})

describe('写下这次的 tab', () => {
  test('作者把 tab 全关了也要记住 —— 重开不该又冒出来', () => {
    const raw = writeTabs(snapshot(WORK, KNOWN, KNOWN[2]), WORK, { ids: [], activeId: null })
    assert.deepEqual(readTabs(raw, WORK, KNOWN), { ids: [], activeId: null })
  })

  test('写另一本书不许动这本', () => {
    const before = snapshot(WORK, ['chapter_00001'], 'chapter_00001')
    const after = writeTabs(before, OTHER, { ids: ['chapter_00002'], activeId: 'chapter_00002' })
    assert.deepEqual(readTabs(after, WORK, KNOWN), { ids: ['chapter_00001'], activeId: 'chapter_00001' })
    assert.deepEqual(readTabs(after, OTHER, KNOWN), { ids: ['chapter_00002'], activeId: 'chapter_00002' })
  })

  test('超过上限挤掉最久没碰的，刚写的那本一定活着', () => {
    let raw = '{}'
    for (let i = 0; i < MAX_WORKS + 5; i++) {
      raw = writeTabs(raw, `w${i}`, { ids: ['chapter_00001'], activeId: 'chapter_00001' })
    }
    const store = JSON.parse(raw)
    assert.equal(Object.keys(store).length, MAX_WORKS)
    assert.equal(store.w0, undefined, '最旧的那本该被挤掉')
    assert.ok(store[`w${MAX_WORKS + 4}`], '最后写的必须在')
  })

  test('反复写同一本不会把它挤掉（写一次就是"刚碰过"）', () => {
    let raw = '{}'
    for (let i = 0; i < MAX_WORKS + 3; i++) {
      raw = writeTabs(raw, WORK, { ids: ['chapter_00001'], activeId: 'chapter_00001' })
    }
    assert.ok(JSON.parse(raw)[WORK], '一直只动这一本，它不该被自己的写入挤出去')
  })

  test('写已有的那本等于把它挪到最新，被挤的该是别的书', () => {
    let raw = '{}'
    for (let i = 0; i < MAX_WORKS; i++) {
      raw = writeTabs(raw, `w${i}`, { ids: ['chapter_00001'], activeId: 'chapter_00001' })
    }
    raw = writeTabs(raw, 'w0', { ids: ['chapter_00007'], activeId: 'chapter_00007' }) // 一直在用 w0
    raw = writeTabs(raw, 'fresh', { ids: ['chapter_00001'], activeId: 'chapter_00001' }) // 挤掉一本
    const store = JSON.parse(raw)
    assert.equal(Object.keys(store).length, MAX_WORKS)
    assert.deepEqual(store.w0, { ids: ['chapter_00007'], activeId: 'chapter_00007' }, '刚写过的不该被当成最旧')
    assert.equal(store.w1, undefined, 'w0 挪到最新之后，最旧的是 w1')
  })

  test('没有 workId 的写入是空操作', () => {
    const raw = snapshot(WORK, KNOWN, null)
    assert.equal(writeTabs(raw, '', { ids: [], activeId: null }), raw)
  })
})

describe('变更判定', () => {
  test('顺序变了就是变了（tab 条的顺序是作者点出来的）', () => {
    assert.equal(sameTabs({ ids: ['1', '2'], activeId: null }, { ids: ['2', '1'], activeId: null }), false)
    assert.equal(sameTabs({ ids: ['1'], activeId: '1' }, { ids: ['1'], activeId: '1' }), true)
    assert.equal(sameTabs({ ids: ['1'], activeId: '1' }, { ids: ['1'], activeId: null }), false)
  })
})

describe('该不该写快照', () => {
  const tabs = (ids: string[], activeId: string | null = ids[0] ?? null) => ({ ids, activeId })

  test('第一次看到这本书：不写。此刻列表还是上一本的残留，写下去就盖掉这本要恢复的那份', () => {
    assert.equal(shouldWriteTabs(null, { workId: WORK, tabs: tabs(['chapter_00001']) }), false)
  })

  test('换书那一帧：不写（章节 id 跨书撞号，那一刻的列表永远属于旧书）', () => {
    const onA = { workId: WORK, tabs: tabs(['chapter_00001', 'chapter_00002']) }
    // B 里少一章，过滤后残留与 A 不同 —— 只比列表内容是不够的，必须认得"这是另一本书"
    const switchedToB = { workId: OTHER, tabs: tabs(['chapter_00001']) }
    assert.equal(shouldWriteTabs(onA, switchedToB), false, (
      'B 的快照被 A 的残留盖掉 = 重启后 B 恢复出 A 的章节'
    ))
  })

  test('同一本书：列表变了才写，没变就别碰 localStorage（打字、拉正文都会惊动订阅）', () => {
    const prev = { workId: WORK, tabs: tabs(['chapter_00001']) }
    assert.equal(shouldWriteTabs(prev, { workId: WORK, tabs: tabs(['chapter_00001']) }), false)
    assert.equal(shouldWriteTabs(prev, { workId: WORK, tabs: tabs(['chapter_00001', 'chapter_00002']) }), true)
    assert.equal(shouldWriteTabs(prev, { workId: WORK, tabs: tabs([]) }), true, '作者把 tab 关光了，这也得记住')
    assert.equal(
      shouldWriteTabs(prev, { workId: WORK, tabs: tabs(['chapter_00001'], 'chapter_00003') }),
      true,
      '列表没变但激活那格变了：恢复出来停在哪儿也是状态',
    )
  })

  test('切回来再切走：认得是同一本之后就该照写（换书那一帧过后不再是残留）', () => {
    const switchedToB = { workId: OTHER, tabs: tabs(['chapter_00001']) }
    assert.equal(shouldWriteTabs(switchedToB, { workId: OTHER, tabs: tabs(['chapter_00001', 'chapter_00003']) }), true)
  })
})
