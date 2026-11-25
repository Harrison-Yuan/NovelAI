/**
 * 数据层（Store 与命令）的化身测试 —— `npm run test:canvas`
 *
 * 这一族管的全是"用户会被骗到"那几种形状：
 * · **落盘失败必须回滚**：画布上有、那边没有，下一次重新读数那一格自己消失 ——
 *   那与"面板据空态劝用户从头规划"是同一个病，只是这次长在写侧。
 * · **视角不许进撤销栈**：⌘Z 撤的是他对内容做过的动作，不是"他刚才看哪儿"。
 * · **一次拖动 = 一条撤销**：每帧一条的话，⌘Z 要按一分钟才退得掉一次拖动。
 * · **编号的家在调用方**：新建那条在回执之前是个临时号，它不可撤销、不可再发补丁，
 *   而后面上报的补丁都必须先把临时号换成真号（归属标签里引的是分组/线的 id）。
 * · **两份状态两种归宿**：内容发补丁，视图态一个字节都不发。
 * · **撤销的两种"撤不回来"要有话说**，不许让 ⌘Z 静默失灵。
 *
 * ⚠️ 这一只文件住在**组件目录**里，所以它用的夹具也必须是**通用形状**：
 * 出现一个项目词汇（`happen`、`groups` 里的那些键名、`adoption`…）就意味着组件那一侧真的认识它了
 * （反向封条 `test_the_canvas_directory_imports_nothing_from_the_project` 会一起红）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { CanvasStore } from './store/canvasStore.ts'
import {
  clearPositions, createEdge, createNode, deleteEdge, deleteMany, deleteNode, insertEventBetween,
  pasteEvents, setCollapsed, setPositions, setTags, setTagsMany, updateCell,
} from './store/canvasCommands.ts'
import type { CommandContext } from './store/canvasCommands.ts'
import { intentOf } from './engine/canvasShortcuts.ts'
import { t, zhCN } from './messages.ts'
import type { CanvasMessageKey } from './messages.ts'
import { emptyViewState, normalizeViewState } from './store/viewState.ts'
import type { CanvasData, CanvasPatch, CanvasReceipt } from './types.ts'

/** 三类实体的通用形状：事件（三格）+ 分组（两格）+ 线（一格）。**没有一格是本体的名字。** */
const DATA: CanvasData = {
  schema: {
    event: {
      collection: 'rows',
      noun: '一条记录',
      unit: '条',
      headline: 'what',
      cells: [
        { key: 'what', label: '发生什么' },
        { key: 'why', label: '为什么' },
        { key: 'next', label: '接下来' },
      ],
    },
    group: {
      collection: 'groups',
      noun: '一组',
      unit: '组',
      headline: 'title',
      cells: [
        { key: 'title', label: '名字' },
        { key: 'bet', label: '赌注' },
      ],
    },
    thread: {
      collection: 'threads',
      noun: '一线',
      unit: '条',
      headline: 'name',
      cells: [{ key: 'name', label: '线名' }],
    },
  },
  events: [
    { id: 'r_001', cells: { what: '他签了字', why: '', next: '他成了被核证的人' }, groupIds: ['g_001'] },
    { id: 'r_002', cells: { what: '档案被调走', why: '', next: '' }, groupIds: [] },
  ],
  edges: [],
  groups: [{ id: 'g_001', cells: { title: '第一组', bet: '程序走完就没人能定他的错' } }],
  threads: [],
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
    assert.deepEqual(found.groupIds, ['g_001'])
  })

  test('Store 里那一份是**副本**：改了它不许动到 props 里那一份', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '期限到了'), w.fn)
    assert.equal(DATA.events[0]!.cells.why, '', 'props 那份被就地改了（视图层绕过了 dispatch）')
  })
})

describe('内容动作：一次一条补丁，绝不拼整份文档', () => {
  test('改一格只发那一格', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '期限到了'), w.fn)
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
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '写不进去的一句'), w.fn)
    assert.equal(s.nodeById('r_001')!.cells.why, '', '失败了而画布上还留着那句话 —— 用户会以为写着了')
    assert.equal(s.notice!.kind, 'refused')
    assert.match(s.notice!.text, /409|先刷新/, '那边那句实话必须原样给用户看')
    assert.equal(s.canUndo(), false, '失败那次还留在撤销栈里')
  })

  test('一次失焦 = 一条命令（第二次撤销才回到最初）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'what', '第一稿'), w.fn)
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'what', '第二稿'), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_001')!.cells.what, '第一稿')
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_001')!.cells.what, '他签了字')
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { what: '他签了字' })
  })
})

describe('新建那条：编号的家在调用方', () => {
  test('发出去时不许带 id，回来之后临时号换成真号', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    await s.dispatch(createNode(ctx, 'event', 'tmp:event:1', { what: '' }), w.fn)
    assert.equal(w.sent[0]!.action, 'create')
    assert.equal(w.sent[0]!.entry_id, undefined, '前端自己排了号：编号就有了第二个家')
    assert.equal(s.columnOf('r_003'), 'event', '回执里的真号没落地到画布')
    assert.equal(s.isProvisional('tmp:event:1'), true, '临时号那个形状本身还在')
    assert.equal(s.nodeById('tmp:event:1'), undefined)
  })

  test('回执里带的那一份读数要合进这一行（调用方用它回写自己的格）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_004', node: { payload: { flag: 'x' } } }])
    await s.dispatch(createNode(ctx, 'event', 'tmp:event:4', { what: '一句' }), w.fn)
    assert.deepEqual(s.nodeById('r_004')!.payload, { flag: 'x' })
  })

  test('没等到回执时不许撤销', async () => {
    const s = store()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const landing = s.dispatch(createNode(ctx, 'event', 'tmp:event:9', { what: '' }), async (patch) => {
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
    await s.dispatch(createNode(ctx, 'group', 'tmp:group:1', { title: '第二组' }), w.fn)
    await s.dispatch(setTags(ctx, 'groupIds', 'r_001', ['g_001', 'tmp:group:1']), w.fn)
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { groups: ['g_001', 'g_002'] },
      '把临时号发出去 = 一条指向不存在的东西的标签')
  })

  test('**分组卡自己**没有归属：给它改标签 ⇒ 一个补丁都不发，本地也不许改', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setTags(ctx, 'groupIds', 'g_001', ['g_001']), w.fn)
    assert.deepEqual(w.sent, [], '给分组卡发了一次"改归属"：它不在事件表里')
    assert.equal(s.dirty, false, '一次什么都没做的动作把脏标记举起来了')
    assert.equal(s.notice, null, '什么都没发生却报了句话（尤其不许是「已写入」）')
    assert.equal(s.canUndo(), false, '一次"什么都没做"进了撤销栈：⌘Z 会先撤掉一个不存在的动作')
  })

  test('回执回来之后，坐标与选区跟着换真号（新建那张卡不许跳走、也不许丢掉选中）', async () => {
    // 新建那一刻调用方先给它临时号，坐标与"现在选中的是它"都记在临时号上；
    // 回执换成真号时不改名的话：卡会跳回布局算的位置，右上角那排动作也一起消失。
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    s.select('tmp:event:1')
    s.moveLive('tmp:event:1', { x: 300, y: 120 })
    await s.dispatch(createNode(ctx, 'event', 'tmp:event:1', { what: '' }), w.fn)
    assert.deepEqual(s.positionOf('r_003'), { x: 300, y: 120 }, '坐标留在临时号上：卡跳回布局算的位置')
    assert.equal(s.positionOf('tmp:event:1'), undefined, '临时号那一格没被清掉')
    assert.deepEqual(s.getState().selection, ['r_003'], '选中丢了：新建之后那排动作指着一个不存在的 id')
  })

  test('撤销一次新建 = 请那边把它删掉', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_003' }])
    await s.dispatch(createNode(ctx, 'event', 'tmp:event:2', { what: '一句' }), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_003'), undefined)
    assert.deepEqual(w.sent[w.sent.length - 1], { collection: 'rows', action: 'delete', entry_id: 'r_003' })
  })
})

describe('边：一场戏引出 / 导致另一场，分叉与合入', () => {
  test('新建一条因果边：编号家在后端，`from_id`/`to_id`/`main` 原样带出', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'e_001' }])
    await s.dispatch(createEdge(ctx, 'tmp:edge:1', 'r_001', 'r_002', true), w.fn)
    assert.equal(w.sent[0]!.action, 'create')
    assert.equal(w.sent[0]!.entry_id, undefined)
    assert.equal(w.sent[0]!.collection, 'edges')
    assert.deepEqual(w.sent[0]!.fields, { from_id: 'r_001', to_id: 'r_002', main: true })
    assert.equal(s.edgeById('e_001')!.main, true)
    assert.equal(s.isProvisional('tmp:edge:1'), true)
  })

  test('删一条边：撤销重建回来', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'e_001' }, {}, { entry_id: 'e_009' }])
    await s.dispatch(createEdge(ctx, 'tmp:edge:1', 'r_001', 'r_002', false), w.fn)
    await s.dispatch(deleteEdge(ctx, 'e_001'), w.fn)
    assert.equal(s.edgeById('e_001'), undefined)
    await s.undo(w.fn)
    assert.equal(s.edgeById('e_009')!.from, 'r_001')
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { from_id: 'r_001', to_id: 'r_002', main: false })
  })

  test('删事件连带删所有指着它的边', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, { entry_id: 'e_009' }])
    await s.dispatch(createEdge(ctx, 'tmp:edge:1', 'r_001', 'r_002', true), w.fn)
    await s.dispatch(deleteNode(ctx, 'event', 'r_001'), w.fn)
    assert.equal(s.edgeById('e_001'), undefined, '删了节点还留着指向它的边')
  })

  test('撤销删事件：被连带删掉的边要一起建回来，两端改认新号', async () => {
    const LINKED: CanvasData = {
      ...DATA,
      events: [...DATA.events, { id: 'r_000', cells: { what: '前一场', why: '', next: '' } }],
      edges: [
        { id: 'e_001', from: 'r_001', to: 'r_002', main: true },
        { id: 'e_002', from: 'r_000', to: 'r_001', main: false },
      ],
    }
    const s = new CanvasStore(LINKED)
    const w = fakeWrite('ok', [{}, { entry_id: 'r_009' }, { entry_id: 'e_009' }, { entry_id: 'e_010' }])
    await s.dispatch(deleteNode(ctx, 'event', 'r_001'), w.fn)
    assert.deepEqual(s.getState().edges, [], '删事件没把指着它的边删掉')

    await s.undo(w.fn)
    assert.ok(s.nodeById('r_009'), '撤销没有把卡建回来')
    assert.deepEqual(
      s.getState().edges.map((edge) => [edge.id, edge.from, edge.to, edge.main]),
      [
        ['e_009', 'r_009', 'r_002', true],
        ['e_010', 'r_000', 'r_009', false],
      ],
      '撤销只把卡建回来、边丢了（或者还指着那个已经不存在的旧号）'
    )
    assert.deepEqual(
      w.sent.slice(-2).map((patch) => patch.fields),
      [
        { from_id: 'r_009', to_id: 'r_002', main: true },
        { from_id: 'r_000', to_id: 'r_009', main: false },
      ],
      '盘上没有把边重建回来'
    )
  })

  test('撤销删事件：标签与标章也要一起重建（只重建 cells 会静默丢三格）', async () => {
    // `cells` 结构上只装得下文本格；归属标签与标章都在它外面。
    // 只抄 `cells` 的重建会建出一张"卡回来了、归属与标章没了"的条目：
    // 撤销那一刻画布看着完好（状态是整片快照放回去的），下一次重新读数才发现少了。
    const TAGGED: CanvasData = {
      ...DATA,
      events: [
        ...DATA.events,
        {
          id: 'r_000', cells: { what: ' tagged 的一场', why: '', next: '' },
          groupIds: ['g_001'], threadIds: ['t_001'], chapters: ['c_003', 'c_004'],
        },
      ],
    }
    const s = new CanvasStore(TAGGED)
    const w = fakeWrite('ok', [{}, { entry_id: 'r_009' }])
    await s.dispatch(deleteNode(ctx, 'event', 'r_000'), w.fn)
    await s.undo(w.fn)

    const create = w.sent.find((patch) => patch.action === 'create')
    assert.ok(create, '撤销没有重建那条事件')
    assert.deepEqual(
      create!.fields,
      {
        what: ' tagged 的一场', why: '', next: '',
        groups: ['g_001'], threads: ['t_001'], chapters: ['c_003', 'c_004'],
      },
      '撤销建回来的是一条没归属、没标章的空壳'
    )
  })

  test('批量删事件：撤销时边等所有卡都回来才建（两端都在这一批也接得上）', async () => {
    const LINKED: CanvasData = {
      ...DATA,
      events: [...DATA.events, { id: 'r_000', cells: { what: '前一场', why: '', next: '' } }],
      edges: [
        { id: 'e_001', from: 'r_001', to: 'r_002', main: true },
        { id: 'e_002', from: 'r_000', to: 'r_001', main: false },
      ],
    }
    const s = new CanvasStore(LINKED)
    const w = fakeWrite('ok', [
      {}, {},
      { entry_id: 'r_010' }, { entry_id: 'r_011' },
      { entry_id: 'e_010' }, { entry_id: 'e_011' },
    ])
    await s.dispatch(deleteMany(ctx, ['r_000', 'r_001']), w.fn)
    assert.deepEqual(s.getState().edges, [])

    await s.undo(w.fn)
    assert.deepEqual(
      s.getState().edges.map((edge) => [edge.id, edge.from, edge.to]),
      [
        ['e_010', 'r_010', 'r_002'],
        ['e_011', 'r_011', 'r_010'],
      ],
      '批量撤销之后边没回来，或者两端还停在这一批的旧号上'
    )
    assert.deepEqual(
      w.sent.slice(-2).map((patch) => patch.fields),
      [
        { from_id: 'r_010', to_id: 'r_002', main: true },
        { from_id: 'r_011', to_id: 'r_010', main: false },
      ]
    )
  })
})

describe('边的中间插入一条：一次动作、一条撤销', () => {
  const LINKED: CanvasData = {
    ...DATA,
    edges: [{ id: 'e_001', from: 'r_001', to: 'r_002', main: true }],
  }
  const spec = {
    from: 'r_001', to: 'r_002', main: true,
    tempLeftId: 'tmp:edge:1', tempRightId: 'tmp:edge:2',
  }
  test('补丁按「删旧边 → 建卡 → 两条新边」发，新边两端都落在真号上', async () => {
    const s = new CanvasStore(LINKED)
    const w = fakeWrite('ok', [{}, { entry_id: 'r_003' }, { entry_id: 'e_002' }, { entry_id: 'e_003' }])
    await s.dispatch(insertEventBetween(ctx, 'tmp:event:1', { what: '' }, spec), w.fn)
    assert.deepEqual(w.sent.map((patch) => patch.action), ['delete', 'create', 'create', 'create'],
      '一次插入不是"删旧边 + 三件新建"')
    assert.deepEqual(w.sent[0], { collection: 'edges', action: 'delete', entry_id: 'e_001' })
    assert.deepEqual(w.sent[2]!.fields, { from_id: 'r_001', to_id: 'r_003', main: true })
    assert.deepEqual(w.sent[3]!.fields, { from_id: 'r_003', to_id: 'r_002', main: true })
    assert.deepEqual([s.edgeById('e_002')!.from, s.edgeById('e_002')!.to], ['r_001', 'r_003'])
    assert.deepEqual([s.edgeById('e_003')!.from, s.edgeById('e_003')!.to], ['r_003', 'r_002'])
    assert.equal(s.canUndo(), true, '插入之后按一次 ⌘Z 退不掉：它长得像三件事')
  })

  test('撤销一次就退干净：卡与两条新边都不在，旧边以新号回来', async () => {
    const s = new CanvasStore(LINKED)
    const w = fakeWrite('ok', [
      {}, { entry_id: 'r_003' }, { entry_id: 'e_002' }, { entry_id: 'e_003' },
      {}, {}, {}, { entry_id: 'e_009' },
    ])
    await s.dispatch(insertEventBetween(ctx, 'tmp:event:1', { what: '' }, spec), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_003'), undefined)
    assert.equal(s.edgeById('e_002'), undefined)
    assert.equal(s.edgeById('e_003'), undefined)
    const back = s.getState().edges[0]!
    assert.equal(back.id, 'e_009', '旧边重建回来没换成新号：下一次编辑会带着一个已删的号发出去')
    assert.deepEqual([back.from, back.to, back.main], ['r_001', 'r_002', true])
    assert.equal(w.sent[w.sent.length - 1]!.action, 'create')
  })

  test('重做：三个号都换成这一次新建回来的真号（不许留着上一次那个已删的）', async () => {
    const s = new CanvasStore(LINKED)
    const w = fakeWrite('ok', [
      {}, { entry_id: 'r_003' }, { entry_id: 'e_002' }, { entry_id: 'e_003' },
      {}, {}, {}, { entry_id: 'e_009' },
      {}, { entry_id: 'r_010' }, { entry_id: 'e_010' }, { entry_id: 'e_011' },
    ])
    await s.dispatch(insertEventBetween(ctx, 'tmp:event:1', { what: '' }, spec), w.fn)
    await s.undo(w.fn)
    await s.redo(w.fn)
    assert.ok(s.nodeById('r_010'), '重做之后卡没换成新号')
    assert.equal(s.nodeById('r_003'), undefined, '重做把旧号留下了：画布上是两张卡')
    assert.equal(s.edgeById('e_010')!.to, 'r_010')
    assert.equal(s.edgeById('e_011')!.from, 'r_010')
  })
})

describe('粘贴：内容与标签一起交，边不跟着来；一次粘贴一条撤销', () => {
  test('一条补丁一条 create，标签随 create 一起交（不另发一次改归属）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_010' }, { entry_id: 'r_011' }])
    s.selectMany(['tmp:event:1', 'tmp:event:2'])
    await s.dispatch(pasteEvents(ctx, [
      { tempId: 'tmp:event:1', cells: { what: '抄来的' }, groupIds: ['g_001'], at: { x: 300, y: 120 } },
      { tempId: 'tmp:event:2', cells: { what: '又一抄' } },
    ]), w.fn)
    assert.deepEqual(w.sent.map((patch) => patch.action), ['create', 'create'], '粘贴被拆成了别的动作')
    assert.deepEqual(w.sent[0]!.fields, { what: '抄来的', groups: ['g_001'] })
    assert.equal('threads' in w.sent[1]!.fields!, false, '空标签也带了一个空数组过去')
    assert.deepEqual(s.nodeById('r_010')!.groupIds, ['g_001'])
    assert.deepEqual(s.getState().selection, ['r_010', 'r_011'], '粘完选区没换成真号')
    assert.deepEqual(s.positionOf('r_010'), { x: 300, y: 120 }, '坐标留在临时号上：粘出来的卡跳回布局')
    assert.equal(s.canUndo(), true)
  })

  test('撤销一次退干净：几条都删掉，坐标与选区不留残影', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'r_010' }, { entry_id: 'r_011' }, {}, {}])
    s.selectMany(['tmp:event:1', 'tmp:event:2'])
    await s.dispatch(pasteEvents(ctx, [
      { tempId: 'tmp:event:1', cells: { what: '抄来的' }, at: { x: 300, y: 120 } },
      { tempId: 'tmp:event:2', cells: { what: '又一抄' } },
    ]), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('r_010'), undefined)
    assert.equal(s.nodeById('r_011'), undefined)
    assert.equal(s.positionOf('r_010'), undefined)
    assert.deepEqual(s.getState().selection, [])
    assert.deepEqual(
      w.sent.slice(-2).map((patch) => [patch.action, patch.entry_id]),
      [['delete', 'r_010'], ['delete', 'r_011']],
      '撤销没有把粘出来的那几条逐条删掉'
    )
    assert.equal(s.canUndo(), false, '一次粘贴在撤销栈里留了多条')
  })
})

describe('删分组 / 删线：撤销 = 重建成新号 + 把别处的标签改回新号', () => {
  test('删掉一条分组：撤销一次点击、一次 ⌘Z 退干净', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, { entry_id: 'g_009' }, {}])
    await s.dispatch(deleteNode(ctx, 'group', 'g_001'), w.fn)
    assert.deepEqual(s.getState().events[0]!.groupIds, [], '分组没了而标签还挂着')
    assert.equal(s.canUndo(), true, '删分组仍然不许撤销')

    await s.undo(w.fn)
    assert.deepEqual(s.getState().groups.map((n) => n.id), ['g_009'], '没有把那个分组重建到画布上')
    assert.deepEqual(s.nodeById('r_001')!.groupIds, ['g_009'],
      '标签没改认新号：画布上归到一条已经不存在的分组')
    const sent = w.sent.slice(1)
    assert.equal(sent[0]!.action, 'create')
    assert.deepEqual(sent[0]!.fields, { title: '第一组', bet: '程序走完就没人能定他的错' })
    assert.deepEqual(sent[1], {
      collection: 'rows', action: 'update', entry_id: 'r_001', fields: { groups: ['g_009'] },
    })
  })

  test('删掉队列里的一条可以撤销（内容回来，编号会变）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, { entry_id: 'r_009' }])
    await s.dispatch(deleteNode(ctx, 'event', 'r_002'), w.fn)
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
    assert.equal(s.canUndo(), false, '换了一下视角就有东西可撤 ⇒ ⌘Z 会先花在"他刚才看哪儿"')
    assert.equal(s.undoBlocker(), '没有可撤销的动作了')
    s.dispatch(setCollapsed('r_001', false, true))
    s.undo()
    assert.equal(s.getState().view.viewport.scale, 1.5, '⌘Z 撤掉了"他刚才看哪儿"，内容却一步没退')
    assert.equal(s.isCollapsed('r_001'), false)
  })

  test('一键整理只丢投影，不动内容也不发补丁', () => {
    const s = store()
    const before = s.getState().events.map((n) => n.id)
    s.dispatch(setPositions([{ id: 'r_001', to: { x: 1, y: 2 } }]))
    const w = fakeWrite()
    s.dispatch(clearPositions({ r_001: { x: 1, y: 2 } }), w.fn)
    assert.equal(w.sent.length, 0)
    assert.deepEqual(s.getState().events.map((n) => n.id), before)
    s.undo()
    assert.deepEqual(s.positionOf('r_001'), { x: 1, y: 2 }, '整理排版撤销不回用户摆的位置')
  })

  test('撤销一次改字不许把用户摆好的坐标一起退掉（快照不抄视图态）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'what', '改一笔'), w.fn)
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
    // 底纹开关只认真正的 boolean：`"yes"` 那种读数收下来 = 网格"自己开着"
    assert.equal(normalizeViewState({ grid: true }, fallback).grid, true)
    assert.equal(normalizeViewState({ grid: 'yes' }, fallback).grid, false)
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
  test('两张一起挪只压一条栈；撤销回到各自起手那一格（没摆过的回到投影）', async () => {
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

describe('归属要能减：摘掉一个标签发的仍是整串', () => {
  test('摘掉之后补丁里那一格少一个（不是发一条 delete）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setTags(ctx, 'groupIds', 'r_001', []), w.fn)
    assert.deepEqual(w.sent[0], {
      collection: 'rows', action: 'update', entry_id: 'r_001', fields: { groups: [] },
    })
    assert.deepEqual(s.nodeById('r_001')!.groupIds, [])
  })
})

describe('批量：一次手势 = 一条撤销', () => {
  test('框选几条拖进同一分组：一条命令发几条补丁，撤销一次全退', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(setTagsMany(ctx, 'groupIds', [
      { id: 'r_001', values: ['g_001'] },
      { id: 'r_002', values: ['g_001'] },
    ]), w.fn)
    assert.equal(w.sent.length, 2, '两条各一条补丁')
    assert.deepEqual(w.sent.map((patch) => patch.fields), [
      { groups: ['g_001'] }, { groups: ['g_001'] },
    ])
    assert.deepEqual(s.nodeById('r_002')!.groupIds, ['g_001'])
    await s.undo(w.fn)
    assert.deepEqual(s.nodeById('r_002')!.groupIds, [], '撤销没退回')
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { groups: [] },
      '撤销发出去的还是"改后"那一串：盘上等于没撤')
    assert.equal(s.canUndo(), false, '批量归属在栈里留了多条')
  })

  test('一次删一条（批次那条路）：撤销按**原位**重建，且编号会变', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, { entry_id: 'r_101' }])
    await s.dispatch(deleteMany(ctx, ['r_001']), w.fn)
    assert.deepEqual(s.getState().events.map((node) => node.id), ['r_002'])
    await s.undo(w.fn)
    assert.deepEqual(s.getState().events.map((node) => node.id), ['r_101', 'r_002'],
      '重建回来插到了队尾：原位那条顺序没了')
    assert.equal(s.canUndo(), false, '批量删除在栈里留了多条')
  })

  test('一次删两条：一条命令、两条 delete', async () => {
    const s = store()
    const w = fakeWrite('ok', [{}, {}, { entry_id: 'r_101' }, { entry_id: 'r_102' }])
    await s.dispatch(deleteMany(ctx, ['r_001', 'r_002']), w.fn)
    assert.equal(w.sent.filter((patch) => patch.action === 'delete').length, 2)
    assert.equal(s.canUndo(), true, '一次删两条压了不止一条栈')
    assert.deepEqual(s.getState().events, [])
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
    const editable = [
      ...DATA.schema.event.cells, ...DATA.schema.group.cells, ...DATA.schema.thread.cells,
    ].map((c) => c.key)
    for (const forbidden of ['id', 'payload', 'created_at', 'updated_at']) {
      assert.ok(!editable.includes(forbidden), `${forbidden} 出现在可改名单里：那一格有了第二个家`)
    }
    assert.deepEqual(editable, ['what', 'why', 'next', 'title', 'bet', 'name'])

    const s = store()
    const w = fakeWrite()
    s.commitPayload('r_002', { flag: 'ok' })
    await s.dispatch(updateCell(ctx, 'event', 'r_002', 'why', '改一格'), w.fn)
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
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '只读时打的一句'), w.fn)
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
    await s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '已落盘的一句'), w.fn)
    s.moveLive('r_001', { x: 55, y: 66 })
    const next: CanvasData = {
      ...DATA,
      events: [{ id: 'r_001', cells: { what: '别处改过的一句', why: '', next: '' }, groupIds: [] }],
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
    const inflight = s.dispatch(updateCell(ctx, 'event', 'r_001', 'why', '还在写的一句'), async (patch) => {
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

describe('键位：那几类的动作，不是父子', () => {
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
    for (const key of ['Tab', 'Enter', 'Delete', 'Backspace', 'a', '1', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']) {
      assert.equal(intentOf({ key, editing: true }, { selection: 'r_001' }), null, `${key} 在打字时被抢了`)
    }
    assert.deepEqual(intentOf({ key: 'Escape', editing: true }, { selection: 'r_001' }), { type: 'blur' })
    assert.deepEqual(intentOf({ key: 'z', metaKey: true, editing: true }, { selection: 'r_001' }), { type: 'undo' })
  })

  test('没打字时四个方向键翻成"走到相邻那一条"，且四个方向各是各的', () => {
    assert.deepEqual(intentOf({ key: 'ArrowLeft' }, { selection: 'r_001' }), { type: 'focus-step', direction: 'left' })
    assert.deepEqual(intentOf({ key: 'ArrowRight' }, { selection: 'r_001' }), { type: 'focus-step', direction: 'right' })
    assert.deepEqual(intentOf({ key: 'ArrowUp' }, { selection: null }), { type: 'focus-step', direction: 'up' })
    assert.deepEqual(intentOf({ key: 'ArrowDown' }, { selection: null }), { type: 'focus-step', direction: 'down' })
  })

  test('⌘C / ⌘V：复制要有选区，粘贴不要求；打字中一律让给输入框', () => {
    assert.deepEqual(intentOf({ key: 'c', metaKey: true }, { selection: 'r_001' }), { type: 'copy' })
    assert.equal(intentOf({ key: 'c', metaKey: true }, { selection: null }), null,
      '什么都没选中也把 ⌘C 吞了')
    assert.deepEqual(intentOf({ key: 'v', metaKey: true }, { selection: null }), { type: 'paste' })
    assert.deepEqual(intentOf({ key: 'V', ctrlKey: true }, { selection: null }), { type: 'paste' })
    for (const key of ['c', 'v']) {
      assert.equal(
        intentOf({ key, metaKey: true, editing: true }, { selection: 'r_001' }),
        null,
        `打字中的 ⌘${key.toUpperCase()} 被画布抢了：那一格里的复制粘贴会失灵`
      )
    }
  })

  test('⌥ + 方向键 = 微调：一步一像素，按住 ⇧ 走十像素；没选中时不翻出来', () => {
    assert.deepEqual(
      intentOf({ key: 'ArrowRight', altKey: true }, { selection: 'r_001' }),
      { type: 'nudge', dx: 1, dy: 0 }
    )
    assert.deepEqual(
      intentOf({ key: 'ArrowUp', altKey: true, shiftKey: true }, { selection: 'r_001' }),
      { type: 'nudge', dx: 0, dy: -10 }
    )
    assert.equal(intentOf({ key: 'ArrowLeft', altKey: true }, { selection: null }), null,
      '什么都没选中也吞了 ⌥←')
    // 打字中那几键归文字（Alt+方向键在 macOS 上是按词跳）
    assert.equal(intentOf({ key: 'ArrowLeft', altKey: true, editing: true }, { selection: 'r_001' }), null)
  })

  test('⌘F 翻成"查找"，而且**打字中也拦得下来**（它不往文本里塞字符）', () => {
    assert.deepEqual(intentOf({ key: 'f', metaKey: true }, { selection: null }), { type: 'search' })
    assert.deepEqual(intentOf({ key: 'f', ctrlKey: true }, { selection: null }), { type: 'search' })
    assert.deepEqual(
      intentOf({ key: 'F', metaKey: true, editing: true }, { selection: 'r_001' }),
      { type: 'search' },
      '打到一半想去找另一条：那一次 ⌘F 被当成打字放掉了'
    )
    assert.equal(intentOf({ key: 'f' }, { selection: 'r_001' }), null)
    assert.equal(intentOf({ key: 'f', editing: true }, { selection: 'r_001' }), null)
  })

  test('没在打字时 Esc 收起这一屏；正在打字时 Esc 只退编辑、**不许**顺手收屏', () => {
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
    lanes: '第一组', n: 2, edges: 2, sequence: 12, lane: 3, shown: 9, total: 4, width: 800, height: 600, at: 1,
    filled: 3, empty: 6,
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
      // 卡面降密度之后长出来的那几句：读数、入口、带字的动作、抽屉里逐条改
      'node.cellsTally', 'node.cellsEmpty', 'node.cellsFull', 'node.openEditorTitle', 'node.charCount',
      'node.insertAfterLabel', 'node.deleteLabel', 'node.pinLaneTitle',
      'drawer.stepPrev', 'drawer.stepNext', 'drawer.stepPrevTitle', 'drawer.stepNextTitle',
      'selection.deleteMany', 'selection.deleteManyTitle',
      'empty.title', 'empty.hint', 'empty.readOnly',
    ] as CanvasMessageKey[]) {
      assert.ok(zhCN[key], `表里没有那一句：${key}`)
    }
    for (const key of [
      'empty.title', 'search.none', 'node.deleteTitle', 'node.cellsFull', 'node.openEditorTitle',
    ] as CanvasMessageKey[]) {
      assert.ok(!/事件|卷|大纲/.test(zhCN[key]), `组件那份缺省话说成了本体：${key} → ${zhCN[key]}`)
    }
  })

  test('卡上那行读数拼得出来：填了几格、还空几格（空格那一句不许在屏幕上留占位符）', () => {
    assert.equal(
      t('node.cellsTally', { filled: 3, total: 9 }) + t('node.cellsEmpty', { empty: 6 }),
      '已填 3/9 格 · 还空 6 格'
    )
    assert.equal(t('node.cellsFull'), '每一格都写了')
    assert.equal(t('node.charCount', { n: 128 }), '128 字')
    // 「上一场/下一场」那个字来自调用方那份 schema 的量词，组件不许自己写死
    assert.equal(t('drawer.stepNext', { unit: '条' }), '下一条')
  })

  test('计数那一句用 `{at}/{total}`（作者要的"跳到第几处"就靠它）', () => {
    assert.equal(t('search.count', { at: 3, total: 12 }), '第 3/12 处')
    assert.equal(t('search.total', { total: 12 }), '12 处命中')
  })
})
