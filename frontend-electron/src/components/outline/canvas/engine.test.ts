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
 * · **布局的两个轴**：x 来自拓扑层级（因果边的走向），y 来自同层序号。输入里没有
 *   一个 parent 字段 —— 哪天有人给行加了 parent，这只文件的形状就先不对了。
 * · **裁切不许改读数**：看不见 ≠ 不存在。顺序、边、计数都从全量算。
 * · **滚到可见**：只平移、不改缩放，且给的是**最小**那一次移动；已经看得见就一动不动。
 * · **查与走**：搜索只认那份 schema 声明过的格、一行只出一处；方向键的邻居从**布局**算。
 *
 * ⚠️ 夹具用的是**通用形状**（`event` / `group` / `thread` / `edge`）：这一族判据属于组件，
 * 组件里出现一个项目词汇，它就真的认识那个项目了（`canvasStore.test.ts` 头部同一条理由）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  clampScale, containerTransform, fitViewport, panBy, panToReveal, screenToWorld, worldToScreen, worldWindow, zoomAt,
} from './engine/viewportMath.ts'
import { beginDrag, dragTo, nodesInRect } from './engine/dragMath.ts'
import { NODE_MAX_H, NODE_W, autoLayout, layoutOutline } from './engine/canvasLayout.ts'
import { edgeCurve } from './engine/edgeGeometry.ts'
import type { LayoutNode } from './engine/canvasLayout.ts'
import { connectProblem, newFromProblem, nodeAt, portPoint } from './engine/connectMath.ts'
import { snapToGuides } from './engine/alignGuides.ts'
import { alignMoves, distributeMoves } from './engine/arrangeNodes.ts'
import { miniMapView, miniPoint, viewportCenteredOn, worldAtMini } from './engine/minimap.ts'
import { GRID_UNIT, gridStep, gridStyle } from './engine/canvasGrid.ts'
import { visibleNodeIds } from './engine/viewportCull.ts'
import { searchNodes, stepHit } from './engine/canvasSearch.ts'
import { focusNodes, stepFocus } from './engine/canvasFocus.ts'
import type { FocusNode } from './engine/canvasFocus.ts'
import { LANE_TONES, arcPath, laneAnchors, laneBounds, laneStripe, laneTone, laneToneVars } from './engine/laneMath.ts'
import type { CanvasEdge, CanvasNodeData, CanvasSchema } from './types.ts'

const event = (id: string, what = '发生什么'): CanvasNodeData => ({
  id, cells: { what, why: '', next: '' },
})
const edge = (id: string, from: string, to: string, main = true): CanvasEdge => ({ id, from, to, main })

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

describe('自动布局：一张因果图，x 来自拓扑层级、y 来自同层序号', () => {
  const events = [event('r_001'), event('r_002'), event('r_003')]
  const edges = [edge('e_1', 'r_001', 'r_002'), edge('e_2', 'r_002', 'r_003')]
  // `leadKey: 'what'` 是新版面必须传的：卡面只画**那一格**正文，估高数的是它的行数。
  // 不传就按"正文零行"估 —— 那是保底高度，正是上一版「待批」被裁掉的成因。
  const input = { events, edges, collapsed: {}, leadKey: 'what' }

  test('卡片的标称尺寸被钉住（100% 缩放时 500 宽、最多 260 高）', () => {
    // 这是作者定的版面契约：卡上是预览，编辑在右侧抽屉里做。
    // 写死在这里是有意的 —— 谁把宽度改回 240 / 把高度放开，这一条就红。
    assert.equal(NODE_W, 500)
    assert.equal(NODE_MAX_H, 260)
    const tall = layoutOutline({
      events: [{ id: 'tall', cells: { what: '这一格长得离谱'.repeat(200) }, groupIds: ['g1'] }],
      edges: [],
      collapsed: {},
      leadKey: 'what',
    })
    assert.equal(tall.nodes[0]!.width, 500, '卡宽不是标称的 500')
    // 满配那张卡 = 抬头 44 + 标签 28 + 正文 5 行 120 + 读数 26 + 底行 34 = 252。
    // 它是**挂满东西**的高度，仍 <= 标称 260；再多一行正文就要顶破，所以截断停在 5 行。
    assert.equal(tall.nodes[0]!.height, 252, '满配卡的高度与 CSS 那套版面尺寸脱节了')
    assert.ok(tall.nodes[0]!.height <= NODE_MAX_H, '长文把卡撑过了标称高度')
  })

  test('x 来自拓扑层级，因果从左到右', () => {
    const laid = layoutOutline(input)
    const at = (id: string) => laid.nodes.find((n) => n.id === id)!
    assert.ok(at('r_001').x < at('r_002').x, '链的顺序反了')
    assert.ok(at('r_002').x < at('r_003').x, '因果方向反了')
    const gap = at('r_002').x - at('r_001').x
    assert.equal(gap, at('r_003').x - at('r_002').x)
    assert.equal(gap, NODE_W + 48)
  })

  test('分叉与合入落在同一层：y 错开不重叠', () => {
    const laid = layoutOutline({
      events: [event('a'), event('b'), event('c')],
      edges: [edge('e1', 'a', 'b'), edge('e2', 'a', 'c', false)],
      collapsed: {},
    })
    const b = laid.nodes.find((n) => n.id === 'b')!
    const c = laid.nodes.find((n) => n.id === 'c')!
    assert.equal(b.x, c.x, '分叉出来的两场戏没落在同一层')
    assert.notEqual(b.y, c.y, '同一层的两场戏叠在一起了')
  })

  test('主线节点排在同层上方，且标记主线', () => {
    const laid = layoutOutline({
      events: [event('a'), event('b'), event('c')],
      edges: [edge('e1', 'a', 'b'), edge('e2', 'a', 'c', false)],
      collapsed: {},
    })
    const b = laid.nodes.find((n) => n.id === 'b')!
    const c = laid.nodes.find((n) => n.id === 'c')!
    assert.equal(b.main, true)
    assert.equal(c.main, false)
    assert.ok(b.y < c.y, '主线那条没排在同层上方')
  })

  test('层内按上游重心排序：交叉的支线被捋顺', () => {
    const laid = layoutOutline({
      events: [event('a'), event('b'), event('c'), event('d')],
      edges: [edge('e1', 'a', 'd', false), edge('e2', 'b', 'c', false)],
      collapsed: {},
    })
    const at = (id: string) => laid.nodes.find((n) => n.id === id)!
    let crossings = 0
    for (let i = 0; i < laid.edges.length; i += 1) {
      for (let j = i + 1; j < laid.edges.length; j += 1) {
        const one = laid.edges[i]!
        const other = laid.edges[j]!
        if ((at(one.from).y - at(other.from).y) * (at(one.to).y - at(other.to).y) < 0) crossings += 1
      }
    }
    // 输入顺序是 a,b / c,d，照单全收的话 a→d 与 b→c 必交叉
    assert.equal(crossings, 0, '支线还交叉着：层内次序没按上游重心排')
  })

  test('重心排序是纯函数：同一张图跑两遍，坐标一个字节不差', () => {
    const messy = {
      events: [event('a'), event('b'), event('c'), event('d'), event('e')],
      edges: [edge('e1', 'a', 'd', false), edge('e2', 'b', 'c', false), edge('e3', 'c', 'e', false)],
      collapsed: {},
    }
    assert.deepEqual(layoutOutline(messy), layoutOutline(messy))
  })

  test('边原样带出，main 标记不丢', () => {
    const laid = layoutOutline(input)
    assert.deepEqual(
      laid.edges.map((e) => [e.from, e.to, e.main]),
      [['r_001', 'r_002', true], ['r_002', 'r_003', true]]
    )
  })

  test('order = 事件顺序（主线方向从左到右）', () => {
    const laid = layoutOutline(input)
    assert.deepEqual(laid.order, ['r_001', 'r_002', 'r_003'])
  })

  test('孤立节点也有层级 0（不被边指着也画得出）', () => {
    const laid = layoutOutline({
      events: [event('solo'), event('a'), event('b')],
      edges: [edge('e', 'a', 'b')],
      collapsed: {},
    })
    assert.equal(laid.nodes.find((n) => n.id === 'solo')!.x, 32, '孤立节点没落到第 0 层')
  })

  test('手动摆过的覆盖投影；一键整理 = 丢掉投影，内容一个字节不动', () => {
    const laid = layoutOutline({ ...input, manual: { r_002: { x: 9999, y: 9999 } } })
    assert.equal(laid.nodes.find((n) => n.id === 'r_002')!.x, 9999)
    const tidy = autoLayout(input)
    assert.notEqual(tidy.nodes.find((n) => n.id === 'r_002')!.x, 9999)
    assert.deepEqual(tidy.order, laid.order)
    assert.deepEqual(tidy.edges, laid.edges)
  })

  test('空数据也要能画（新建第一条时布局不能炸）', () => {
    const laid = layoutOutline({ events: [], edges: [], collapsed: {} })
    assert.deepEqual(laid.nodes, [])
    assert.deepEqual(laid.edges, [])
    assert.deepEqual(laid.order, [])
  })

  test('收起一张卡：高度压到最小', () => {
    const laid = layoutOutline({ ...input, collapsed: { r_001: true } })
    const first = laid.nodes.find((n) => n.id === 'r_001')!
    const second = laid.nodes.find((n) => n.id === 'r_002')!
    // 104 = 抬头 44 + 读数 26 + 底行 34：**正文可以不画，控件不能裁**。
    // 上一版这里写的是 34（只剩一条抬头），那句「待批」就是这样消失的。
    assert.equal(first.height, 104)
    assert.ok(first.height < second.height, '收起了还占着一样的纵向空间 ⇒ 折了个寂寞')
  })

  test('一行写长了，卡跟着长高（到标称高度为止）', () => {
    const long = '这一格写得很长'.repeat(40)
    const shortLaid = layoutOutline({ events: [event('s', '短')], edges: [], collapsed: {}, leadKey: 'what' })
    const longLaid = layoutOutline({
      events: [{ id: 'l', cells: { what: long, why: '', next: '' } }], edges: [], collapsed: {}, leadKey: 'what',
    })
    assert.ok(longLaid.nodes[0]!.height > shortLaid.nodes[0]!.height + 60,
      `长文没有把卡撑高：长 ${longLaid.nodes[0]!.height} / 短 ${shortLaid.nodes[0]!.height}`)
  })
})

describe('连线：端口、落点、四类不合法', () => {
  const card = (id: string, x: number, y: number): LayoutNode => ({
    id, x, y, width: NODE_W, height: NODE_MAX_H, main: false,
  })
  const link = (id: string, from: string, to: string, main = true) => ({ id, from, to, main })

  test('端口在卡片左右中点（预览线与落地边共用这一份坐标）', () => {
    assert.deepEqual(portPoint(card('a', 10, 20), 'out'), { x: 10 + NODE_W, y: 20 + NODE_MAX_H / 2 })
    assert.deepEqual(portPoint(card('a', 10, 20), 'in'), { x: 10, y: 20 + NODE_MAX_H / 2 })
  })

  test('落点只在卡片矩形里才算；卡与卡之间的空白 = 新建', () => {
    const nodes = [card('a', 0, 0), card('b', NODE_W + 100, 0)]
    assert.equal(nodeAt(nodes, { x: 250, y: 100 })?.id, 'a')
    assert.equal(nodeAt(nodes, { x: NODE_W + 20, y: 100 }), undefined, '两卡之间也算命中')
    assert.equal(nodeAt(nodes, { x: -10, y: 0 }), undefined)
  })

  test('自连 / 重复被拒', () => {
    assert.equal(connectProblem([], 'a', 'a', true), 'self')
    const edges = [link('e1', 'a', 'b', false)]
    assert.equal(connectProblem(edges, 'a', 'b', true), 'duplicate', '重复与主线标记无关')
    // 反向连着一条已有边 = 两步环，先被「成环」拦住（不是"另一条因果"）
    assert.equal(connectProblem(edges, 'b', 'a', false), 'cycle')
  })

  test('成环被拒：多跳也要拦住，支线同样不许成环', () => {
    const edges = [link('e1', 'a', 'b'), link('e2', 'b', 'c')]
    assert.equal(connectProblem(edges, 'c', 'a', true), 'cycle')
    assert.equal(connectProblem(edges, 'c', 'a', false), 'cycle', '支线也不许绕回自己')
    assert.equal(connectProblem(edges, 'b', 'a', false), 'cycle')
  })

  test('主线单一路径：一个后继、一个前驱；分叉/合入只能走支线', () => {
    const edges = [link('e1', 'a', 'b')]
    assert.equal(connectProblem(edges, 'a', 'c', true), 'mainOut')
    assert.equal(connectProblem(edges, 'd', 'b', true), 'mainIn')
    assert.equal(connectProblem(edges, 'a', 'c', false), null)
    assert.equal(connectProblem(edges, 'd', 'b', false), null)
  })

  test('空图第一条边：主线支线都合法', () => {
    assert.equal(connectProblem([], 'a', 'b', true), null)
    assert.equal(connectProblem([], 'a', 'b', false), null)
  })

  test('松手在空白（新建）之前先问主线名额：不能先建出一张卡再被拒', () => {
    const edges = [link('e1', 'a', 'b')]
    assert.equal(newFromProblem(edges, 'a', true), 'mainOut')
    assert.equal(newFromProblem(edges, 'a', false), null, '支线不占主线名额')
    assert.equal(newFromProblem(edges, 'd', true), null)
  })
})

describe('边的几何：线中点也是「在中间插入」那枚按钮的落点', () => {
  const card = (id: string, x: number, y: number): LayoutNode => ({
    id, x, y, width: NODE_W, height: NODE_MAX_H, main: true,
  })

  test('正向边的中点是曲线的 t = 0.5，不是两端连线的中点', () => {
    const curve = edgeCurve(card('a', 0, 0), card('b', 600, 0))
    // 端口：右中 (500,130) → 左中 (600,130)；控制点各外推 50
    assert.deepEqual(curve.mid, { x: 550, y: 130 })
  })

  test('回头边的中点落在两张卡下方那段折返处（两段曲线的接点）', () => {
    const curve = edgeCurve(card('a', 600, 0), card('b', 0, 0))
    assert.deepEqual(curve.mid, { x: 550, y: 130 + 56 })
  })
})

describe('排整齐：对齐吃选区外接矩形，等距按边缘间隙均分', () => {
  const card = (id: string, x: number, y: number, height = NODE_MAX_H): LayoutNode => ({
    id, x, y, width: NODE_W, height, main: false,
  })
  const row = [card('a', 0, 0), card('b', 120, 40), card('c', 300, 90)]

  test('左对齐：全贴最左那条边；本来就在位的那张不产生挪位', () => {
    const moves = alignMoves(row, ['a', 'b', 'c'], 'left')
    assert.deepEqual(moves.map((move) => move.id), ['b', 'c'])
    assert.ok(moves.every((move) => move.to.x === 0))
  })

  test('水平居中：基准是选区外接矩形的中线，不是第一张的中线', () => {
    // 外接矩形 0..800 ⇒ 中线 400 ⇒ x = 400 − 250
    const moves = alignMoves(row, ['a', 'b', 'c'], 'centerX')
    assert.ok(moves.every((move) => move.to.x === 150))
  })

  test('顶对齐 / 底对齐：高矮不一也贴同一条边', () => {
    const tall = [card('a', 0, 0, 100), card('b', 0, 60, 260)]
    assert.deepEqual(alignMoves(tall, ['a', 'b'], 'top').map((move) => move.to.y), [0])
    // 底边 = max(0 + 100, 60 + 260) = 320 ⇒ a 落到 320 − 100 = 220
    const bottom = alignMoves(tall, ['a', 'b'], 'bottom')
    assert.deepEqual(bottom.map((move) => [move.id, move.to.y]), [['a', 220]])
  })

  test('已经齐了 ⇒ 一条挪位都不发（空动作不许进撤销栈）', () => {
    assert.deepEqual(alignMoves([card('a', 0, 0), card('b', 0, 300)], ['a', 'b'], 'left'), [])
  })

  test('少于两张不排；少于三张不分布', () => {
    assert.deepEqual(alignMoves(row, ['a'], 'left'), [])
    assert.deepEqual(distributeMoves(row.slice(0, 2), ['a', 'b'], 'x'), [])
  })

  test('水平等距：首尾不动，中间按边缘间隙均分', () => {
    const spread = [card('a', 0, 0), card('b', 700, 0), card('c', 2000, 0)]
    const moves = distributeMoves(spread, ['a', 'b', 'c'], 'x')
    assert.deepEqual(moves.map((move) => [move.id, move.to.x]), [['b', 1000]])
  })

  test('垂直等距：卡高矮不一，缝隙仍然一样宽', () => {
    const stack = [card('a', 0, 0, 100), card('b', 0, 200, 260), card('c', 0, 700, 40)]
    // 跨度 740、尺寸和 400 ⇒ 缝隙 170；b 落到 100 + 170 = 270（c 正好在位）
    const moves = distributeMoves(stack, ['a', 'b', 'c'], 'y')
    assert.deepEqual(moves.map((move) => [move.id, move.to.y]), [['b', 270]])
  })
})

describe('小地图：画框与跳转用同一份比例', () => {
  const card = (id: string, x: number, y: number): LayoutNode => ({
    id, x, y, width: NODE_W, height: NODE_MAX_H, main: false,
  })
  const nodes = [card('a', 0, 0), card('b', NODE_W + 48, 0)]

  test('取景只按卡片，比例只缩不放', () => {
    const view = miniMapView(nodes, { width: 176, height: 108 })
    assert.ok(view.scale > 0 && view.scale <= 1)
    // 水平方向恰好占满那 160 的可用宽度，左右各留 8
    assert.ok(Math.abs(view.offset.x - 8) < 1e-9, `左边距不是 8：${view.offset.x}`)
  })

  test('世界坐标 ↔ 小地图坐标可以往返（差一点就会"点哪儿不去哪儿"）', () => {
    const view = miniMapView(nodes, { width: 176, height: 108 })
    const point = { x: 123, y: 45 }
    const back = worldAtMini(view, miniPoint(view, point))
    assert.ok(Math.abs(back.x - point.x) < 1e-9 && Math.abs(back.y - point.y) < 1e-9)
  })

  test('点哪儿：那一点被摆到屏幕正中，缩放不动', () => {
    const viewport = { x: 120, y: -40, scale: 1.5 }
    const next = viewportCenteredOn(viewport, { x: 100, y: 50 }, { width: 800, height: 600 })
    assert.equal(next.scale, 1.5)
    assert.deepEqual(worldToScreen(next, { x: 100, y: 50 }), { x: 400, y: 300 })
  })

  test('没有卡片时不画（scale = 0）', () => {
    assert.equal(miniMapView([], { width: 176, height: 108 }).scale, 0)
  })
})

describe('网格底纹：4px 起，缩小后退档，跟着平移走（不吸附）', () => {
  test('100% 以上画 4px；每退一档乘 4；太小就不画', () => {
    assert.equal(GRID_UNIT, 4, '基础格与布局常量同源：500 / 260 / 284 / 548 都要能被它整除')
    assert.equal(gridStep(1), 4)
    assert.equal(gridStep(2.5), 4)
    assert.equal(gridStep(0.75), 16)
    assert.equal(gridStep(0.5), 16)
    assert.equal(gridStep(0.3), 64)
    assert.equal(gridStep(0.2), null, '最小缩放下还画格子 = 一层看不见的噪点')
  })

  test('屏幕上永远不会挤到 4px 以下（否则就是一层灰噪点）', () => {
    for (const scale of [2.5, 1, 0.9, 0.5, 0.4, 0.25]) {
      const step = gridStep(scale)
      assert.ok(step !== null, `scale=${scale} 这一档没格子`)
      const screen = step * scale
      assert.ok(screen >= 4 && screen <= 32, `scale=${scale} 时屏幕上格距 ${screen}px`)
    }
  })

  test('平移不会让底纹跟世界脱钩：偏移取模到一个格以内，负平移也对', () => {
    const style = gridStyle({ x: 10, y: -3, scale: 1 })!
    assert.equal(style.backgroundSize, '4px 4px')
    assert.equal(style.backgroundPosition, '2px 1px')
    assert.equal(gridStyle({ x: 0, y: 0, scale: 0.2 }), null)
  })
})

describe('对齐参考线与吸附（拖动时最多一横一竖）', () => {
  const card = (id: string, x: number, y: number) => ({ id, x, y, width: 500, height: 260 })
  const rect = (x: number, y: number) => ({ x, y, width: 500, height: 260 })

  test('左边缘差 3px ⇒ 吸过去，并给一条竖线（线跨过两张卡）', () => {
    const nodes = [card('a', 100, 0), card('b', 103, 400)]
    const snap = snapToGuides(nodes, ['b'], rect(103, 400), 6)
    assert.equal(snap.dx, -3)
    assert.equal(snap.dy, 0)
    assert.equal(snap.guides.length, 1)
    assert.equal(snap.guides[0]!.axis, 'x')
    assert.equal(snap.guides[0]!.at, 100)
    assert.equal(snap.guides[0]!.from, 0, '参考线没从那张卡的上沿起')
    assert.equal(snap.guides[0]!.to, 660, '参考线没盖到被拖那张的下沿')
  })

  test('中线也参与比较（不是只认边缘）', () => {
    // 另一张 left=0/center=250；把被拖那张的左边拖到 248 ⇒ 吸附到 250（delta +2）
    const nodes = [card('a', 0, 0), card('b', 900, 400)]
    const snap = snapToGuides(nodes, ['b'], rect(248, 400), 6)
    assert.equal(snap.dx, 2)
    assert.equal(snap.guides[0]!.at, 250)
  })

  test('超过阈值一个像素都不动（不"吸毒"）', () => {
    const nodes = [card('a', 100, 0), card('b', 610, 400)]
    assert.deepEqual(snapToGuides(nodes, ['b'], rect(610, 400), 6), { dx: 0, dy: 0, guides: [] })
  })

  test('一起拖的那几张不参与比较（多选不会自己吸自己）', () => {
    const nodes = [card('a', 0, 0), card('b', 502, 0)]
    assert.deepEqual(snapToGuides(nodes, ['a', 'b'], rect(2, 0), 6), { dx: 0, dy: 0, guides: [] })
  })

  test('两条轴可以同时吸（一横一竖）', () => {
    const nodes = [card('a', 100, 100), card('b', 103, 103)]
    const snap = snapToGuides(nodes, ['b'], rect(103, 103), 6)
    assert.equal(snap.dx, -3)
    assert.equal(snap.dy, -3)
    assert.deepEqual(snap.guides.map((guide) => guide.axis).sort(), ['x', 'y'])
  })

  test('阈值 0 / 没有别的卡 ⇒ 不吸附', () => {
    assert.deepEqual(
      snapToGuides([card('a', 0, 0)], ['a'], rect(1, 1), 6),
      { dx: 0, dy: 0, guides: [] },
      '只剩自己一张也给了吸附线'
    )
    assert.deepEqual(
      snapToGuides([card('a', 0, 0), card('b', 3, 0)], ['b'], rect(3, 0), 0),
      { dx: 0, dy: 0, guides: [] },
      '阈值 0 还吸附：布局会被"看不见的磁力"拽走'
    )
  })
})

describe('视口外卸载：只决定画哪些 DOM，不决定哪些条目算数', () => {
  const many = Array.from({ length: 50 }, (_, i) => event(`r_${String(i + 1).padStart(3, '0')}`))
  const laid = layoutOutline({ events: many, edges: [], collapsed: {} })

  test('裁切确实少画了，而读数仍是全量', () => {
    const visible = visibleNodeIds(laid.nodes, { x: 0, y: 0, scale: 1 }, { width: 600, height: 600 })
    assert.ok(visible.size > 0, '一帧什么都没画（选择器失效了）')
    assert.ok(visible.size < laid.nodes.length, '根本没裁，这条判据就是摆设')
    assert.equal(laid.order.length, 50, '顺序按可见集算了 ⇒ "第几条"会随滚动跳')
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
    event: {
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
    group: {
      collection: 'groups',
      noun: '一组',
      unit: '组',
      headline: 'title',
      cells: [
        { key: 'title', label: '名字' },
        { key: 'bet', label: '赌什么' },
      ],
    },
    thread: {
      collection: 'threads',
      noun: '一线',
      unit: '条',
      headline: 'name',
      cells: [{ key: 'name', label: '线名' }],
    },
  }
  const cellRow = (id: string, cells: Record<string, string>): CanvasNodeData => ({
    id, cells: { what: '', why: '', next: '', ...cells },
  })
  const find = (events: CanvasNodeData[], groups: CanvasNodeData[], threads: CanvasNodeData[], query: string) =>
    searchNodes({ events, groups, threads, schema: SCHEMA, query })

  test('空输入 = 零命中（不许演成"全部匹配"）', () => {
    const rows = [cellRow('r_001', { what: '甲' }), cellRow('r_002', { what: '乙' })]
    for (const query of ['', '   ']) {
      assert.deepEqual(find(rows, [], [], query), [], `空输入找到了 ${find(rows, [], [], query).length} 条`)
    }
  })

  test('名单外的格不算命中：界面上看不见的东西跳不过去', () => {
    const hit = find([cellRow('r_001', { undeclared: '只有这里写着它' })], [], [], '只有这里写着它')
    assert.deepEqual(hit, [], '跳过去之后没有一格被点亮 ⇒ 比搜不到更难查')
  })

  test('一行两格都命中只出**一处**，且取 headline 那一格', () => {
    const hits = find([cellRow('r_001', { what: '同一句', why: '同一句' })], [], [], '同一句')
    assert.equal(hits.length, 1, '同一行列了两处 ⇒ 连按两次回车会停在同一张卡上两次，那是计数在说谎')
    assert.equal(hits[0]?.cellKey, 'what')
    assert.equal(hits[0]?.column, 'event')
  })

  test('headline 排在名单**后面**时仍然优先（那份名单的顺序是版面，不是身份）', () => {
    const reordered: CanvasSchema = {
      ...SCHEMA,
      event: {
        ...SCHEMA.event,
        headline: 'next',
        cells: [
          { key: 'what', label: '发生' },
          { key: 'why', label: '为什么' },
          { key: 'next', label: '下一步' },
        ],
      },
    }
    const hits = searchNodes({
      events: [cellRow('r_001', { what: '两处都写', why: '两处都写', next: '两处都写' })],
      groups: [],
      threads: [],
      schema: reordered,
      query: '两处都写',
    })
    assert.equal(hits.length, 1)
    assert.equal(hits[0]?.cellKey, 'next', '高亮点到了名单里第一格而不是调用方点名的那一格')
  })

  test('大小写不敏感（拉丁混排的书名人名常撞大小写）', () => {
    assert.equal(find([cellRow('r_001', { next: 'Alpha Beta' })], [], [], 'alpha').length, 1)
  })

  test('顺序 = 事件在前、分组次之、线在最后（逐条跳就是顺着读一遍）', () => {
    const events = [cellRow('r_001', { what: '都写着它' })]
    const groups = [{ id: 'g_001', cells: { title: '都写着它', bet: '' } }]
    const threads = [{ id: 't_001', cells: { name: '都写着它' } }]
    assert.deepEqual(
      find(events, groups, threads, '都写着它').map((h) => h.id),
      ['r_001', 'g_001', 't_001']
    )
    assert.equal(find(events, groups, threads, '都写着它')[1]?.cellKey, 'title', '分组命中的格猜错了')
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
  const events = [event('r_001'), event('r_002'), event('r_003')]
  const edges = [edge('e1', 'r_001', 'r_002'), edge('e2', 'r_002', 'r_003')]
  const laid = layoutOutline({ events, edges, collapsed: {} })

  test('`order` 的来源：布局的拓扑顺序', () => {
    const nodes = focusNodes(laid)
    const at = (id: string) => nodes.find((n) => n.id === id)
    assert.equal(at('r_001')?.order, 0)
    assert.equal(at('r_003')?.order, 2)
  })

  test('←/→ 走的是链（拓扑顺序），边界不回绕', () => {
    const walk = (current: string | null, direction: 'left' | 'right') =>
      stepFocus({ nodes: focusNodes(laid), chain: laid.order, current, direction })
    assert.equal(walk('r_001', 'right'), 'r_002')
    assert.equal(walk('r_002', 'left'), 'r_001')
    assert.equal(walk('r_003', 'right'), 'r_003', '链的尽头回绕 ⇒ 分不清自己在第几拍')
    assert.equal(walk('r_001', 'left'), 'r_001')
  })

  test('空选区起手落链头/链尾（刚开一扇窗按方向键 = 从这里开始读）', () => {
    const start = (direction: 'left' | 'right') =>
      stepFocus({ nodes: focusNodes(laid), chain: laid.order, current: null, direction })
    assert.equal(start('left'), 'r_001')
    assert.equal(start('right'), 'r_003')
  })

  test('↑/↓：竖直方向严格分离的那些卡里，先垂直距离、再水平距离', () => {
    const nodes: FocusNode[] = [
      { id: 'top_left', x: 0, y: 0, width: 100, height: 50, order: 0 },
      { id: 'top_right', x: 400, y: 0, width: 100, height: 50, order: 1 },
      { id: 'here', x: 380, y: 200, width: 100, height: 50, order: 2 },
    ]
    const chain = ['top_left', 'top_right', 'here']
    assert.equal(stepFocus({ nodes, chain, current: 'here', direction: 'up' }), 'top_right')
    assert.equal(stepFocus({ nodes, chain, current: 'top_left', direction: 'down' }), 'here')
    assert.equal(stepFocus({ nodes, chain, current: 'top_right', direction: 'up' }), 'top_right')
  })

  test('没有任何卡时不编出一个 id', () => {
    assert.equal(stepFocus({ nodes: [], chain: [], current: null, direction: 'right' }), null)
  })
})

describe('分组与线的几何：都从成员算（框不是容器，线不占位置）', () => {
  const box = (x: number, y: number, width = 100, height = 50) => ({ x, y, width, height })

  test('色档按 id 算：同一条永远同一档，删掉别的一条不许让它换色', () => {
    assert.equal(laneTone('g_002'), laneTone('g_002'))
    const alone = laneTone('g_002')
    // 作者记的是"那条蓝的是主角弧"，不是"它排在第几"：按数组下标配色会在删一条之后全体变色
    assert.equal(laneTone('g_002'), alone)
    const ids = ['g_001', 'g_002', 'g_003', 'th_001', 'th_002', 'x_9']
    assert.ok(new Set(ids.map(laneTone)).size > 1, '一批不同的 id 全落同一档 ⇒ 色签分不出谁是谁')
    for (const id of ids) {
      assert.ok(laneTone(id) >= 0 && laneTone(id) < LANE_TONES, `${id} 落在那几档之外`)
    }
  })

  test('`--oc-tone` 那一格由色档拼出来（视图层不自己配色）', () => {
    assert.deepEqual(laneToneVars('g_002'), { '--oc-tone': `var(--oc-tone-${laneTone('g_002')})` })
  })

  test('没有成员就没有框：凭空一圈空框会被读成"哪一批卡被漏掉了"', () => {
    assert.equal(laneBounds([]), null)
  })

  test('包络包住所有成员再加一圈，且**允许重叠**（一场戏能同时属于两个分组）', () => {
    const rect = laneBounds([box(100, 100), box(420, 300)])!
    assert.deepEqual(rect, { x: 82, y: 82, width: 456, height: 286 })
    const other = laneBounds([box(120, 120)])!
    assert.ok(rect.x < other.x && other.x + other.width < rect.x + rect.width, '第二圈应当落在第一圈里面')
  })

  test('线的锚点是每张卡**顶边中点**再往上抬：不许从正文上划过去', () => {
    const points = laneAnchors([box(0, 200), box(400, 200)], 26)
    assert.deepEqual(points, [
      { x: 50, y: 174 },
      { x: 450, y: 174 },
    ])
  })

  test('弧线：两个点一段、三个点两段；少于两个点没有线可画', () => {
    const two = arcPath([{ x: 0, y: 0 }, { x: 100, y: 0 }])
    assert.ok(two.startsWith('M 0 0'), two)
    assert.equal((two.match(/C/g) ?? []).length, 1)
    const three = arcPath([{ x: 0, y: 0 }, { x: 100, y: -20 }, { x: 200, y: 0 }])
    assert.equal((three.match(/C/g) ?? []).length, 2, '几个点就该有几段，而不是把点粘成一条直线')
    assert.ok(three.endsWith('200 0'), three)
    assert.equal(arcPath([]), '')
    assert.equal(arcPath([{ x: 0, y: 0 }]), '', '一场戏构不成一条轨迹：画一个点会被当成一条没连上的线')
  })

  test('三个以上各段首尾相接（第三段不会从第二段的终点漂走）', () => {
    const points = [{ x: 0, y: 0 }, { x: 100, y: -20 }, { x: 200, y: 10 }, { x: 300, y: -5 }]
    const segments = arcPath(points)
      .split(' C ')
      .slice(1)
      .map((part) => part.split(',').pop()!.trim())
    assert.deepEqual(segments, ['100 -20', '200 10', '300 -5'], '弧线没有依次穿过每一个成员')
  })

  test('归属色条：没挂标签就没有条（空是常态，不画灰条逼作者凑色）', () => {
    assert.equal(laneStripe([]), '')
  })

  test('归属色条：一条一段、从上到下堆满 100%（多归属 = 多段）', () => {
    const one = laneStripe([3])
    assert.ok(one.startsWith('linear-gradient(to bottom, var(--oc-tone-3) 0.0000% 100.0000%)'), one)
    const two = laneStripe([1, 5])
    // 每色两个相同停点 = 硬分段（不是渐变糊过去）；边界两段相接、不留缝
    assert.ok(two.includes('var(--oc-tone-1) 0.0000% 50.0000%'), two)
    assert.ok(two.includes('var(--oc-tone-5) 50.0000% 100.0000%'), two)
    assert.equal((two.match(/linear-gradient/g) ?? []).length, 1, '一条背景里塞了两个渐变：那是把一条标签拆成两截')
  })
})
