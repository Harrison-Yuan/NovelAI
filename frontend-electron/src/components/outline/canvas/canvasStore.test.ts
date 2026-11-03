/**
 * 数据层 Store 与命令的化身测试 —— `npm run test:canvas`
 *
 * 这一族管的全是"作者会被骗到"那几种形状：
 * · **落盘失败必须回滚**：画布上有、盘上没有，下一次刷新那一格自己消失 ——
 *   那与 §二十六 修的"面板据空态劝作者从头规划"是同一个病，只是这次长在写侧。
 * · **视角不许进撤销栈**：⌘Z 撤的是他对大纲做的事，不是他刚才看哪儿。
 * · **一次拖动 = 一条撤销**：每帧一条的话，⌘Z 要按一分钟才退得掉一次拖动。
 * · **编号的家在后端**：新建那条在回执之前是个临时号，它不可撤销、不可再发补丁，
 *   而后面上报的补丁都必须先把临时号换成真号（`in_volumes` 那串引的是卷 id）。
 * · **采纳态不走这条编辑通路**：那一格只有打标那扇门能翻（后端 `outline_edit` 收到就报错，
 *   这里钉的是前端不许顺手带上）。
 * · **撤销的两种"撤不回来"要有话说**，不许让 ⌘Z 静默失灵。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { OutlineCanvasStore } from './canvasStore.ts'
import {
  clearPositions, createNode, deleteNode, moveNode, setCollapsed, setPosition, setVolumes, updateCell,
} from './canvasCommands.ts'
import { openView } from './projection.ts'
import { intentOf } from './canvasShortcuts.ts'
import { normalize, viewKey } from './viewStorage.ts'
import type { EntryPatch, EntryPatchReceipt, OutlineView } from './outlineCanvas.types.ts'

const VIEW: OutlineView = {
  exists: true,
  parsable: true,
  parse_error: '',
  missing_cells: [],
  events: [
    {
      id: 'ev_001', label: 'ev_001', adoption: null, in_volumes: ['vol_001'],
      cells: [
        { key: 'hook', label: '接', text: '一张身份牌', blank: false },
        { key: 'cause', label: '因', text: '', blank: true },
        { key: 'happen', label: '写', text: '他签了「待核」', blank: false },
        { key: 'new_fact', label: '果', text: '他成了要被核证的人', blank: false },
        { key: 'reader_debt', label: '递', text: '他还留着什么底牌', blank: false },
      ],
    },
    {
      id: 'ev_002', label: 'ev_002', adoption: 'pending', in_volumes: [],
      cells: [
        { key: 'hook', label: '接', text: '', blank: true },
        { key: 'cause', label: '因', text: '', blank: true },
        { key: 'happen', label: '写', text: '档案被调走了', blank: false },
        { key: 'new_fact', label: '果', text: '', blank: true },
        { key: 'reader_debt', label: '递', text: '', blank: true },
      ],
    },
  ],
  volumes: [{
    id: 'vol_001', label: '卷一 签字台', adoption: null, in_volumes: [],
    cells: [
      { key: 'name', label: '卷名', text: '卷一 签字台', blank: false },
      { key: 'he_believes', label: '他以为', text: '程序走完就没人能定他的错', blank: false },
      { key: 'end_bet', label: '卷末赌注', text: '', blank: true },
    ],
  }],
  unknown_keys: [],
  event_count: 2,
  volume_count: 1,
  pending_count: 1,
  cell_labels: {
    events: [
      { key: 'hook', label: '接' }, { key: 'cause', label: '因' }, { key: 'happen', label: '写' },
      { key: 'new_fact', label: '果' }, { key: 'reader_debt', label: '递' },
    ],
    volumes: [{ key: 'name', label: '卷名' }, { key: 'he_believes', label: '他以为' }, { key: 'end_bet', label: '卷末赌注' }],
  },
}

function receipt(patch: EntryPatch, over: Partial<EntryPatchReceipt> = {}): EntryPatchReceipt {
  return {
    collection: patch.collection,
    action: patch.action,
    entry_id: over.entry_id ?? patch.entry_id ?? 'ev_003',
    written: Object.keys(patch.fields ?? {}),
    unlinked: [],
    index: over.index ?? null,
    shifted: over.shifted ?? {},
    adoption: over.adoption ?? null,
    source: over.source ?? 'user',
  }
}

/** 一只假写口：记下每一次发出去的东西，按脚本决定成功还是拒绝。 */
function fakeWrite(result: 'ok' | 'fail' = 'ok', script: Partial<EntryPatchReceipt>[] = []) {
  const sent: EntryPatch[] = []
  let n = 0
  return {
    sent,
    fn: async (patch: EntryPatch): Promise<EntryPatchReceipt> => {
      sent.push(structuredClone(patch))
      if (result === 'fail') throw new Error('这份大纲在盘上已被别处改过（409）：请先刷新')
      const over = script[n++] ?? {}
      return receipt(patch, over)
    },
  }
}

const store = () => new OutlineCanvasStore(VIEW)

describe('投影进来时不许把四种"看不见"折叠成一种', () => {
  test('格名与中文名从读数带来，空着的那一格也在', () => {
    const opened = openView(VIEW)
    assert.deepEqual(opened.cellLabels.events.map((l) => l.label), ['接', '因', '写', '果', '递'])
    const row = opened.events[0]!
    assert.equal(row.cells.cause, '', '空格子被演成了"没有这一格"')
    assert.equal(row.cells.happen, '他签了「待核」')
    assert.deepEqual(row.inVolumes, ['vol_001'])
  })

  test('待批与没记过是两个态，都不许折叠', () => {
    const s = store()
    assert.equal(s.nodeById('ev_002')!.adoption, 'pending')
    assert.equal(s.nodeById('ev_001')!.adoption, null)
  })

  test('`source` 读不到就说读不到，不许编一个填上', () => {
    // 投影那份 `_row_to_dict` 没有 `source` 这一格 ⇒ 画布不许猜它是"user"
    assert.equal(store().nodeById('ev_001')!.source, null)
  })
})

describe('内容动作：一次一条补丁，绝不拼整份文档', () => {
  test('改一格只发那一格', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell('event', 'ev_001', 'cause', '期限到了'), w.fn)
    assert.equal(w.sent.length, 1, JSON.stringify(w.sent))
    assert.deepEqual(w.sent[0]!.fields, { cause: '期限到了' })
    assert.equal(s.nodeById('ev_001')!.cells.cause, '期限到了')
    assert.equal(s.dirty, false, '已经落成了还不脏 = 那面旗在说谎')
    assert.equal(s.notice!.kind, 'saved')
  })

  test('作者可以覆盖自己填过的值（这与 agent 面相反）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell('event', 'ev_001', 'happen', '改过的一句'), w.fn)
    assert.deepEqual(w.sent[0]!.fields, { happen: '改过的一句' })
    assert.equal(s.nodeById('ev_001')!.cells.happen, '改过的一句')
  })

  test('落盘失败 ⇒ 本地必须退回原样，并把后端那句端出来', async () => {
    const s = store()
    const w = fakeWrite('fail')
    await s.dispatch(updateCell('event', 'ev_001', 'cause', '写不进去的一句'), w.fn)
    assert.equal(s.nodeById('ev_001')!.cells.cause, '', '失败了而画布上还留着那句话 —— 作者会以为写着了')
    assert.equal(s.notice!.kind, 'refused')
    assert.match(s.notice!.text, /409|先刷新/, '后端那句实话必须原样给作者看')
    assert.equal(s.canUndo(), false, '失败那次还留在撤销栈里')
  })

  test('一次失焦 = 一条命令（第二次撤销才回到最初）', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell('event', 'ev_001', 'happen', '第一稿'), w.fn)
    await s.dispatch(updateCell('event', 'ev_001', 'happen', '第二稿'), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('ev_001')!.cells.happen, '第一稿')
    await s.undo(w.fn)
    assert.equal(s.nodeById('ev_001')!.cells.happen, '他签了「待核」')
    // 撤销也发补丁（发的是那格的旧值），否则盘上仍是新稿而画布显示旧稿
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { happen: '他签了「待核」' })
  })
})

describe('新建那条：编号的家在后端', () => {
  test('发出去时不许带 id，回来之后临时号换成真号', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'ev_003' }])
    await s.dispatch(createNode('event', 'tmp:event:1', { happen: '' }, []), w.fn)
    assert.equal(w.sent[0]!.action, 'create')
    assert.equal(w.sent[0]!.entry_id, undefined, '前端自己排了号：编号就有了第二个家')
    assert.equal(s.nodeById('ev_003')!.kind, 'event', '回执里的真号没落地到画布')
    assert.equal(s.isProvisional('tmp:event:1'), true, '临时号那个形状本身还在')
    assert.equal(s.nodeById('tmp:event:1'), undefined)
  })

  test('没等到回执时不许撤销', async () => {
    const s = store()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const pending = s.dispatch(createNode('event', 'tmp:event:9', { happen: '' }, []), async (patch) => {
      await gate
      return receipt(patch, { entry_id: 'ev_010' })
    })
    assert.equal(s.canUndo(), false)
    assert.match(s.undoBlocker()!, /回执/, '撤销做不成却没话说 —— ⌘Z 静默失灵')
    release()
    await pending
    assert.equal(s.canUndo(), true)
  })

  test('后续补丁里那个临时号必须被换掉（含 in_volumes 那一串）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'vol_002' }])
    await s.dispatch(createNode('volume', 'tmp:volume:1', { name: '卷二' }, []), w.fn)
    await s.dispatch(setVolumes('ev_001', ['vol_001', 'tmp:volume:1']), w.fn)
    assert.deepEqual(w.sent[w.sent.length - 1]!.fields, { in_volumes: ['vol_001', 'vol_002'] },
      '把临时号发到盘上 = 一条指向不存在的东西的标签（后端不校验标签，没人会拦）')
  })

  test('撤销一次新建 = 请盘上把它删掉', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'ev_003' }])
    await s.dispatch(createNode('event', 'tmp:event:2', { happen: '一句' }, []), w.fn)
    await s.undo(w.fn)
    assert.equal(s.nodeById('ev_003'), undefined)
    assert.deepEqual(w.sent[w.sent.length - 1], { collection: 'events', action: 'delete', entry_id: 'ev_003' })
  })
})

describe('顺序：列表位置就是叙事顺序，盘上没有 order 那一格', () => {
  test('挪一条发的只是 to_index，回执里的新位置被采纳', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ shifted: { ev_001: 1, ev_002: 0 } }])
    await s.dispatch(moveNode('event', 'ev_002', 0), w.fn)
    assert.deepEqual(w.sent[0], { collection: 'events', action: 'move', entry_id: 'ev_002', to_index: 0 })
    const order = s.getState().events.map((n) => n.id)
    assert.deepEqual(order, ['ev_002', 'ev_001'], `按回执重排失败：${order}`)
    assert.ok(!('order' in s.getState().events[0]!.cells), '顺序被当成一格内容存了')
  })

  test('插到中间而不是队尾（画布上"在这条之后加一条"）', async () => {
    const s = store()
    const w = fakeWrite('ok', [{ entry_id: 'ev_003' }])
    await s.dispatch(createNode('event', 'tmp:event:3', { happen: '插在中间' }, [], 1), w.fn)
    assert.equal(w.sent[0]!.to_index, 1)
    assert.equal(s.getState().events[1]!.id, 'ev_003')
  })

  test('删掉一卷不许撤销，而那句话要说得出为什么', async () => {
    const s = store()
    const w = fakeWrite()
    await s.dispatch(deleteNode('volume', 'vol_001'), w.fn)
    assert.deepEqual(s.getState().events[0]!.inVolumes, [], '卷没了而标签还挂着')
    assert.equal(s.canUndo(), false)
    assert.match(s.undoBlocker()!, /卷的编号|撤销不回来/)
  })

  test('删掉一条事件可以撤销（内容回来，编号会变）', async () => {
    const s = store()
    // 两次写：第 1 次是 delete（不关心回执号），第 2 次是撤销那次 delete 的 create
    const w = fakeWrite('ok', [{}, { entry_id: 'ev_009' }])
    await s.dispatch(deleteNode('event', 'ev_002'), w.fn)
    assert.equal(s.nodeById('ev_002'), undefined)
    await s.undo(w.fn)
    assert.equal(s.nodeById('ev_009')!.cells.happen, '档案被调走了')
    assert.deepEqual(w.sent[w.sent.length - 1]!.action, 'create')
  })
})

describe('展示层那一半：本地可撤销，一个字节都不往外发', () => {
  test('拖动中的实时位置不进栈，松手那一下才是一条', async () => {
    const s = store()
    const w = fakeWrite()
    s.moveLive('ev_001', { x: 10, y: 10 })
    s.moveLive('ev_001', { x: 90, y: 60 })
    assert.equal(s.canUndo(), false, '还没派发命令就有东西可撤 = 每帧一条')
    s.dispatch(setPosition('ev_001', undefined, { x: 90, y: 60 }))
    assert.equal(w.sent.length, 0, '坐标被发到后端了（那是投影当事实存）')
    await s.undo()
    assert.equal(s.positionOf('ev_001'), undefined, '撤销一次拖动没回到原位')
  })

  test('视角（平移/缩放）永不进撤销栈', () => {
    const s = store()
    s.setViewport({ x: 400, y: -20, scale: 1.5 })
    // 光这一句才是这条判据的骨头：换完视角**就该没东西可撤**。
    // （变异 t19 打的就是这里 —— 我第一版只断了"撤销后 scale 不变"，
    //  而那在"视角也压栈 + 后面还有一条折叠命令"的栈顶顺序下照样成立，等于没钉住。）
    assert.equal(s.canUndo(), false, '换了一下视角就有东西可撤 ⇒ ⌘Z 会先花在"他刚才看哪儿"')
    assert.equal(s.undoBlocker(), '没有可撤销的动作了')
    s.dispatch(setCollapsed('ev_001', false, true))
    s.undo()
    assert.equal(s.getState().view.viewport.scale, 1.5, '⌘Z 撤掉了"他刚才看哪儿"，内容却一步没退')
    assert.equal(s.isCollapsed('ev_001'), false)
  })

  test('一键整理只丢投影，不动内容也不落后端', () => {
    const s = store()
    const before = s.getState().events.map((n) => n.id)
    s.dispatch(setPosition('ev_001', undefined, { x: 1, y: 2 }))
    const w = fakeWrite()
    s.dispatch(clearPositions({ ev_001: { x: 1, y: 2 } }), w.fn)
    assert.equal(w.sent.length, 0)
    assert.deepEqual(s.getState().events.map((n) => n.id), before)
    s.undo()
    assert.deepEqual(s.positionOf('ev_001'), { x: 1, y: 2 }, '整理排版撤销不回作者摆的位置')
  })

  test('撤销一次改字不许把作者摆好的坐标一起退掉（快照不抄视图态）', async () => {
    // 这条钉的是 `capture()` 只抄两张表、**不抄 view** 那一句：撤销的射程是"作者对内容
    // 做过的动作"，坐标是他自己摆的展示层投影，是另一件事。
    // ⚠️ 顺序要紧：先改字（那一刻抄快照），**再**拖一下节点，然后 ⌘Z 撤的是那笔字。
    // 若快照抄了视图态，作者看到的形状是"我只是改错了一个字，这条却跳回他从没摆过的位置"。
    const s = store()
    const w = fakeWrite()
    await s.dispatch(updateCell('event', 'ev_001', 'happen', '改一笔'), w.fn)
    s.moveLive('ev_001', { x: 300, y: -80 })
    await s.undo(w.fn)
    assert.equal(s.nodeById('ev_001')!.cells.happen, '他签了「待核」', '内容没退回去')
    assert.deepEqual(s.positionOf('ev_001'), { x: 300, y: -80 }, '撤销把坐标也撤了 ⇒ 快照抄了视图态')
  })

  test('视图态那份东西进不了盘：形状坏了也只回落成缺省', () => {
    assert.deepEqual(normalize({ viewport: { x: 'a', scale: 0 }, positions: { e: { x: 1 } }, collapsed: { e: 'yes' } },
      { viewport: { x: 0, y: 0, scale: 1 }, positions: {}, collapsed: {} }).viewport.scale, 0.2,
      'scale=0 那份读数没夹进合法区间：拖拽那一步的除数就靠这个地板')
    assert.equal(normalize('nonsense', { viewport: { x: 0, y: 0, scale: 1 }, positions: {}, collapsed: {} }).viewport.x, 0)
    assert.ok(viewKey('/tmp/book').includes('/tmp/book'), '按作品分键 ⇒ 换一本书不许带着上一本的布局来')
  })
})

describe('打标那一枚按钮（第 29 格）：走另一扇门', () => {
  test('采纳走 adoption 那条路，绝不混进内容补丁', async () => {
    const s = store()
    const w = fakeWrite()
    const flips: Array<[string, string]> = []
    const ok = await s.setAdoption('ev_002', 'approved', async (id, to) => { flips.push([id, to]) })
    assert.equal(ok, true)
    assert.deepEqual(flips, [['ev_002', 'approved']])
    assert.equal(s.nodeById('ev_002')!.adoption, 'approved')
    assert.equal(w.sent.length, 0, '采纳态被写进内容通路了 ⇒ 那一格有了两个家')
  })

  test('那扇门拒绝时本地不许跟着翻', async () => {
    const s = store()
    const ok = await s.setAdoption('ev_002', 'approved', async () => { throw new Error('后端说先刷新') })
    assert.equal(ok, false)
    assert.equal(s.nodeById('ev_002')!.adoption, 'pending', '没批成而画布上看着像批过了')
    assert.equal(s.notice!.kind, 'refused')
  })

  test('画布能改的格名只来自后端那份 `cell_labels`，`adoption` 根本不在里面', () => {
    // 这一条是本口的结构性答案：与其在前端再判一遍"这个键能不能改"
    //（那是第二个家），不如让**可编辑的格名只有一个来源** —— 后端随读数交出的那份名单。
    // 于是"画布顺手把某条建议转正"这件事不是被拦住的，是**没有入口**。
    const labels = openView(VIEW).cellLabels
    const editable = [...labels.events, ...labels.volumes].map((l) => l.key)
    for (const forbidden of ['adoption', 'source', 'created_at', 'updated_at', 'id']) {
      assert.ok(!editable.includes(forbidden), `${forbidden} 出现在可改名单里：那一格有了第二个家`)
    }
    assert.deepEqual(editable, [
      'hook', 'cause', 'happen', 'new_fact', 'reader_debt', 'name', 'he_believes', 'end_bet',
    ])
  })
})

describe('键位：Tab/Enter 的语义按两条平列改写，不是父子', () => {
  test('没选东西时 Tab 与 Delete 都不动', () => {
    assert.equal(intentOf({ key: 'Tab' }, { selection: null }), null)
    assert.equal(intentOf({ key: 'Delete' }, { selection: null }), null)
  })

  test('有选区：Tab 是"在这条之后加一条"，Enter 是"末尾追一条"', () => {
    assert.deepEqual(intentOf({ key: 'Tab' }, { selection: 'ev_001' }), { type: 'append-after' })
    assert.deepEqual(intentOf({ key: 'Enter' }, { selection: 'ev_001' }), { type: 'append-end' })
    assert.deepEqual(intentOf({ key: 'Enter', metaKey: true }, { selection: 'ev_001' }), { type: 'new-volume' })
  })

  test('正在打字时除了 Esc 一律不劫持（输入法与 Tab 的命门）', () => {
    for (const key of ['Tab', 'Enter', 'Delete', 'Backspace', 'a', '1']) {
      assert.equal(intentOf({ key, editing: true }, { selection: 'ev_001' }), null, `${key} 在打字时被抢了`)
    }
    assert.deepEqual(intentOf({ key: 'Escape', editing: true }, { selection: 'ev_001' }), { type: 'blur' })
    assert.deepEqual(intentOf({ key: 'z', metaKey: true, editing: true }, { selection: 'ev_001' }), { type: 'undo' })
  })

  test('没在打字时 Esc 收起画布；正在打字时 Esc 只退编辑、**不许**顺手收窗', () => {
    // 弹窗那一版的键位改口（作者：「画布使用弹窗形式，这样方便用户操作」）。
    // 两条必须一起钉：只钉前一条会放过"把 Escape 一律翻成 close"那种实现 ——
    // 那会让作者正在敲的半句被一次关窗吃掉（提交只发生在 blur，卸载不补发 blur）。
    assert.deepEqual(intentOf({ key: 'Escape' }, { selection: 'ev_001' }), { type: 'close' })
    assert.deepEqual(intentOf({ key: 'Escape', editing: true }, { selection: 'ev_001' }), { type: 'blur' })
    assert.notDeepEqual(intentOf({ key: 'Escape', editing: true }, { selection: null }), { type: 'close' },
      '打字中的 Esc 被拿去收窗了：那一格未提交的文字会随卸载丢掉')
  })

  test('意图里没有任何"子节点/同级"这种树词汇', () => {
    const words = JSON.stringify([
      intentOf({ key: 'Tab' }, { selection: 'ev_001' }),
      intentOf({ key: 'Enter' }, { selection: 'ev_001' }),
    ])
    assert.ok(!/child|parent|sub|同级|子/i.test(words), `键位语义被拍成树了：${words}`)
  })

  test('Ctrl 与 ⌘ 算同一个修饰键（这部桌面跑 mac，但不为难别的系统）', () => {
    assert.deepEqual(intentOf({ key: 'z', ctrlKey: true }, { selection: null }), { type: 'undo' })
    assert.deepEqual(intentOf({ key: 'z', ctrlKey: true, shiftKey: true }, { selection: null }), { type: 'redo' })
  })
})
