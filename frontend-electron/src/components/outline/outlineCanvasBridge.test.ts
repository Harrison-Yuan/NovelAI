/**
 * 本项目 ↔ 画布组件 那层胶水的化身测试 —— `npm run test:canvas`
 *
 * 这一族判据管的是"解耦解没解干净"与"转形状转错了会怎样"：
 * · **投影那一族的四种"看不见"不许折叠成一种**：空格子、`adoption` 的 `null` 与 `undefined`、
 *   读不到的 `source` —— 每折叠一次，界面上就少说一句真话（N47 那本账）。
 * · **列名与动作名要核对**：核对不上就当场抛，而不是让一个没人认的键发到后端换一句 400。
 * · **本体的那些字只许出现在这一头**：`happen` / `in_volumes` / `adoption` / `events` / `volumes`。
 *   组件目录里出现一个（`test_the_canvas_directory_imports_nothing_from_the_project` 钉），
 *   这块画布就还是认识这个项目。
 */
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  OUTLINE_CANVAS_MESSAGES, outlineCanvasSchema, toCanvasData, toCanvasReceipt, toEntryPatch,
} from './outlineCanvasBridge.ts'
import type { OutlineView } from '@/types/outline.types'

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
      // 这条**没有** `adoption` 那一格：读路没交 ≠ 没记过。折叠掉就说不出"读不到"了。
      id: 'ev_002', label: 'ev_002', in_volumes: [],
      cells: [
        { key: 'hook', label: '接', text: '', blank: true },
        { key: 'cause', label: '因', text: '', blank: true },
        { key: 'happen', label: '写', text: '档案被调走了', blank: false },
        { key: 'new_fact', label: '果', text: '', blank: true },
        { key: 'reader_debt', label: '递', text: '', blank: true },
      ],
    } as unknown as OutlineView['events'][number],
    {
      id: 'ev_003', label: 'ev_003', adoption: 'pending', in_volumes: ['vol_001', 'vol_002'],
      cells: [{ key: 'happen', label: '写', text: '他跑了', blank: false }],
    },
  ],
  volumes: [
    {
      id: 'vol_001', label: '卷一 签字台', adoption: null, in_volumes: [],
      cells: [
        { key: 'name', label: '卷名', text: '卷一 签字台', blank: false },
        { key: 'he_believes', label: '他以为', text: '程序走完就没人能定他的错', blank: false },
        { key: 'end_bet', label: '卷末赌注', text: '', blank: true },
      ],
    },
  ],
  unknown_keys: [],
  event_count: 3,
  volume_count: 1,
  pending_count: 1,
  cell_labels: {
    events: [
      { key: 'hook', label: '接' }, { key: 'cause', label: '因' }, { key: 'happen', label: '写' },
      { key: 'new_fact', label: '果' }, { key: 'reader_debt', label: '递' },
    ],
    volumes: [
      { key: 'name', label: '卷名' }, { key: 'he_believes', label: '他以为' }, { key: 'end_bet', label: '卷末赌注' },
    ],
  },
}

describe('读数转形状：那四种"看不见"一种都不许折叠', () => {
  test('格名与中文名从读数带来，空着的那一格也在', () => {
    const data = toCanvasData(VIEW)
    assert.deepEqual(data.schema.sequence.cells.map((c) => c.label), ['接', '因', '写', '果', '递'])
    const first = data.sequence[0]!
    assert.equal(first.cells.cause, '', '空格子被演成了"没有这一格"')
    assert.equal(first.cells.happen, '他签了「待核」')
    assert.deepEqual(first.laneIds, ['vol_001'], '归属没从 `in_volumes` 转过来')
  })

  test('`adoption`：`null` 是"没记过"、`undefined` 是"这条读路没交出这一格"，两个都不许折', () => {
    const data = toCanvasData(VIEW)
    assert.equal(data.sequence[0]!.payload!.adoption, null)
    assert.equal(data.sequence[1]!.payload!.adoption, undefined, '读不到被折成"没记过" ⇒ 界面少说一句真话')
    assert.equal(data.sequence[2]!.payload!.adoption, 'pending')
  })

  test('`source` 读不到就说读不到，不许编一个填上', () => {
    // 投影那份 `_row_to_dict` 没有 `source` 这一格 ⇒ 这一头不许猜它是 "user"
    assert.equal(toCanvasData(VIEW).sequence[0]!.payload!.source, null)
  })

  test('两列的 `headline` 各点名一格，且**只此一处**', () => {
    const schema = toCanvasData(VIEW).schema
    assert.equal(schema.sequence.headline, 'happen', '事件收起时要画的该是唯一必填那一格')
    assert.equal(schema.lane.headline, 'name')
    // 版面选择也是判断，所以它必须只在这只文件里出现一次（跨仓封条同一条判据）
    const src = sourceOf('./outlineCanvasBridge.ts')
    assert.equal((src.match(/headline: 'happen'/g) ?? []).length, 1)
    assert.equal((src.match(/headline: 'name'/g) ?? []).length, 1)
  })

  test('归属那一格在补丁里叫什么，由这份 schema 点名（组件那边只认 `tagField`）', () => {
    assert.equal(toCanvasData(VIEW).schema.sequence.tagField, 'in_volumes')
  })
})

describe('发出去之前核对：列名与动作名都要对上那张表', () => {
  test('逐格换形，不多带一个键', () => {
    const body = toEntryPatch({ collection: 'events', action: 'update', entry_id: 'ev_001', fields: { cause: '期限到了' } })
    assert.deepEqual(body, { collection: 'events', action: 'update', entry_id: 'ev_001', fields: { cause: '期限到了' } })
  })

  test('`create` 不带 `entry_id`（编号的家在后端），带 `to_index`', () => {
    const body = toEntryPatch({ collection: 'volumes', action: 'create', fields: { name: '新的一卷' }, to_index: 2 })
    assert.equal(body.entry_id, undefined)
    assert.equal(body.to_index, 2)
  })

  test('空 `fields` 不许发一个 `{}` 过去', () => {
    const body = toEntryPatch({ collection: 'events', action: 'delete', entry_id: 'ev_001' })
    assert.equal('fields' in body, false, JSON.stringify(body))
  })

  test('画布点出没声明过的列 ⇒ 当场抛，不许发出去', () => {
    assert.throws(
      () => toEntryPatch({ collection: 'arcs', action: 'update', entry_id: 'a_001', fields: { x: '1' } }),
      /没有的一列/
    )
  })

  test('画布交来后端不认的动作 ⇒ 当场抛（那句 400 不该让作者去看）', () => {
    assert.throws(
      () => toEntryPatch({ collection: 'events', action: 'rename' as 'update', entry_id: 'ev_001' }),
      /不认的动作/
    )
  })
})

describe('回执换回去：那几格以它为准，前端不许自己算', () => {
  test('`entry_id` / `index` / `shifted` 原样带回去', () => {
    const receipt = toCanvasReceipt({
      collection: 'events', action: 'move', entry_id: 'ev_002', written: [], unlinked: [],
      index: 0, shifted: { ev_001: 1, ev_002: 0 }, adoption: null, source: 'user',
    })
    assert.equal(receipt.entry_id, 'ev_002')
    assert.equal(receipt.index, 0)
    assert.deepEqual(receipt.shifted, { ev_001: 1, ev_002: 0 })
  })

  test('采纳态收进 `payload`：那一格的家不在内容通路里', () => {
    const receipt = toCanvasReceipt({
      collection: 'events', action: 'create', entry_id: 'ev_004', written: ['happen'], unlinked: [],
      index: 3, shifted: {}, adoption: 'pending', source: 'agent',
    })
    assert.deepEqual(receipt.node!.payload, { adoption: 'pending', source: 'agent' })
  })
})

describe('措辞的产地在本项目这一头', () => {
  test('带本体味的几句都在这里，不在组件里', () => {
    assert.equal(OUTLINE_CANVAS_MESSAGES['cmd.move'], '挪叙事顺序')
    assert.equal(OUTLINE_CANVAS_MESSAGES['toolbar.newLane'], '新的一卷')
    assert.equal(OUTLINE_CANVAS_MESSAGES['lane.unplaced'], '还没归到任何一卷')
    // `undo.notRevertible` 那句要说得清是"卷号由后端起"，而组件那份只能讲通用话
    assert.match(OUTLINE_CANVAS_MESSAGES['undo.notRevertible']!, /卷的编号由后端起/)
  })

  test('`schema` 那份措辞材料交给组件（`noun` / `unit`），组件不许自己拼', () => {
    const schema = outlineCanvasSchema(VIEW.cell_labels)
    assert.equal(schema.sequence.noun, '一条事件')
    assert.equal(schema.lane.unit, '卷')
    assert.equal(schema.sequence.collection, 'events')
    assert.equal(schema.lane.collection, 'volumes')
  })
})

describe('反向封条：组件目录里一个项目字面量都不许有', () => {
  // 这一族是**大纲本体的名字**。组件叫 `OutlineCanvas` 是可以的（它是"两列 + 泳道"这一块画布），
  // 但它不许认识 `happen` 是哪一格、归属那一格叫什么、采纳态有几种 —— 那些是本项目的事。
  const FORBIDDEN = [
    'happen', 'new_fact', 'reader_debt', 'he_believes', 'end_bet', 'in_volumes',
    'adoption', 'pending', 'approved', 'agent', 'events', 'volumes',
  ]

  test('代码里（剥掉注释）不出现本体词，也不 import 项目模块', () => {
    const dir = new URL('./canvas/', import.meta.url)
    const files = walk(dir)
    assert.ok(files.length > 10, `只找到 ${files.length} 只文件：选择器失效了，这条封条就是摆设`)
    for (const file of files) {
      const code = codeOnly(readFileSync(file, 'utf8'))
      for (const word of FORBIDDEN) {
        assert.ok(
          !new RegExp(`['"\`]${word}['"\`]`).test(code),
          `${file.replace(process.cwd(), '')} 的代码里出现了本体词 '${word}'：它就不通用了`
        )
      }
      assert.ok(!/from ['"]@\//.test(code), `${file.replace(process.cwd(), '')} import 了项目模块`)
      assert.ok(!/from ['"]\.\.[\/\\.]+\.\.[\/\\.]+/.test(code), `${file.replace(process.cwd(), '')} 往目录外 import`)
    }
  })
})

function sourceOf(rel: string): string {
  return readFileSync(fileURLToPath(new URL(rel, import.meta.url)), 'utf8')
}

function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

/** 递归收组件目录里的源文件（跳过那份 CSS：它天生带 `--oc-` 变量名，不参与字面量核对）。 */
function walk(url: URL): string[] {
  const out: string[] = []
  for (const entry of readdirSync(url, { withFileTypes: true })) {
    const here = new URL(`${entry.name}${entry.isDirectory() ? '/' : ''}`, url)
    if (entry.isDirectory()) out.push(...walk(here))
    else if (/\.(ts|tsx)$/.test(entry.name)) out.push(fileURLToPath(here))
  }
  return out
}
