/**
 * 数据层（Store 与命令）的化身测试 —— `npm run test:canvas`
 *
 * 这一族管的全是"用户会被骗到"那几种形状：
 * · **落盘失败必须回滚**：画布上有、那边没有，下一次重新读数那一格自己消失 ——
 *   那与"面板据空态劝用户从头规划"是同一个病，只是这次长在写侧。
 * · **视角不许进撤销栈**：⌘Z 撤的是他对内容做过的动作，不是"他刚才看哪儿"。
 * · **一次拖动 = 一条撤销**：每帧一条的话，⌘Z 要按一分钟才退得掉一次拖动。
 * · **编号的家在调用方**：新建那条在回执之前是个临时号，它不可撤销、不可再发补丁，
 *   而后面上报的补丁都必须先把临时号换成真号（归属标签里引的是横道 id）。
 * · **两份状态两种归宿**：内容发补丁，视图态一个字节都不发。
 * · **撤销的两种"撤不回来"要有话说**，不许让 ⌘Z 静默失灵。
 *
 * ⚠️ 这一只文件住在**组件目录**里，所以它用的夹具也必须是**通用形状**：
 * 出现一个项目词汇（`happen`、`in_volumes`、`adoption`…）就意味着组件那一侧真的认识它了
 * （反向封条 `test_the_canvas_directory_imports_nothing_from_the_project` 会一起红）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { CanvasStore } from './store/canvasStore.ts'
import {
  clearPositions, createNode, deleteMany, deleteNode, moveNode, setCollapsed, setCollapsedMany, setLanes,
  setLanesMany, setPositions, updateCell,
} from './store/canvasCommands.ts'
import type { CommandContext } from './store/canvasCommands.ts'
import { intentOf } from './engine/canvasShortcuts.ts'
import { t, zhCN } from './messages.ts'
import type { CanvasMessageKey } from './messages.ts'
import { emptyViewState, normalizeViewState } from './store/viewState.ts'
import type { CanvasData, CanvasPatch, CanvasReceipt } from './types.ts'

/** 两条平列的通用形状：一列队列（三格）+ 一列横道（两格）。**没有一格是本体的名字。** */
const DATA: CanvasData = {
  schema: {
    sequence: {
      collection: 'rows',
      noun: '一条记录',
      unit: '条',
      headline: 'what',
      cells: [
        { key: 'what', label: '发生什么' },
        { key: 'why', label: '为什么' },
        { key: 'next', label: '接下来' },
      ],
      tagField: 'group_ids',
    },
    lane: {
      collection: 'groups',
      noun: '一组',
      unit: '组',
      headline: 'title',
      cells: [
        { key: 'title', label: '名字' },
        { key: 'bet', label: '赌注' },
      ],
    },
  },
  sequence: [
    { id: 'r_001', cells: { what: '他签了字', why: '', next: '他成了被核证的人' }, laneIds: ['g_001'] },
    { id: 'r_002', cells: { what: '档案被调走', why: '', next: '' }, laneIds: [] },
  ],
  lane: [{ id: 'g_001', cells: { title: '第一组', bet: '程序走完就没人能定他的错' }, laneIds: [] }],
}

const ctx: CommandContext = { schema: DATA.schema }

const store = (data: CanvasData = DATA) => new CanvasStore(data)

function receipt(patch: CanvasPatch, over: Partial<CanvasReceipt> = {}): CanvasReceipt {
  return {
    entry_id: over.entry_id ?? patch.entry_id ?? 'r_003',
    index: over.index ?? null,
    shifted: over.shifted ?? {},
    node: over.node,
  }
}

/** 一只假写口：记下每一次发出去的东西，按脚本决定成功还是拒绝。 */
function fakeWrite(result: 'ok' | 'fail' = 'ok', script: Partial<CanvasReceipt>[] = []) {
  const sent: CanvasPatch[] = []
  let n = 0
  return {
    sent,
    fn: async (patch: CanvasPatch): Promise<CanvasReceipt> => {
      sent.push(structuredClone(patch))
      if (result === 'fail') throw new Error('那份数据在这边已被别处改过（409）：请先刷新')
      const over = script[n++] ?? {}
      return receipt(patch, over)
    },
  }
}

describe('读数进来时不许把"看不见"折叠成"没有"', () => {
  test('空格子还在，只是文本是空串', () => {
    const s = store()
    const found = s.nodeById('r_001')!
    assert.equal(found.cells.why, '', '空格子被演成了"没有这一格"')
    assert.equal(found.cells.what, '他签了字')
    assert.deepEqual(found.laneIds, ['g_001'])
  })

  test('Store 里那一份是**副本**：改了它不许动到 props 里那一份', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '期限到了'), w.fn)
    assert.equal(DATA.sequence[0]!.cells.why, '', 'props 那份被就地改了（视图层绕过了 dispatch）')
  })
})

describe('内容动作：一次一条补丁，绝不拼整份文档', () => {
  test('改一格只发那一格', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '期限到了'), w.fn)
    assert.equal(w.sent.length, 1, JSON.stringify(w.sent))
    assert.deepEqual(w.sent[0]!.fields, { why: '期限到了' })
    assert.equal(w.sent[0]!.collection, 'rows', '`collection` 不是 schema 交来的那个名字')
    assert.equal(s.nodeById('r_001')!.cells.why, '期限到了')
    assert.equal(s.dirty, false, '已经落成了还不脏 = 那面旗在说谎')
    assert.equal(s.notice!.kind, 'saved')
  })

  test('落盘失败 ⇒ 本地必须退回原样，并把那边那句端出来', async () => {
    const s = store()
    const w = fakeWrite('fail')
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '写不进去的一句'), w.fn)
    assert.equal(s.nodeById('r_001')!.cells.why, '', '失败了而画布上还留着那句话 —— 用户会以为写着了')
    assert.equal(s.notice!.kind, 'refused')
    assert.match(s.notice!.text, /409|先刷新/, '那边那句实话必须原样给用户看')
    assert.equal(s.canUndo(), false, '失败那次还留在撤销栈里')
  })

  test('一次失焦 = 一条命令（第二次撤销才回到最初）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'what', '第一稿'), w.fn)
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'what', '第二稿'), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_001')!.cells.what, '第一稿')
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_001')!.cells.what, '他签了字')
    // 撤销也发补丁（发的是那格的旧值），否则那边仍是新稿而画布显示旧稿
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { what: '他签了字' })
  })

  test('没声明 `tagField` 时，归属标签一个字节都不发', async () => {
    const loose: CommandContext = {
      schema: {
        sequence: { ...DATA.schema.sequence, tagField: undefined },
        lane: DATA.schema.lane,
      },
    }
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setLanes(loose, 'r_001', ['g_001', 'g_002']), w.fn)
    assert.equal(w.sent.length, 0, '调用方没要这一格，画布却往外发')
    assert.deepEqual(s.nodeById('r_001')!.laneIds, ['g_001', 'g_002'], '本地也没改：标签有了两个家')
  })
})

describe('新建那条：编号的家在调用方', () => {
  test('发出去时不许带 id，回来之后临时号换成真号', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    await s.dispatch(createNode(ctx, 'sequence', 'tmp:sequence:1', { what: '' }, []), w.fn)
    assert.equal(w.sent[0]!.action, 'create')
    assert.equal(w.sent[0]!.entry_id, undefined, '前端自己排了号：编号就有了第二个家')
    assert.equal(s.columnOf('r_003'), 'sequence', '回执里的真号没落地到画布')
    assert.equal(s.isProvisional('tmp:sequence:1'), true, '临时号那个形状本身还在')
    assert.equal(s.nodeById('tmp:sequence:1'), undefined)
  })

  test('回执里带的那一份读数要合进这一行（调用方用它回写自己的格）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_004', node: { payload: { flag: 'x' } } }])
    await s.dispatch(createNode(ctx, 'sequence', 'tmp:sequence:4', { what: '一句' }, []), w.fn)
    assert.deepEqual(s.nodeById('r_004')!.payload, { flag: 'x' })
  })

  test('没等到回执时不许撤销', async () => {
    const s = store()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const landing = s.dispatch(createNode(ctx, 'sequence', 'tmp:sequence:9', { what: '' }, []), async (patch) => {
      await gate
      return receipt(patch, { entry_id: 'r_010' })
    })
    assert.equal(s.canUndo(), false)
    assert.match(s.undoBlocker()!, /回执/, '撤销做不成却没话说 —— ⌘Z 静默失灵')
    release()
    await landing
    assert.equal(s.canUndo(), true)
  })

  test('后续补丁里那个临时号必须被换掉（含归属标签那一串）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'g_002' }])
    await s.dispatch(createNode(ctx, 'lane', 'tmp:lane:1', { title: '第二组' }, []), w.fn)
    await s.dispatch(setLanes(ctx, 'r_001', ['g_001', 'tmp:lane:1']), w.fn)
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { group_ids: ['g_001', 'g_002'] },
      '把临时号发出去 = 一条指向不存在的东西的标签（归属是标签式的，那边多半不校验）')
  })

  test('**横道卡自己**没有归属：给它改标签 ⇒ 一个补丁都不发，本地也不许改', async () => {
    // 作者真撞上过的一次 400：拖一张卷卡，视图层那条归属判断发出
    // `{collection:'rows', entry_id:'g_001', fields:{group_ids:['g_001']}}`，
    // 那边回「rows 里没有 id 为「g_001」的那一条」—— 而画布上刚被拖的是**卷**。
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setLanes(ctx, 'g_001', ['g_001']), w.fn)
    assert.deepEqual(w.sent, [], '给横道卡发了一次"改归属"：那边没有这一条，回的是句把人指错方向的话')
    assert.deepEqual(s.nodeById('g_001')!.laneIds, [], '本地也长出了一条归属：画布上有、盘上没有')
    assert.equal(s.dirty, false, '一次什么都没做的动作把脏标记举起来了')
    assert.equal(s.notice, null, '什么都没发生却报了句话（尤其不许是「已写入」）')
    assert.equal(s.canUndo(), false, '一次"什么都没做"进了撤销栈：⌘Z 会先撤掉一个不存在的动作')
  })

  test('挪一条不存在的 ⇒ 同样什么也不做（同一道兜底闸的两个入口）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(moveNode(ctx, 'sequence', 'r_999', 0), w.fn)
    assert.deepEqual(w.sent, [])
    assert.equal(s.canUndo(), false)
  })

  test('撤销一次新建 = 请那边把它删掉', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    await s.dispatch(createNode(ctx, 'sequence', 'tmp:sequence:2', { what: '一句' }, []), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_003'), undefined)
    assert.deepEqual(w.sent[w.sent.length - 1], { collection: 'rows', action: 'delete', entry_id: 'r_003' })
  })
})

describe('顺序：列表位置就是顺序，那边没有 `order` 这一格', () => {
  test('挪一条发的只是 to_index，回执里的新位置被采纳', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ shifted: { r_001: 1, r_002: 0 } }])
    await s.dispatch(moveNode(ctx, 'sequence', 'r_002', 0), w.fn)
    assert.deepEqual(w.sent[0], { collection: 'rows', action: 'move', entry_id: 'r_002', to_index: 0 })
    const order = s.getState().sequence.map((n) => n.id)
    assert.deepEqual(order, ['r_002', 'r_001'], `按回执重排失败：${order}`)
    assert.ok(!('order' in s.getState().sequence[0]!.cells), '顺序被当成一格内容存了')
  })

  test('插到中间而不是队尾（"在这一条之后加一条"）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    await s.dispatch(createNode(ctx, 'sequence', 'tmp:sequence:3', { what: '插在中间' }, [], 1), w.fn)
    assert.equal(w.sent[0]!.to_index, 1)
    assert.equal(s.getState().sequence[1]!.id, 'r_003')
  })

  test('删掉一条横道：撤销 = 重建成新号 + 把别处的标签改回新号（一次点击删、一次 ⌘Z 退）', async () => {
    const s = store()
    // 第 1 次写是 delete；撤销时先 create（回执给新号），再把 r_001 身上那条标签改回新号
    const w = fakeWrite('ok', [{}, { entry_id: 'g_009' }, {}])
    await s.dispatch(deleteNode(ctx, 'lane', 'g_001'), w.fn)
    assert.deepEqual(s.getState().sequence[0]!.laneIds, [], '横道没了而标签还挂着')
    assert.equal(s.canUndo(), true, '删一卷仍然不许撤销 ⇒ 只能退回"按两下"')

    await s.undo(w.fn)
    assert.deepEqual(s.getState().lane.map((n) => n.id), ['g_009'], '没有把那一卷重建到画布上')
    assert.deepEqual(s.nodeById('r_001')!.laneIds, ['g_009'],
      '标签没改认新号：画布上归到一条已经不存在的横道')
    const sent = w.sent.slice(1)
    assert.equal(sent[0]!.action, 'create')
    assert.deepEqual(sent[0]!.fields, { title: '第一组', bet: '程序走完就没人能定他的错' })
    assert.deepEqual(sent[1], {
      collection: 'rows', action: 'update', entry_id: 'r_001', fields: { group_ids: ['g_009'] },
    })
  })

  test('删掉队列里的一条可以撤销（内容回来，编号会变）', async () => {
    const s = store()
    // 两次写：第 1 次是 delete（不关心回执号），第 2 次是撤销那次 delete 的 create
    const w = fakeWrite('ok', [{}, { entry_id: 'r_009' }])
    await s.dispatch(deleteNode(ctx, 'sequence', 'r_002'), w.fn)
    assert.equal(s.nodeById('r_002'), undefined)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_009')!.cells.what, '档案被调走')
    assert.deepEqual(w.sent[w.sent.length - 1]!.action, 'create')
  })
})

describe('展示层那一半：本地可撤销，一个字节都不发给 onPatch', () => {
  test('拖动中的实时位置不进栈，松手那一下才是一条', async () => {
    const s = store()
    const w = fakeWrite()
    s.moveLive('r_001', { x: 10, y: 10 })
    s.moveLive('r_001', { x: 90, y: 60 })
    assert.equal(s.canUndo(), false, '还没派发命令就有东西可撤 = 每帧一条')
    s.dispatch(setPositions([{ id: 'r_001', to: { x: 90, y: 60 } }]))
    assert.equal(w.sent.length, 0, '坐标被当成内容发出去了（那是投影当事实存）')
    await s.undo()
    assert.equal(s.positionOf('r_001'), undefined, '撤销一次拖动没回到原位')
  })

  test('视角（平移/缩放）永不进撤销栈', () => {
    const s = store()
    s.setViewport({ x: 400, y: -20, scale: 1.5 })
    // 光这一句才是这条判据的骨头：换完视角**就该没东西可撤**。
    // （变异 t19 打的就是这里 —— 第一版只断了"撤销后 scale 不变"，
    //  而那在"视角也压栈 + 后面还有一条折叠命令"的栈顶顺序下照样成立，等于没钉住。）
    assert.equal(s.canUndo(), false, '换了一下视角就有东西可撤 ⇒ ⌘Z 会先花在"他刚才看哪儿"')
    assert.equal(s.undoBlocker(), '没有可撤销的动作了')
    s.dispatch(setCollapsed('r_001', false, true))
    s.undo()
    assert.equal(s.getState().view.viewport.scale, 1.5, '⌘Z 撤掉了"他刚才看哪儿"，内容却一步没退')
    assert.equal(s.isCollapsed('r_001'), false)
  })

  test('一键整理只丢投影，不动内容也不发补丁', () => {
    const s = store()
    const before = s.getState().sequence.map((n) => n.id)
    s.dispatch(setPositions([{ id: 'r_001', to: { x: 1, y: 2 } }]))
    const w = fakeWrite()
    s.dispatch(clearPositions({ r_001: { x: 1, y: 2 } }), w.fn)
    assert.equal(w.sent.length, 0)
    assert.deepEqual(s.getState().sequence.map((n) => n.id), before)
    s.undo()
    assert.deepEqual(s.positionOf('r_001'), { x: 1, y: 2 }, '整理排版撤销不回用户摆的位置')
  })

  test('撤销一次改字不许把用户摆好的坐标一起退掉（快照不抄视图态）', async () => {
    // 这条钉的是 `capture()` 只抄两张表、**不抄 view** 那一句：撤销的射程是"用户对内容
    // 做过的动作"，坐标是他自己摆的展示层投影，是另一件事。
    // ⚠️ 顺序要紧：先改字（那一刻抄快照），**再**拖一下节点，然后 ⌘Z 撤的是那笔字。
    // 若快照抄了视图态，用户看到的形状是"我只是改错了一个字，这条却跳回他从没摆过的位置"。
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'what', '改一笔'), w.fn)
    s.moveLive('r_001', { x: 300, y: -80 })
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_001')!.cells.what, '他签了字', '内容没退回去')
    assert.deepEqual(s.positionOf('r_001'), { x: 300, y: -80 }, '撤销把坐标也撤了 ⇒ 快照抄了视图态')
  })

  test('那份视图态的形状坏了也只回落成缺省', () => {
    const fallback = emptyViewState()
    assert.equal(
      normalizeViewState({ viewport: { x: 'a', scale: 0 }, positions: { e: { x: 1 } }, collapsed: { e: 'yes' } }, fallback)
        .viewport.scale,
      0.2,
      'scale=0 那份读数没夹进合法区间：拖拽那一步的除数就靠这个地板'
    )
    assert.equal(normalizeViewState('nonsense', fallback).viewport.x, 0)
    assert.deepEqual(normalizeViewState({ positions: { e: { x: Number.NaN, y: 3 } } }, fallback).positions, {},
      'NaN 坐标收下来 = 整片画布空白而没有任何报错')
  })
})

describe('选区：一组 id，主选区 = 最后一个被选中的', () => {
  test('单选 / Shift 点选 / 框选 / 删掉那一条只摘它自己', () => {
    const s = store()
    s.select('r_001')
    assert.deepEqual(s.getState().selection, ['r_001'])
    assert.equal(s.primarySelection(), 'r_001')
    s.toggleSelected('r_002')
    assert.deepEqual(s.getState().selection, ['r_001', 'r_002'])
    assert.equal(s.primarySelection(), 'r_002', '主选区不是最后选中的那一条 ⇒ 键盘会操作另一张卡')
    s.toggleSelected('r_001')
    assert.deepEqual(s.getState().selection, ['r_002'])
    s.selectMany(['r_001', 'r_001', 'g_001'])
    assert.deepEqual(s.getState().selection, ['r_001', 'g_001'], '框选进来两个同样的 id')
    assert.equal(s.isSelected('r_001'), true)
    s.deselect('r_001')
    assert.deepEqual(s.getState().selection, ['g_001'], '删一条把整片选区都清空了（另外几条还选着）')
    s.select(null)
    assert.deepEqual(s.getState().selection, [])
    assert.equal(s.primarySelection(), null)
  })

  test('重新读数把选区清空（旧 id 可能已经不在那份数据里）', () => {
    const s = store()
    s.selectMany(['r_001', 'r_002'])
    s.reload(DATA)
    assert.deepEqual(s.getState().selection, [])
  })
})

describe('框选之后一起挪：一批 = 一条撤销', () => {
  test('五张一起挪只压一条栈；撤销回到各自起手那一格（没摆过的回到投影）', async () => {
    const s = store()
    s.dispatch(setPositions([
      { id: 'r_001', to: { x: 10, y: 10 } },
      { id: 'r_002', from: { x: 5, y: 5 }, to: { x: 20, y: 20 } },
    ]))
    assert.equal(s.canUndo(), true)
    await s.undo()
    assert.equal(s.positionOf('r_001'), undefined, '本来没有手动坐标的那条：撤销之后还挂着一条')
    assert.deepEqual(s.positionOf('r_002'), { x: 5, y: 5 })
    assert.equal(s.canUndo(), false, '一批位置把撤销栈撑成了两条')
  })
})

describe('卷换序：顺序变了，那一段里的绝对坐标也跟着失效', () => {
  const TWO: CanvasData = {
    ...DATA,
    lane: [
      { id: 'g_001', cells: { title: '第一组', bet: '' }, laneIds: [] },
      { id: 'g_002', cells: { title: '第二组', bet: '' }, laneIds: [] },
    ],
    sequence: [
      { id: 'r_001', cells: { what: '', why: '', next: '' }, laneIds: ['g_001'] },
      { id: 'r_002', cells: { what: '', why: '', next: '' }, laneIds: ['g_002'] },
    ],
  }

  test('发一条 move（两列共用同一只命令），并把受影响的手动坐标丢掉；撤销时连坐标一起回来', async () => {
    const s = new CanvasStore(TWO)
    s.dispatch(setPositions([
      { id: 'r_001', to: { x: 1, y: 100 } },
      { id: 'r_002', to: { x: 2, y: 300 } },
      { id: 'g_002', to: { x: 3, y: 300 } },
    ]))
    const w = fakeWrite()
    // g_002 上移一格 ⇒ 受影响的是一整段（两道）与挂在上面的两行
    await s.dispatch(moveNode(ctx, 'lane', 'g_002', 0, ['g_001', 'g_002', 'r_001', 'r_002']), w.fn)
    assert.deepEqual(w.sent[0], { collection: 'groups', action: 'move', entry_id: 'g_002', to_index: 0 })
    assert.deepEqual(s.getState().lane.map((n) => n.id), ['g_002', 'g_001'])
    assert.equal(s.positionOf('r_001'), undefined, '换序之后还留着绝对坐标：卡会留在原来那道里，标签却说它在另一卷')
    assert.equal(s.positionOf('r_002'), undefined)
    assert.equal(s.positionOf('g_002'), undefined)
    await s.undo(w.fn)
    assert.deepEqual(s.getState().lane.map((n) => n.id), ['g_001', 'g_002'])
    assert.deepEqual(s.positionOf('r_001'), { x: 1, y: 100 }, '撤销换序坐标没回来（内容对了、位置回不来）')
  })
})

describe('整卷收起：一次收起一批 = 一条撤销', () => {
  test('全部收起之后一次撤销全放回来', () => {
    const s = store()
    s.dispatch(setCollapsedMany({ g_001: false, g_002: false }, true))
    assert.equal(s.isCollapsed('g_001'), true)
    assert.equal(s.isCollapsed('g_002'), true)
    s.undo()
    assert.equal(s.isCollapsed('g_001'), false)
    assert.equal(s.isCollapsed('g_002'), false)
    assert.equal(s.canUndo(), false, '批量收起在栈里留了多条')
  })
})

describe('归属要能减：摘掉一个标签发的仍是整串', () => {
  test('摘掉之后补丁里那一格少一个（不是发一条 delete）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setLanes(ctx, 'r_001', []), w.fn)
    assert.deepEqual(w.sent[0], {
      collection: 'rows', action: 'update', entry_id: 'r_001', fields: { group_ids: [] },
    })
    assert.deepEqual(s.nodeById('r_001')!.laneIds, [])
  })
})

describe('批量：一次手势 = 一条撤销', () => {
  test('框选几条拖进同一卷：一条命令发几条补丁，撤销一次全退', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setLanesMany(ctx, [
      { id: 'r_001', laneIds: ['g_001'] },
      { id: 'r_002', laneIds: ['g_001'] },
    ]), w.fn)
    assert.equal(w.sent.length, 2, '两条各一条补丁')
    assert.deepEqual(w.sent.map((patch) => patch.fields), [
      { group_ids: ['g_001'] }, { group_ids: ['g_001'] },
    ])
    assert.deepEqual(s.nodeById('r_002')!.laneIds, ['g_001'])
    await s.undo(w.fn)
    assert.deepEqual(s.nodeById('r_002')!.laneIds, [], '撤销没退回')
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { group_ids: [] },
      '撤销发出去的还是"改后"那一串：盘上等于没撤')
    assert.equal(s.canUndo(), false, '批量归属在栈里留了多条')
  })

  test('一次删一条（批次那条路）：撤销按**原位**重建，且编号会变', async () => {
    const s = store()
    // 一次 delete + 撤销时一次 create 的回执
    const w = fakeWrite('ok', [{}, { entry_id: 'r_101' }])
    await s.dispatch(deleteMany(ctx, ['r_001']), w.fn)
    assert.deepEqual(s.getState().sequence.map((node) => node.id), ['r_002'])
    await s.undo(w.fn)
    assert.deepEqual(s.getState().sequence.map((node) => node.id), ['r_101', 'r_002'],
      '重建回来插到了队尾：原位那条顺序没了（to_index 丢了）')
    assert.equal(w.sent[w.sent.length - 1]!.to_index, 0, '发出去的 create 没带原位（盘上会插到队尾）')
    assert.equal(s.canUndo(), false, '批量删除在栈里留了多条')
  })

  test('一次删两条：一条命令、两条 delete', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, {}, { entry_id: 'r_101' }, { entry_id: 'r_102' }])
    await s.dispatch(deleteMany(ctx, ['r_001', 'r_002']), w.fn)
    assert.equal(w.sent.filter((patch) => patch.action === 'delete').length, 2)
    assert.equal(s.canUndo(), true, '一次删两条压了不止一条栈')
    assert.deepEqual(s.getState().sequence, [])
  })
})

describe('调用方那一格：只回写、不外发', () => {
  test('`commitPayload` 不发补丁、不进撤销栈', () => {
    const s = store()
    const w = fakeWrite()
    s.commitPayload('r_002', { flag: 'ok' })
    assert.deepEqual(s.nodeById('r_002')!.payload, { flag: 'ok' })
    assert.equal(w.sent.length, 0, '调用方那一格被写进内容通路了 ⇒ 那一格有了两个家')
    assert.equal(s.canUndo(), false, '回写一格成了可撤销的动作')
    assert.equal(s.dirty, false, '回写不算脏：那边早就落好了')
  })

  test('内容通路发不出 `payload` 那一格：可改的格名只有 schema 里那几个', async () => {
    // 与上一版的结构性答案相同：与其在前端再判一遍"这个键能不能改"（那是第二个家），
    // 不如让**可编辑的格名只有一个来源** —— 调用方随读数交来的那份名单。
    const editable = [...DATA.schema.sequence.cells, ...DATA.schema.lane.cells].map((c) => c.key)
    for (const forbidden of ['id', 'payload', 'created_at', 'updated_at']) {
      assert.ok(!editable.includes(forbidden), `${forbidden} 出现在可改名单里：那一格有了第二个家`)
    }
    assert.deepEqual(editable, ['what', 'why', 'next', 'title', 'bet'])

    // ⚠️ 上面那三段**只断言了夹具自己**（名单是这份文件里手写的数据）——
    // 变异验真第一次跑就是拿这一点逼出来的：把 `updateCell` 的发补丁改成顺手带上 `payload`，
    // 三条断言一条都不红（契约 44 那一族："产地现生成的读数不能当独立证据"，
    // 而这一格里"产地"就是判据自己脚下那份 fixture）。
    // ⇒ 这一条必须**真走一次通路**：改一格、看发出去的那一体补丁里到底有哪些键。
    const s = store()
    const w = fakeWrite()
    s.commitPayload('r_002', { flag: 'ok' })
    await s.dispatch(updateCell(ctx, 'sequence', 'r_002', 'why', '改一格'), w.fn)
    assert.equal(w.sent.length, 1, JSON.stringify(w.sent))
    assert.deepEqual(w.sent[0]!.fields, { why: '改一格' }, '内容补丁里混进了不属于名单的键')
    assert.ok(!JSON.stringify(w.sent).includes('payload'),
      '`payload` 那一格被内容通路发出去了 ⇒ 它就有了第二个家')
  })
})

describe('只读那一档：闸只有一道，且在数据层', () => {
  test('内容命令一概不发、本地也不许动', async () => {
    const s = store()
    s.setReadOnly(true)
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '只读时打的一句'), w.fn)
    assert.equal(s.nodeById('r_001')!.cells.why, '', '只读而本地还改了一格 ⇒ 画布与那边各说一套')
    assert.equal(w.sent.length, 0)
    assert.equal(s.notice!.kind, 'refused')
    assert.match(s.notice!.text, /只读/)
  })

  test('只读拦不住看：折叠与视角照样能用', () => {
    const s = store()
    s.setReadOnly(true)
    s.dispatch(setCollapsed('r_001', false, true))
    assert.equal(s.isCollapsed('r_001'), true)
    assert.equal(s.canUndo(), true, '视图动作该照样可撤销')
  })
})

describe('重新读数：那份东西换了就换进来，但有没落盘的改动时不换', () => {
  test('栈清空、视图态保留', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '已落盘的一句'), w.fn)
    s.moveLive('r_001', { x: 55, y: 66 })
    const next: CanvasData = {
      ...DATA,
      sequence: [{ id: 'r_001', cells: { what: '别处改过的一句', why: '', next: '' }, laneIds: [] }],
    }
    s.reload(next)
    assert.equal(s.nodeById('r_001')!.cells.what, '别处改过的一句')
    assert.equal(s.canUndo(), false, '重新读数之后还留着旧的撤销栈 = 撤到一份已经不存在的读数')
    assert.deepEqual(s.positionOf('r_001'), { x: 55, y: 66 }, '重新读一份内容不该把用户摆的位置抹掉')
  })

  test('有没落盘的改动时算脏（那一面旗必须看得见）', async () => {
    const s = store()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const inflight = s.dispatch(updateCell(ctx, 'sequence', 'r_001', 'why', '还在写的一句'), async (patch) => {
      await gate
      return receipt(patch)
    })
    assert.equal(s.dirty, true)
    assert.equal(s.saving, true)
    release()
    await inflight
    assert.equal(s.dirty, false, '落成了还不解脏 = 那面旗在说谎')
  })
})

describe('键位：那两列的动作，不是父子', () => {
  test('没选东西时 Tab 与 Delete 都不动', () => {
    assert.equal(intentOf({ key: 'Tab' }, { selection: null }), null)
    assert.equal(intentOf({ key: 'Delete' }, { selection: null }), null)
  })

  test('有选区：Tab 是"在这条之后加一条"，Enter 是"末尾加一条"', () => {
    assert.deepEqual(intentOf({ key: 'Tab' }, { selection: 'r_001' }), { type: 'append-after' })
    assert.deepEqual(intentOf({ key: 'Enter' }, { selection: 'r_001' }), { type: 'append-end' })
    assert.deepEqual(intentOf({ key: 'Enter', metaKey: true }, { selection: 'r_001' }), { type: 'new-lane' })
  })

  test('正在打字时除了 Esc 与那对撤销键一律不劫持（输入法与 Tab 的命门）', () => {
    // 方向键也在这一档里：光标在某一格里时它们属于**那段文字**（退格、移光标），
    // 抢走它作者就退不回一个字、也选不了词 —— 漫游那件事只在没打字时才有。
    for (const key of ['Tab', 'Enter', 'Delete', 'Backspace', 'a', '1', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']) {
      assert.equal(intentOf({ key, editing: true }, { selection: 'r_001' }), null, `${key} 在打字时被抢了`)
    }
    assert.deepEqual(intentOf({ key: 'Escape', editing: true }, { selection: 'r_001' }), { type: 'blur' })
    assert.deepEqual(intentOf({ key: 'z', metaKey: true, editing: true }, { selection: 'r_001' }), { type: 'undo' })
  })

  test('没打字时四个方向键翻成"走到相邻那一条"，且四个方向各是各的', () => {
    // 四条一起钉：漏一条就是那个键按了没反应（而"按了没反应"在这一族里最难查）
    assert.deepEqual(intentOf({ key: 'ArrowLeft' }, { selection: 'r_001' }), { type: 'focus-step', direction: 'left' })
    assert.deepEqual(intentOf({ key: 'ArrowRight' }, { selection: 'r_001' }), { type: 'focus-step', direction: 'right' })
    assert.deepEqual(intentOf({ key: 'ArrowUp' }, { selection: null }), { type: 'focus-step', direction: 'up' })
    assert.deepEqual(intentOf({ key: 'ArrowDown' }, { selection: null }), { type: 'focus-step', direction: 'down' })
  })

  test('⌘F 翻成"查找"，而且**打字中也拦得下来**（它不往文本里塞字符）', () => {
    assert.deepEqual(intentOf({ key: 'f', metaKey: true }, { selection: null }), { type: 'search' })
    assert.deepEqual(intentOf({ key: 'f', ctrlKey: true }, { selection: null }), { type: 'search' })
    assert.deepEqual(
      intentOf({ key: 'F', metaKey: true, editing: true }, { selection: 'r_001' }),
      { type: 'search' },
      '打到一半想去找另一条：那一次 ⌘F 被当成打字放掉了'
    )
    // 没有修饰键的 f 归文本：不许把作者敲的那个字母变成一次查找
    assert.equal(intentOf({ key: 'f' }, { selection: 'r_001' }), null)
    assert.equal(intentOf({ key: 'f', editing: true }, { selection: 'r_001' }), null)
  })

  test('没在打字时 Esc 收起这一屏；正在打字时 Esc 只退编辑、**不许**顺手收屏', () => {
    // 两条必须一起钉：只钉前一条会放过"把 Escape 一律翻成 close"那种实现 ——
    // 那会让用户正在敲的半句被一次收屏吃掉（提交只发生在 blur，卸载不补发 blur）。
    assert.deepEqual(intentOf({ key: 'Escape' }, { selection: 'r_001' }), { type: 'close' })
    assert.deepEqual(intentOf({ key: 'Escape', editing: true }, { selection: 'r_001' }), { type: 'blur' })
    assert.notDeepEqual(intentOf({ key: 'Escape', editing: true }, { selection: null }), { type: 'close' },
      '打字中的 Esc 被拿去收屏了：那一格未提交的文字会随卸载丢掉')
  })

  test('意图里没有任何"子节点/同级"这种树词汇', () => {
    const words = JSON.stringify([
      intentOf({ key: 'Tab' }, { selection: 'r_001' }),
      intentOf({ key: 'Enter' }, { selection: 'r_001' }),
    ])
    assert.ok(!/child|parent|sub|同级|子/i.test(words), `键位语义被拍成树了：${words}`)
  })

  test('Ctrl 与 ⌘ 算同一个修饰键（不拿一个操作系统为难另一个的用户）', () => {
    assert.deepEqual(intentOf({ key: 'z', ctrlKey: true }, { selection: null }), { type: 'undo' })
    assert.deepEqual(intentOf({ key: 'z', ctrlKey: true, shiftKey: true }, { selection: null }), { type: 'redo' })
  })
})

describe('措辞表：作者看得见的那几句话都要有产地', () => {
  /** 组件**只会**替换这些名字（`t()` 的调用面）。表里出现一个没在这里列出的，作者就看见 `{count}`。 */
  const PASSABLE = {
    noun: '一条记录', unit: '条', label: '改一格内容', detail: '那边说的那句话',
    lanes: '第一组', n: 2, sequence: 12, lane: 3, shown: 9, total: 4, width: 800, height: 600, at: 1,
  }

  test('每一句里的 `{token}` 都换得掉（漏传一个参数在屏幕上看得见）', () => {
    for (const key of Object.keys(zhCN) as CanvasMessageKey[]) {
      const left = [...t(key, PASSABLE).matchAll(/\{(\w+)\}/g)].map((m) => m[1])
      assert.deepEqual(left, [], `${key} 里有组件不会替换的占位符：${left}`)
    }
  })

  test('没有一句带 markdown 星号（`title` 与按钮文字都是 plain text）', () => {
    const withStars = (Object.keys(zhCN) as CanvasMessageKey[]).filter((key) => zhCN[key].includes('**'))
    assert.deepEqual(withStars, [], '这些句子里有星号：作者会真的看见两个星号')
  })

  test('这一口新长的句子都在表里（漏一句 = 界面上出现一句空话或一个键名）', () => {
    for (const key of [
      'toolbar.newSequence', 'toolbar.newSequenceTitle', 'toolbar.search',
      'search.placeholder', 'search.close', 'search.none', 'search.count', 'search.total',
      'search.jumpHint', 'search.wrappedForward', 'search.wrappedBackward', 'search.next', 'search.prev',
      'node.insertAfterTitle', 'node.deleteTitle',
      'selection.deleteMany', 'selection.deleteManyTitle',
      'empty.title', 'empty.hint', 'empty.readOnly',
    ] as CanvasMessageKey[]) {
      assert.ok(zhCN[key], `表里没有那一句：${key}`)
    }
    // 缺省那一份**不许**认识本项目：它只能说"一条/横道"那种通用话
    for (const key of ['empty.title', 'search.none', 'node.deleteTitle'] as CanvasMessageKey[]) {
      assert.ok(!/事件|卷|大纲/.test(zhCN[key]), `组件那份缺省话说成了本体：${key} → ${zhCN[key]}`)
    }
  })

  test('计数那一句用 `{at}/{total}`（作者要的"跳到第几处"就靠它）', () => {
    assert.equal(t('search.count', { at: 3, total: 12 }), '第 3/12 处')
    assert.equal(t('search.total', { total: 12 }), '12 处命中')
  })
})
