/**
 * 画布引擎层的化身测试 —— 纯函数，node --test 直接跑（`npm run test:canvas`）
 *
 * 这一族判据管的全是"换算错一次会怎样"，不是"函数存在不存在"：
 * · **缩放锚点**：光标那个点必须原地不动。少除一次旧 scale，画面就往左上角漂 ——
 *   用户每次 ⌘滚轮都在移动整张画布，而他说不出为什么"东西在跑"。
 * · **拖节点除以 scale**：这是画布最经典的一处错。不除，放大两倍时节点跑两倍快；
 *   于是用户摆的位置永远与他的手差一个倍数，而"摆位置"这件事根本没进内容，
 *   他下一次刷新看到的东西自己都不认得。
 * · **视角不许进撤销栈**：⌘Z 撤的是他对内容做过的动作，不是"他刚才看哪儿"。
 * · **布局的两个轴**：x 来自队列位置，y 来自归属标签（挂在哪条横道上）。
 *   这条同时是"不许把数据拍成树"的那一半 —— 输入里没有一个 parent 字段，
 *   所以哪天有人给行加了 parent，这只文件的形状就先不对了（见那条"没有父子"的判据）。
 * · **裁切不许改读数**：看不见 ≠ 不存在。顺序、链线、计数都从全量算。
 * · **滚到可见**：只平移、不改缩放，且给的是**最小**那一次移动；已经看得见就一动不动。
 *   少了这一族，"按下＋什么都没发生"就是常态（那条卡在视口外，而渲染了不等于看得见）。
 * · **查与走**：搜索只认那份 schema 声明过的格、一行只出一处；方向键的邻居从**布局**算。
 *   这两条一旦散进组件就会各猜一遍"哪一格算命中""谁算相邻"。
 *
 * ⚠️ 夹具用的是**通用形状**（`sequence` / `lane` / `laneIds`）：这一族判据属于组件，
 * 组件里出现一个项目词汇，它就真的认识那个项目了（`canvasStore.test.ts` 头部同一条理由）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  clampScale, containerTransform, fitViewport, panBy, panToReveal, screenToWorld, worldToScreen, worldWindow, zoomAt,
} from './engine/viewportMath.ts'
import { beginDrag, dragTo, laneDropIndex, laneHit, nodesInRect } from './engine/dragMath.ts'
import { NODE_W, autoLayout, layoutOutline } from './engine/canvasLayout.ts'
import { visibleNodeIds } from './engine/viewportCull.ts'
import { searchNodes, stepHit } from './engine/canvasSearch.ts'
import { focusNodes, stepFocus } from './engine/canvasFocus.ts'
import type { FocusNode } from './engine/canvasFocus.ts'
import type { CanvasNodeData, CanvasSchema } from './types.ts'


const row = (id: string, laneIds: string[] = [], what = '发生什么'): CanvasNodeData => ({
  id, cells: { what, why: '', next: '' }, laneIds,
})
const group = (id: string, title: string): CanvasNodeData => ({
  id, cells: { title, bet: '' }, laneIds: [],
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

  test('适应视图：装得下、居中、不放大；坏读数回落成缺省', () => {
    const v = fitViewport([{ x: 0, y: 0, width: 2000, height: 1000 }], { width: 800, height: 600 }, 40)
    assert.ok(v.scale < 1 && v.scale >= 0.2, `scale=${v.scale}`)
    const center = worldToScreen(v, { x: 1000, y: 500 })
    assert.ok(Math.abs(center.x - 400) < 1e-9 && Math.abs(center.y - 300) < 1e-9,
      `内容中心没落在屏幕中心：${JSON.stringify(center)}`)
    // 两三条内容被撑到满屏只会让人以为画布坏了
    assert.equal(fitViewport([{ x: 0, y: 0, width: 100, height: 100 }], { width: 800, height: 600 }).scale, 1)
    assert.deepEqual(fitViewport([], { width: 800, height: 600 }), { x: 0, y: 0, scale: 1 })
  })
})

describe('拖拽：两种拖是两种量，混一次就全画歪', () => {
  test('拖节点：屏幕位移必须除以 scale 才是画布坐标位移', () => {
    const session = beginDrag({ kind: 'node', id: 'r_001' }, { x: 100, y: 100 }, { x: 500, y: 200 }, { x: 0, y: 0, scale: 2 })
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

  test('落在哪一道就算那一条横道；道外就是道外（不吸附、不猜）', () => {
    const lanes = [
      { laneId: 'g_001', x: 0, y: 0, width: 1000, height: 200 },
      { laneId: null, x: 0, y: 224, width: 1000, height: 200 },
    ]
    assert.deepEqual(laneHit(lanes, { x: 500, y: 100 }), { laneId: 'g_001' })
    // 「没归属」那道**不是**一条横道，但它是一个明确的落点：丢进去 = 从所有横道摘掉。
    // 这里若返回 `null`，归属就只能加、不能减（当时唯一的办法是删掉整卷）。
    assert.deepEqual(laneHit(lanes, { x: 500, y: 300 }), { laneId: null },
      '落在「没归属」道却被当成"什么都没发生"')
    assert.equal(laneHit(lanes, { x: 5000, y: 5000 }), null)
  })

  test('卷卡落点：上半 = 那道之前，下半 = 之后（「没归属」那道不参与排序）', () => {
    const lanes = [
      { laneId: 'g_001', x: 0, y: 0, width: 100, height: 200 },
      { laneId: 'g_002', x: 0, y: 200, width: 100, height: 200 },
      { laneId: null, x: 0, y: 400, width: 100, height: 200 },
    ]
    assert.equal(laneDropIndex(lanes, { x: 10, y: 10 }), 0)
    assert.equal(laneDropIndex(lanes, { x: 10, y: 150 }), 1)
    assert.equal(laneDropIndex(lanes, { x: 10, y: 390 }), 2)
    assert.equal(laneDropIndex(lanes, { x: 10, y: 999 }), 2, '「没归属」那道被算进顺序里了')
  })

  test('框选：碰到哪几张就选哪几张（半边相交也算）', () => {
    const nodes = [
      { id: 'a', x: 0, y: 0, width: 100, height: 50 },
      { id: 'b', x: 400, y: 400, width: 100, height: 50 },
    ]
    assert.deepEqual(nodesInRect(nodes, { x: 50, y: 20, width: 30, height: 30 }), ['a'])
    assert.deepEqual(nodesInRect(nodes, { x: 380, y: 380, width: 30, height: 30 }), ['b'])
    assert.deepEqual(nodesInRect(nodes, { x: 120, y: 0, width: 200, height: 60 }), [], '没碰到也选上了')
  })
})

describe('自动布局：两个轴各自来自数据里一件真实的事', () => {
  const sequence = [row('r_001', ['g_001']), row('r_002', ['g_001', 'g_002']), row('r_003', [])]
  const lane = [group('g_001', '第一组'), group('g_002', '第二组')]
  const input = { sequence, lane, collapsed: {} }

  test('x 来自队列位置，与挂在哪条横道无关', () => {
    const laid = layoutOutline(input)
    const at = (id: string) => laid.nodes.find((n) => n.id === id)
    assert.ok(at('r_001')!.x < at('r_002')!.x, '链的顺序反了')
    assert.ok(at('r_002')!.x < at('r_003')!.x, '没归属那条被排到前面去了')
    // 等距：相邻两行的 x 差 = 一个节点宽 + 一个间隔（密度读得出来）
    const gap = at('r_002')!.x - at('r_001')!.x
    assert.equal(gap, at('r_003')!.x - at('r_002')!.x)
    assert.equal(gap, NODE_W + 48)
  })

  test('y 来自归属：同一条横道的行一道，没归属的另一道', () => {
    const laid = layoutOutline(input)
    const y = (id: string) => laid.nodes.find((n) => n.id === id)!.y
    assert.equal(y('r_001'), y('r_002'), '同一条横道的两行被排到不同道')
    assert.notEqual(y('r_003'), y('r_001'), '没归属与第一道混成一道')
    assert.equal(laid.lanes.length, 3, '两道横道 + 一道没归属')
    assert.equal(laid.lanes[2]!.laneId, null)
  })

  test('链是相邻边、归属是虚线：**输入里没有任何父子**', () => {
    const laid = layoutOutline(input)
    assert.deepEqual(laid.chain, [{ from: 'r_001', to: 'r_002' }, { from: 'r_002', to: 'r_003' }])
    // r_002 的首要归属是第一道（它站在那一道里），第二道只能用一条连线说"也在这组里"
    assert.deepEqual(laid.labels, [{ row: 'r_002', lane: 'g_002' }])
    const keys = Object.keys(sequence[0] ?? {})
    assert.ok(!keys.includes('parent') && !keys.includes('children'), `数据被拍成树了：${keys}`)
    assert.ok(!Object.keys(laid.nodes[0] ?? {}).includes('parentId'))
  })

  test('一行只出现一次（多归属不复制成两个假节点）', () => {
    const laid = layoutOutline(input)
    const ids = laid.nodes.map((n) => n.id)
    assert.equal(ids.length, new Set(ids).size, `同一个节点被画了两遍：${ids}`)
  })

  test('卡高按**自己那一列**的格数算（横道的格子少，卡就该矮）', () => {
    const laid = layoutOutline(input)
    const laneCard = laid.nodes.find((n) => n.id === 'g_001')!
    const rowCard = laid.nodes.find((n) => n.id === 'r_001')!
    assert.ok(laneCard.height < rowCard.height, `横道卡 ${laneCard.height} 不该不比行卡 ${rowCard.height} 矮`)
  })

  test('手动摆过的覆盖投影；一键整理 = 丢掉投影，内容一个字节不动', () => {
    const laid = layoutOutline({ ...input, manual: { r_002: { x: 9999, y: 9999 } } })
    assert.equal(laid.nodes.find((n) => n.id === 'r_002')!.x, 9999)
    const tidy = autoLayout(input)
    assert.notEqual(tidy.nodes.find((n) => n.id === 'r_002')!.x, 9999)
    // 整理只重排坐标：顺序与链都不许变
    assert.deepEqual(tidy.order, laid.order)
    assert.deepEqual(tidy.chain, laid.chain)
  })

  test('空数据也要能画（新建第一条时布局不能炸）', () => {
    const laid = layoutOutline({ sequence: [], lane: [], collapsed: {} })
    assert.deepEqual(laid.nodes, [])
    assert.deepEqual(laid.chain, [])
    assert.deepEqual(laid.lanes, [], '没有横道就没有道；「没归属」那道只在**有行**时才需要')
  })

  test('收起一道：那道变矮、后面的道跟着上移，行不画而条数还在', () => {
    const laid = layoutOutline({ ...input, collapsed: { g_001: true } })
    const first = laid.lanes[0]!
    const second = laid.lanes[1]!
    assert.equal(first.collapsed, true)
    assert.ok(first.height < second.height, '收起了还占着一样的纵向空间 ⇒ 折了个寂寞')
    assert.equal(first.count, 2, '带上那句"还有几条"没有读数')
    assert.equal(laid.nodes.some((node) => node.id === 'r_001'), false,
      '收起那道里的行还在画：它会压在那条矮带子上')
    assert.equal(laid.order.length, 3, '顺序按可见集算了（条数会随折叠跳）')
    // 第二道的 y 必须按第一道**实际高度**接上，而不是"下标 × 固定高"
    assert.equal(second.y, first.y + first.height + 24)
  })

  test('一行写长了，带子跟着长高（卡不再压到下一道）', () => {
    // 一格写满长句（写作场景里这不是极端情况，是常态）—— 按格数算死高度的话，卡会压到下一道
    const long = '这一格写得很长'.repeat(20)
    const short = layoutOutline({
      sequence: [{ id: 'r_001', cells: { what: '短', why: '', next: '' }, laneIds: ['g_001'] }],
      lane: [group('g_001', '第一组')],
      collapsed: {},
    })
    const sequence = [
      { id: 'r_001', cells: { what: long, why: '', next: '' }, laneIds: ['g_001'] },
    ]
    const lane = [group('g_001', '第一组'), group('g_002', '第二组')]
    const laid = layoutOutline({ sequence, lane, collapsed: {} })
    const first = laid.lanes[0]!
    const second = laid.lanes[1]!
    const card = laid.nodes.find((node) => node.id === 'r_001')!
    const shortCard = short.nodes.find((node) => node.id === 'r_001')!
    // 同样三格、同样一条带子：长句那张卡必须**真的更高**（按格数算死时两张一样高）
    assert.ok(card.height > shortCard.height + 60,
      `长文没有把卡撑高：长 ${card.height} / 短 ${shortCard.height}`)
    assert.ok(first.height > 208, `带子没跟着内容长高：${first.height}`)
    assert.ok(card.y + card.height <= first.y + first.height, '卡超出了自己那道')
    assert.ok(second.y >= card.y + card.height, '下一道压在这张卡上（那正是要治的形状）')
  })
})

describe('视口外卸载：只决定画哪些 DOM，不决定哪些条目算数', () => {
  const many = Array.from({ length: 50 }, (_, i) => row(`r_${String(i + 1).padStart(3, '0')}`))
  const laid = layoutOutline({ sequence: many, lane: [], collapsed: {} })

  test('裁切确实少画了，而读数仍是全量', () => {
    const visible = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 1 }, { width: 600, height: 600 })
    assert.ok(visible.size > 0, '一帧什么都没画（选择器失效了）')
    assert.ok(visible.size < laid.nodes.length, '根本没裁，这条判据就是摆设')
    assert.equal(laid.order.length, 50, '顺序按可见集算了 ⇒ "第几条"会随滚动跳')
    assert.equal(laid.chain.length, 49, '链按可见集连 ⇒ 滚一下线的数量就变')
  })

  test('选中的那一条永远画出来（用户正在打的字不许凭空消失）', () => {
    const far = 'r_050'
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

describe('滚到可见：那条卡必须在屏幕上（在视口外 = 作者以为按下没反应）', () => {
  const size = { width: 800, height: 600 }
  const flat = { x: 0, y: 0, scale: 1 }

  test('已经看得见 ⇒ 一个像素都不动（最小平移，不许整屏跳）', () => {
    const next = panToReveal(flat, { x: 100, y: 100, width: 200, height: 100 }, size)
    assert.deepEqual({ x: next.x, y: next.y }, { x: 0, y: 0 }, '本来就看得见还挪 ⇒ 作者以为画布被重置了')
  })

  test('差一点看得见 ⇒ 只挪到刚好贴进边距', () => {
    const next = panToReveal(flat, { x: 900, y: 100, width: 240, height: 120 }, size, 48)
    // 右边缘正好落在 800-48：多一像素都不许（那是"最小"那两个字的判据）
    assert.equal(next.x, -388)
    const shown = worldToScreen(next, { x: 900, y: 100 })
    assert.equal(shown.x + 240, size.width - 48, '没有贴进边距：要么挪多了，要么那条还露不出去')
    assert.equal(next.y, 0, 'y 本来就看得见，不该被顺手挪动')
  })

  test('不许顺手改缩放（定位一条不是替他放大）', () => {
    const next = panToReveal({ x: 0, y: 0, scale: 0.5 }, { x: 2000, y: 2000, width: 100, height: 60 }, size)
    assert.equal(next.scale, 0.5)
    assert.ok(next.x < 0 && next.y < 0, '目标在右下方而视角没往负方向挪：那条还在视口外')
  })

  test('那块比可视区还大 ⇒ 居中（贴边那种放法两边都撒谎）', () => {
    const next = panToReveal(flat, { x: 0, y: 0, width: 2000, height: 100 }, size, 48)
    const center = worldToScreen(next, { x: 1000, y: 50 })
    assert.ok(Math.abs(center.x - size.width / 2) < 1e-9, `没居中：${center.x}`)
  })

  test('放大两倍时按**屏幕像素**判断（换算与 worldToScreen 同源）', () => {
    const zoomed = { x: 0, y: 0, scale: 2 }
    const next = panToReveal(zoomed, { x: 500, y: 0, width: 240, height: 100 }, size, 48)
    const right = worldToScreen(next, { x: 500 + 240, y: 0 })
    assert.equal(right.x, size.width - 48, '没按 scale 折算：放大之后挪的量差一倍')
  })

  test('坏读数（NaN 尺寸 / 容器还没量到）不许动视角', () => {
    assert.equal(panToReveal(flat, { x: Number.NaN, y: 0, width: 100, height: 100 }, size), flat)
    assert.equal(panToReveal(flat, { x: 0, y: 0, width: 100, height: 100 }, { width: 0, height: 0 }), flat)
  })
})

describe('查找：只认那份 schema、一行只出一处、到尽头回绕', () => {
  const SCHEMA: CanvasSchema = {
    sequence: {
      collection: 'rows',
      noun: '一条',
      unit: '项',
      headline: 'what',
      cells: [
        { key: 'what', label: '发生' },
        { key: 'why', label: '为什么' },
        { key: 'next', label: '下一步' },
      ],
    },
    lane: {
      collection: 'groups',
      noun: '一组',
      unit: '组',
      headline: 'title',
      cells: [
        { key: 'title', label: '名字' },
        { key: 'bet', label: '赌什么' },
      ],
    },
  }
  const cellRow = (id: string, cells: Record<string, string>, laneIds: string[] = []): CanvasNodeData => ({
    id, cells: { what: '', why: '', next: '', ...cells }, laneIds,
  })
  const find = (sequence: CanvasNodeData[], lane: CanvasNodeData[], query: string) =>
    searchNodes({ sequence, lane, schema: SCHEMA, query })

  test('空输入 = 零命中（不许演成"全部匹配"）', () => {
    const rows = [cellRow('r_001', { what: '甲' }), cellRow('r_002', { what: '乙' })]
    for (const query of ['', '   ']) {
      assert.deepEqual(find(rows, [], query), [], `空输入找到了 ${find(rows, [], query).length} 条`)
    }
  })

  test('名单外的格不算命中：界面上看不见的东西跳不过去', () => {
    // 这一格里写着那几个字，但那份 schema 没声明它 ⇒ 画布上根本没有这一行可高亮
    const hit = find([cellRow('r_001', { undeclared: '只有这里写着它' })], [], '只有这里写着它')
    assert.deepEqual(hit, [], '跳过去之后没有一格被点亮 ⇒ 比搜不到更难查')
  })

  test('一行两格都命中只出**一处**，且取 headline 那一格', () => {
    const hits = find([cellRow('r_001', { what: '同一句', why: '同一句' })], [], '同一句')
    assert.equal(hits.length, 1, '同一行列了两处 ⇒ 连按两次回车会停在同一张卡上两次，那是计数在说谎')
    assert.equal(hits[0]?.cellKey, 'what')
    assert.equal(hits[0]?.column, 'sequence')
  })

  test('headline 排在名单**后面**时仍然优先（那份名单的顺序是版面，不是身份）', () => {
    const reordered: CanvasSchema = {
      ...SCHEMA,
      sequence: {
        ...SCHEMA.sequence,
        headline: 'next',
        cells: [
          { key: 'what', label: '发生' },
          { key: 'why', label: '为什么' },
          { key: 'next', label: '下一步' },
        ],
      },
    }
    const hits = searchNodes({
      sequence: [cellRow('r_001', { what: '两处都写', why: '两处都写', next: '两处都写' })],
      lane: [],
      schema: reordered,
      query: '两处都写',
    })
    assert.equal(hits.length, 1)
    assert.equal(hits[0]?.cellKey, 'next', '高亮点到了名单里第一格而不是调用方点名的那一格：那一行有两处时作者会看岔')
  })

  test('大小写不敏感（拉丁混排的书名人名常撞大小写）', () => {
    assert.equal(find([cellRow('r_001', { next: 'Alpha Beta' })], [], 'alpha').length, 1)
  })

  test('顺序 = 队列在前、横道按平表在后（逐条跳就是顺着读一遍这张画布）', () => {
    const rows = [
      cellRow('r_001', { what: '都写着它' }),
      cellRow('r_002', { why: '都写着它' }),
    ]
    const groups = [
      { id: 'g_001', cells: { title: '别的', bet: '都写着它' }, laneIds: [] },
      { id: 'g_002', cells: { title: '都写着它', bet: '' }, laneIds: [] },
    ]
    assert.deepEqual(
      find(rows, groups, '都写着它').map((h) => h.id),
      ['r_001', 'r_002', 'g_001', 'g_002']
    )
    // 横道那一格取的是它自己那份名单里的命中（`bet` 而非 headline）：高亮别猜错格子
    assert.equal(find(rows, groups, '都写着它')[2]?.cellKey, 'bet')
  })

  test('逐条跳：到尽头**回绕**（画布上按一个键没反应是最容易被当成 bug 的事）', () => {
    assert.equal(stepHit(0, -1, 1), -1, '一处命中都没有时不许编出第 0 处')
    assert.equal(stepHit(3, -1, 1), 0, '第一次回车该落在第 1 处')
    assert.equal(stepHit(3, -1, -1), 2, '反向第一次该落在最后处')
    assert.equal(stepHit(3, 0, -1), 2)
    assert.equal(stepHit(3, 2, 1), 0)
    assert.equal(stepHit(3, 1, 1), 2, '正常那一趟也要走一格')
    assert.equal(stepHit(1, 0, 1), 0, '只有一处时回绕仍是它自己')
  })
})

describe('方向键漫游：邻居从布局算，链有头尾（与查找那一族不同形）', () => {
  const sequence = [row('r_001', ['g_001']), row('r_002', ['g_001', 'g_002']), row('r_003', [])]
  const lane = [group('g_001', '第一组'), group('g_002', '第二组')]
  const laid = layoutOutline({ sequence, lane, collapsed: {} })

  test('`order` 的来源：队列取列表位置，横道卡取平表位置', () => {
    const nodes = focusNodes(laid)
    const at = (id: string) => nodes.find((n) => n.id === id)
    assert.equal(at('r_001')?.order, 0)
    assert.equal(at('r_003')?.order, 2, '没归属那条被排到链外去了')
    assert.equal(at('g_001')?.order, 0)
    assert.equal(at('g_002')?.order, 1, '横道卡的顺序没取平表位置')
  })

  test('队列的 ←/→ 走的是**链**（与它挂在哪条横道无关），边界不回绕', () => {
    const walk = (current: string | null, direction: 'left' | 'right') =>
      stepFocus({ nodes: focusNodes(laid), chain: laid.order, current, direction })
    assert.equal(walk('r_001', 'right'), 'r_002')
    assert.equal(walk('r_002', 'left'), 'r_001')
    assert.equal(walk('r_003', 'right'), 'r_003', '链的尽头回绕 ⇒ 分不清自己在第几拍（那一族属于查找，不属于这里）')
    assert.equal(walk('r_001', 'left'), 'r_001')
  })

  test('横道卡的 ←/→ 走它自己那张平表（横道不在链上，给它链的邻居是撒谎）', () => {
    const walk = (current: string, direction: 'left' | 'right') =>
      stepFocus({ nodes: focusNodes(laid), chain: laid.order, current, direction })
    assert.equal(walk('g_001', 'right'), 'g_002')
    assert.equal(walk('g_002', 'right'), 'g_002')
    assert.equal(walk('g_002', 'left'), 'g_001')
  })

  test('空选区起手落链头/链尾（刚开一扇窗按方向键 = 从这里开始读）', () => {
    const start = (direction: 'left' | 'right') =>
      stepFocus({ nodes: focusNodes(laid), chain: laid.order, current: null, direction })
    assert.equal(start('left'), 'r_001')
    assert.equal(start('right'), 'r_003')
  })

  test('↑/↓：竖直方向严格分离的那些卡里，先垂直距离、再水平距离', () => {
    const nodes: FocusNode[] = [
      { id: 'top_left', kind: 'sequence', x: 0, y: 0, width: 100, height: 50, order: 0 },
      { id: 'top_right', kind: 'sequence', x: 400, y: 0, width: 100, height: 50, order: 1 },
      { id: 'here', kind: 'sequence', x: 380, y: 200, width: 100, height: 50, order: 2 },
    ]
    const chain = ['top_left', 'top_right', 'here']
    // 同一档垂直距离里取 x 中心最近的那一张：`top_right` 中心 450 比 `top_left` 中心 50 更靠近 430
    assert.equal(stepFocus({ nodes, chain, current: 'here', direction: 'up' }), 'top_right')
    assert.equal(stepFocus({ nodes, chain, current: 'top_left', direction: 'down' }), 'here')
    // 头顶上什么都没有 ⇒ 停在原地（不许跳到别的横道上去演一次"我动了"）
    assert.equal(stepFocus({ nodes, chain, current: 'top_right', direction: 'up' }), 'top_right')
  })

  test('没有任何卡时不编出一个 id', () => {
    assert.equal(stepFocus({ nodes: [], chain: [], current: null, direction: 'right' }), null)
  })
})
