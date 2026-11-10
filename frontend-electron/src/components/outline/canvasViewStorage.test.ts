/**
 * 视图态那个落点的判据 —— `npm run test:canvas`
 *
 * 展示层那份东西（视角 / 坐标 / 折叠）**只有一个落点**：这一只文件。
 * 别处想存它，必须先走到这里 —— 否则就会出现"坐标一会儿在 localStorage、一会儿在组件 state、
 * 一会儿进了 `outline.json`"，那三个地方各有各的过期时间，而没人能说出作者看到的布局依据的是哪一份。
 *
 * ⚠️ 组件那一侧**不碰存储**（`test_the_view_state_has_exactly_one_home` 钉的是"组件里搜不到
 * `localStorage`"），所以这一族判据住在项目侧：落点是项目的决定，不是组件的能力。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { loadViewState, saveViewState, viewKey } from './canvasViewStorage.ts'

/** 一只假的存储：能读出真 Storage 读不出的坏形状，也能拒绝写。 */
function fakeStorage(initial: Record<string, string> = {}, options: { throwOnRead?: boolean; throwOnWrite?: boolean } = {}) {
  const data = new Map(Object.entries(initial))
  return {
    data,
    getItem(key: string): string | null {
      if (options.throwOnRead) throw new Error('这台机器的存储被锁了')
      return data.get(key) ?? null
    },
    setItem(key: string, value: string): void {
      if (options.throwOnWrite) throw new Error('配额满了')
      data.set(key, value)
    },
  }
}

describe('按作品分键：换一本书不许带着上一本的布局来', () => {
  test('键里带作品路径', () => {
    assert.ok(viewKey('/tmp/book').includes('/tmp/book'), String(viewKey('/tmp/book')))
    assert.notEqual(viewKey('/tmp/book'), viewKey('/tmp/other'))
  })

  test('读写都落在同一只键上', () => {
    const holder = fakeStorage()
    saveViewState('/tmp/book', { viewport: { x: 1, y: 2, scale: 1.5 }, positions: {}, collapsed: {} }, holder)
    const read = loadViewState('/tmp/book', holder)
    assert.deepEqual(read.viewport, { x: 1, y: 2, scale: 1.5 })
    assert.deepEqual(loadViewState('/tmp/other', holder).viewport, { x: 0, y: 0, scale: 1 }, '别的书读到了这一本的位置')
  })

  test('没有作品路径 ⇒ 什么都不读、什么都不写', () => {
    const holder = fakeStorage()
    saveViewState('', { viewport: { x: 9, y: 9, scale: 2 }, positions: {}, collapsed: {} }, holder)
    assert.equal(holder.data.size, 0, '空路径也写了一份：那是一条没人能读回来的僵尸记录')
    assert.deepEqual(loadViewState('', holder).viewport, { x: 0, y: 0, scale: 1 })
  })
})

describe('来路不明的读数：坏形状只回落成缺省，不炸也不猜', () => {
  test('坏 JSON / 非对象 / 存储读不出来，三种都给一份能画的缺省', () => {
    for (const raw of ['{ 坏掉的', '"一个字符串"', '[1,2,3]', 'null']) {
      const holder = fakeStorage({ [viewKey('/tmp/book')]: raw })
      assert.deepEqual(loadViewState('/tmp/book', holder).viewport, { x: 0, y: 0, scale: 1 }, raw)
    }
    const locked = fakeStorage({}, { throwOnRead: true })
    assert.deepEqual(loadViewState('/tmp/book', locked).viewport, { x: 0, y: 0, scale: 1 })
  })

  test(`scale=0 那份夹进合法区间（拖拽那一步的除数靠这个地板）`, () => {
    const holder = fakeStorage({ [viewKey('/tmp/book')]: JSON.stringify({ viewport: { x: 0, y: 0, scale: 0 } }) })
    assert.equal(loadViewState('/tmp/book', holder).viewport.scale, 0.2)
  })

  test('坐标写成字符串 / NaN 不收：收了整片画布会空白而没有任何报错', () => {
    const holder = fakeStorage({
      [viewKey('/tmp/book')]: JSON.stringify({ positions: { a: { x: '10', y: 2 }, b: { x: Number.NaN, y: 1 }, c: { x: 3, y: 4 } } }),
    })
    assert.deepEqual(loadViewState('/tmp/book', holder).positions, { c: { x: 3, y: 4 } })
  })
})

describe('存不下不许拦住任何一次编辑', () => {
  test('写入抛异常 ⇒ 这里咽掉，不往外抛', () => {
    const holder = fakeStorage({}, { throwOnWrite: true })
    assert.doesNotThrow(() => saveViewState('/tmp/book', { viewport: { x: 1, y: 1, scale: 1 }, positions: {}, collapsed: {} }, holder),
      '布局是**可丢**的那一半（内容才是不能丢的那一半）')
  })

  test('只写视图态那五格：别的东西不跟着进存储', () => {
    const holder = fakeStorage()
    saveViewState('/tmp/book', {
      viewport: { x: 0, y: 0, scale: 1 }, positions: {}, collapsed: {},
      // @ts-expect-error 故意塞一份多余读数：这一头必须把它滤掉
      contents: [{ id: 'ev_001' }],
    }, holder)
    const raw = JSON.parse(holder.data.get(viewKey('/tmp/book'))!)
    assert.deepEqual(Object.keys(raw).sort(), ['collapsed', 'grid', 'positions', 'unassignedOnly', 'viewport'])
  })

  test('网格开关跟着视图态一起存（纯视觉，但下次打开该还是开的）', () => {
    const holder = fakeStorage()
    saveViewState('/tmp/book', {
      viewport: { x: 0, y: 0, scale: 1 }, positions: {}, collapsed: {}, grid: true,
    }, holder)
    assert.equal(loadViewState('/tmp/book', holder).grid, true)
  })

  test('「只看待归组的」也一起存，且**只认真 boolean**（`"yes"` 会被读成开着 ⇒ 整张图自己淡一半）', () => {
    const holder = fakeStorage()
    saveViewState('/tmp/book', {
      viewport: { x: 0, y: 0, scale: 1 }, positions: {}, collapsed: {}, unassignedOnly: true,
    }, holder)
    assert.equal(loadViewState('/tmp/book', holder).unassignedOnly, true)
    assert.equal(
      loadViewState('/tmp/book', fakeStorage({
        [viewKey('/tmp/book')]: JSON.stringify({ unassignedOnly: 'yes' }),
      })).unassignedOnly,
      false,
      '坏读数回落成关着：这一档开着时会淡掉一批卡，"自己开着"比底纹自己开着更难被察觉'
    )
  })
})
