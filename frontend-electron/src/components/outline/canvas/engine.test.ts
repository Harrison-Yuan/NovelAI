/**
 * 画布引擎层的化身测试 —— 纯函数，node --test 直接跑（`npm run test:canvas`）
 *
 * 这一族判据管的全是"换算错一次会怎样"，不是"函数存在不存在"：
 * · **缩放锚点**：光标那个点必须原地不动。少除一次旧 scale，画面就往左上角漂 ——
 *   作者每次 ⌘滚轮都在移动整张画布，而他说不出为什么"东西在跑"。
 * · **拖节点除以 scale**：这是画布最经典的一处错。不除，放大两倍时节点跑两倍快；
 *   于是作者摆的位置永远与他的手差一个倍数，而"摆位置"这件事根本没有落盘，
 *   他下一次刷新看到的东西自己都不认得。
 * · **视角不许进撤销栈**：⌘Z 撤的是作者对大纲做过的动作，不是"他刚才看哪儿"。
 * · **布局的两个轴**：x 来自队列位置（叙事顺序），y 来自归属标签（落在哪一卷）。
 *   这条同时是"不许把本体拍成树"的那一半 —— 输入里没有一个 parent 字段，
 *   所以哪天有人给事件加了 parent，这只文件的形状就先不对了（见那条 `没有父子` 的判据）。
 * · **裁切不许改读数**：看不见 ≠ 不存在。顺序、链线、计数都从全量算。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  clampScale, containerTransform, panBy, screenToWorld, worldToScreen, worldWindow, zoomAt,
} from './viewportMath.ts'
import { beginDrag, dragTo, laneHit } from './dragMath.ts'
import { NODE_W, autoLayout, layoutOutline } from './canvasLayout.ts'
import { visibleNodeIds } from './viewportCull.ts'
import type { CanvasNode } from './outlineCanvas.types.ts'

const event = (id: string, inVolumes: string[] = [], happen = '发生什么'): CanvasNode => ({
  id, kind: 'event', cells: { happen, hook: '', cause: '', new_fact: '', reader_debt: '' },
  inVolumes, adoption: null, source: null,
})
const volume = (id: string, name: string): CanvasNode => ({
  id, kind: 'volume', cells: { name, he_believes: '', end_bet: '' }, inVolumes: [],
  adoption: null, source: null,
})

describe('视口矩阵：容器一只 transform，节点坐标不动', () => {
  test('以光标为锚缩放：那个点原地不动', () => {
    const start = { x: 100, y: 40, scale: 1 }
    const cursor = { x: 300, y: 220 }
    const before = screenToWorld(start, cursor)
    const next = zoomAt(start, 2, cursor)
    const after = screenToWorld(next, cursor)
    assert.ok(Math.abs(before.x - after.x) < 1e-9, `世界 x 漂了：${before.x} → ${after.x}`)
    assert.ok(Math.abs(before.y - after.y) < 1e-9, `世界 y 漂了：${before.y} → ${after.y}`)
    // 反向那一脚也要在：锚点判据若只测放大，"缩小往左上角漂"那种实现照样绿
    const back = zoomAt(next, 0.5, cursor)
    assert.equal(back.scale, 1)
    assert.equal(back.x, start.x)
  })

  test('scale 不许越界，也不许被 NaN/0 带跑', () => {
    assert.equal(clampScale(0.001), 0.2)
    assert.equal(clampScale(99), 2.5)
    assert.equal(clampScale(Number.NaN), 1)
    assert.equal(zoomAt({ x: 0, y: 0, scale: 2.5 }, 2, { x: 10, y: 10 }).scale, 2.5, '已到上限还要放大')
  })

  test('screen 与 world 互逆（拖拽落点算归属靠这一对）', () => {
    const v = { x: -180, y: 60, scale: 0.65 }
    const p = { x: 512, y: 333 }
    const round = worldToScreen(v, screenToWorld(v, p))
    assert.ok(Math.abs(round.x - p.x) < 1e-9 && Math.abs(round.y - p.y) < 1e-9, JSON.stringify(round))
  })

  test('容器 transform 那一串只有一个 translate 与一个 scale', () => {
    const css = containerTransform({ x: 12, y: -7, scale: 1.25 })
    assert.equal(css, 'translate(12px, -7px) scale(1.25)')
    // 全场只有这一处矩阵：出现第二次缩放就是"逐节点算绝对位置"那条回头路
    assert.equal(css.split('scale').length, 2)
  })

  test('平移加在容器上，与 scale 无关', () => {
    const zoomed = { x: 0, y: 0, scale: 3 }
    assert.deepEqual(panBy(zoomed, 50, -20), { x: 50, y: -20, scale: 3 })
  })

  test('可视区那块世界矩形的宽 = 屏幕宽除以 scale', () => {
    const v = { x: 40, y: -10, scale: 2 }
    const w = worldWindow(v, { width: 800, height: 600 })
    assert.ok(Math.abs(w.width - 400) < 1e-9, `裁切会多画一倍：${w.width}`)
    assert.ok(Math.abs(w.height - 300) < 1e-9, String(w.height))
  })
})

describe('拖拽：两种拖是两种量，混一次就全画歪', () => {
  test('拖节点：屏幕位移必须除以 scale 才是画布坐标位移', () => {
    const session = beginDrag({ kind: 'node', id: 'ev_001' }, { x: 100, y: 100 }, { x: 500, y: 200 }, { x: 0, y: 0, scale: 2 })
    const to = dragTo(session, { x: 150, y: 125 })
    assert.deepEqual(to, { x: 525, y: 212.5 }, '放大两倍时节点跑了两倍快（没除以 scale）')
  })

  test('拖画布：改的是容器位移，**不**除以 scale', () => {
    const session = beginDrag({ kind: 'canvas' }, { x: 10, y: 10 }, { x: 3, y: 4 }, { x: 3, y: 4, scale: 2 })
    assert.deepEqual(dragTo(session, { x: 30, y: 10 }), { x: 23, y: 4 })
  })

  test('scale 的地板就是拖拽那一步不除零的凭据', () => {
    // 0 / 负数 / NaN / Infinity 四种坏读数都夹进合法区间：除数恒为正
    for (const bad of [0, -1, Number.NaN, Number.POSITIVE_INFINITY, 0.0001]) {
      assert.ok(clampScale(bad) >= 0.2, `scale=${bad} 夹到了 0 附近：拖拽就要除爆了`)
    }
    assert.equal(clampScale(Number.NaN), 1, '非数字才回落缺省（夹不进任何一档）')
    const session = beginDrag({ kind: 'node', id: 'a' }, { x: 0, y: 0 }, { x: 7, y: 9 }, { x: 0, y: 0, scale: clampScale(0) })
    const to = dragTo(session, { x: 17, y: 29 })
    assert.deepEqual(to, { x: 92, y: 154 }, '按地板算：屏幕 17 位移 = 画布 85 位（scale=0.2）')
  })

  test('落点在哪一道就算哪一卷；道外就是道外（不吸附、不猜）', () => {
    const lanes = [
      { volumeId: 'vol_001', x: 0, y: 0, width: 1000, height: 200 },
      { volumeId: null, x: 0, y: 224, width: 1000, height: 200 },
    ]
    assert.equal(laneHit(lanes, { x: 500, y: 100 }), 'vol_001')
    assert.equal(laneHit(lanes, { x: 500, y: 300 }), null, '「未定卷」那道不是一卷，不该被当成归属认领')
    assert.equal(laneHit(lanes, { x: 5000, y: 5000 }), null)
  })
})

describe('自动布局：两个轴各自来自本体里一件真实的事', () => {
  const events = [event('ev_001', ['vol_001']), event('ev_002', ['vol_001', 'vol_002']), event('ev_003', [])]
  const volumes = [volume('vol_001', '卷一'), volume('vol_002', '卷二')]

  test('x 来自队列位置（叙事顺序），与落在哪一卷无关', () => {
    const laid = layoutOutline({ events, volumes, collapsed: {}, cellCount: 5 })
    const at = (id: string) => laid.nodes.find((n) => n.id === id)
    assert.ok(at('ev_001')!.x < at('ev_002')!.x, '链的顺序反了')
    assert.ok(at('ev_002')!.x < at('ev_003')!.x, '未定卷那条被排到前面去了')
    // 等距：相邻两拍的 x 差 = 一个节点宽 + 一个间隔（"每 3000 字一个钩子"那种密度读得出来）
    const gap = at('ev_002')!.x - at('ev_001')!.x
    assert.equal(gap, at('ev_003')!.x - at('ev_002')!.x)
    assert.equal(gap, NODE_W + 48)
  })

  test('y 来自归属：同一卷的事件一道，没归属的另一道', () => {
    const laid = layoutOutline({ events, volumes, collapsed: {}, cellCount: 5 })
    const y = (id: string) => laid.nodes.find((n) => n.id === id)!.y
    assert.equal(y('ev_001'), y('ev_002'), '同卷的两条被排到不同道')
    assert.notEqual(y('ev_003'), y('ev_001'), '未定卷与卷一混成一道')
    assert.equal(laid.lanes.length, 3, '两道卷 + 一道未定')
    assert.equal(laid.lanes[2]!.volumeId, null)
  })

  test('链是相邻边、归属是虚线：**输入里没有任何父子**', () => {
    const laid = layoutOutline({ events, volumes, collapsed: {}, cellCount: 5 })
    assert.deepEqual(laid.chain, [{ from: 'ev_001', to: 'ev_002' }, { from: 'ev_002', to: 'ev_003' }])
    // ev_002 的首要归属是卷一（它站在那一道里），卷二只能用一条连线说"也在这卷里"
    assert.deepEqual(laid.labels, [{ event: 'ev_002', volume: 'vol_002' }])
    const keys = Object.keys(events[0] ?? {})
    assert.ok(!keys.includes('parent') && !keys.includes('children'), `本体被拍成树了：${keys}`)
    assert.ok(!Object.keys(laid.nodes[0] ?? {}).includes('parentId'))
  })

  test('一条事件只出现一次（多归属不复制成两个假节点）', () => {
    const laid = layoutOutline({ events, volumes, collapsed: {}, cellCount: 5 })
    const ids = laid.nodes.map((n) => n.id)
    assert.equal(ids.length, new Set(ids).size, `同一个节点被画了两遍：${ids}`)
  })

  test('手动摆过的覆盖投影；一键整理 = 丢掉投影，内容一个字节不动', () => {
    const input = { events, volumes, collapsed: {}, cellCount: 5 }
    const laid = layoutOutline({ ...input, manual: { ev_002: { x: 9999, y: 9999 } } })
    assert.equal(laid.nodes.find((n) => n.id === 'ev_002')!.x, 9999)
    const tidy = autoLayout(input)
    assert.notEqual(tidy.nodes.find((n) => n.id === 'ev_002')!.x, 9999)
    // 整理只重排坐标：顺序与格数与链都不许变
    assert.deepEqual(tidy.order, laid.order)
    assert.deepEqual(tidy.chain, laid.chain)
  })

  test('空大纲也要能画（新建第一条时布局不能炸）', () => {
    const laid = layoutOutline({ events: [], volumes: [], collapsed: {}, cellCount: 5 })
    assert.deepEqual(laid.nodes, [])
    assert.deepEqual(laid.chain, [])
    assert.deepEqual(laid.lanes, [], '没有卷就没有道；「未定卷」那道只在**有事件**时才需要')
  })
})

describe('视口外卸载：只决定画哪些 DOM，不决定哪些条目算数', () => {
  const many = Array.from({ length: 50 }, (_, i) => event(`ev_${String(i + 1).padStart(3, '0')}`))
  const laid = layoutOutline({ events: many, volumes: [], collapsed: {}, cellCount: 5 })

  test('裁切确实少画了，而读数仍是全量', () => {
    const visible = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 1 }, { width: 600, height: 600 })
    assert.ok(visible.size > 0, '一帧什么都没画（选择器失效了）')
    assert.ok(visible.size < laid.nodes.length, '根本没裁，这条判据就是摆设')
    assert.equal(laid.order.length, 50, '顺序按可见集算了 ⇒ "第几条"会随滚动跳')
    assert.equal(laid.chain.length, 49, '链按可见集连 ⇒ 滚一下线的数量就变')
  })

  test('选中的那一条永远画出来（作者正在打的字不许凭空消失）', () => {
    const far = 'ev_050'
    const visible = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 1 }, { width: 600, height: 600 }, [far])
    assert.ok(visible.has(far), '裁掉了选区，而 contenteditable 的焦点还在它上面')
  })

  test('缩小之后画得更多，放大之后画得更少（裁切吃 scale）', () => {
    const size = { width: 600, height: 600 }
    const small = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 0.3 }, size)
    const big = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 1.5 }, size)
    assert.ok(small.size > big.size, `${small.size} ≤ ${big.size}：可视区没按 scale 折算`)
  })
})
