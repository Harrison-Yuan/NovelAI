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
// 组件那份**缺省表**：这一头是全场唯一同时拿得到两份表的地方，`{token}` 那本账只能在这里对
import { zhCN } from './canvas/messages.ts'
import type { CanvasMessageKey } from './canvas/messages.ts'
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
        { key: 'happen', label: '写', text: '他签了「待核」', blank: false },
        { key: 'conflict_shape', label: '冲突形态', text: '期限到了', blank: false },
        { key: 'choice_cost', label: '选择代价', text: '', blank: true },
        { key: 'info_gap', label: '信息差', text: '', blank: true },
        { key: 'hook_in', label: '进钩', text: '一张身份牌', blank: false },
        { key: 'hook_out', label: '出钩', text: '他还留着什么底牌', blank: false },
        { key: 'emotion_beat', label: '情绪落点', text: '他成了要被核证的人', blank: false },
        { key: 'setting_check', label: '设定校验', text: '', blank: true },
        { key: 'foreshadow', label: '伏笔标记', text: '', blank: true },
      ],
    },
    {
      // 这条**没有** `adoption` 那一格：读路没交 ≠ 没记过。折叠掉就说不出"读不到"了。
      id: 'ev_002', label: 'ev_002', in_volumes: [],
      cells: [
        { key: 'happen', label: '写', text: '档案被调走了', blank: false },
        { key: 'conflict_shape', label: '冲突形态', text: '', blank: true },
        { key: 'choice_cost', label: '选择代价', text: '', blank: true },
        { key: 'info_gap', label: '信息差', text: '', blank: true },
        { key: 'hook_in', label: '进钩', text: '', blank: true },
        { key: 'hook_out', label: '出钩', text: '', blank: true },
        { key: 'emotion_beat', label: '情绪落点', text: '', blank: true },
        { key: 'setting_check', label: '设定校验', text: '', blank: true },
        { key: 'foreshadow', label: '伏笔标记', text: '', blank: true },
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
        { key: 'goal', label: '目标', text: '', blank: true },
        { key: 'core_conflict', label: '核心矛盾', text: '程序走完就没人能定他的错', blank: false },
        { key: 'emotion_arc', label: '情绪弧线', text: '', blank: true },
        { key: 'character_arc', label: '人物弧线', text: '', blank: true },
      ],
    },
  ],
  unknown_keys: [],
  event_count: 3,
  volume_count: 1,
  pending_count: 1,
  cell_labels: {
    events: [
      { key: 'happen', label: '写' }, { key: 'conflict_shape', label: '冲突形态' },
      { key: 'choice_cost', label: '选择代价' }, { key: 'info_gap', label: '信息差' },
      { key: 'hook_in', label: '进钩' }, { key: 'hook_out', label: '出钩' },
      { key: 'emotion_beat', label: '情绪落点' }, { key: 'setting_check', label: '设定校验' },
      { key: 'foreshadow', label: '伏笔标记' },
    ],
    volumes: [
      { key: 'name', label: '卷名' }, { key: 'goal', label: '目标' }, { key: 'core_conflict', label: '核心矛盾' },
      { key: 'emotion_arc', label: '情绪弧线' }, { key: 'character_arc', label: '人物弧线' },
    ],
  },
}

describe('读数转形状：那四种"看不见"一种都不许折叠', () => {
  test('格名与中文名从读数带来，空着的那一格也在', () => {
    const data = toCanvasData(VIEW)
    assert.deepEqual(data.schema.sequence.cells.map((c) => c.label),
      ['写', '冲突形态', '选择代价', '信息差', '进钩', '出钩', '情绪落点', '设定校验', '伏笔标记'])
    const first = data.sequence[0]!
    assert.equal(first.cells.choice_cost, '', '空格子被演成了"没有这一格"')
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
    const body = toEntryPatch({ collection: 'events', action: 'update', entry_id: 'ev_001', fields: { conflict_shape: '期限到了' } })
    assert.deepEqual(body, { collection: 'events', action: 'update', entry_id: 'ev_001', fields: { conflict_shape: '期限到了' } })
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
    // 删一卷那一句要说清"撤销会重建新号并把标签补回去"（从前那句是"撤不回来、所以按两下"）
    assert.match(OUTLINE_CANVAS_MESSAGES['selection.deleteLaneTitle']!, /新号/)
  })

  test('增删改查那四件的新话也在这一头（组件那份只能讲"一条/横道"）', () => {
    // 这一族是**手感那一口**新长的句子。漏一条不会崩，但作者会在通用话与本体的话之间来回看见两种叫法
    for (const key of [
      'toolbar.newSequence', 'node.insertAfterTitle', 'node.deleteTitle',
      'search.none', 'empty.title', 'hint.shortcuts',
      'selection.deleteMany', 'selection.deleteManyTitle',
    ] as const) {
      assert.ok(OUTLINE_CANVAS_MESSAGES[key], `那一句没在本项目这头定下来：${key}`)
    }
    assert.match(OUTLINE_CANVAS_MESSAGES['toolbar.newSequence']!, /事件/)
    assert.match(OUTLINE_CANVAS_MESSAGES['node.deleteTitle']!, /撤销/)
    // 空态那两句必须真的讲"还没有"，不是演一句"点这里就能开始"的漂亮话
    assert.match(OUTLINE_CANVAS_MESSAGES['empty.title']!, /空的/)
    assert.match(OUTLINE_CANVAS_MESSAGES['search.none']!, /没有哪一格/)
    // 键位那句要说全新增的通路（方向键、⌘F、双击空白都算这一口的契约）
    const shortcuts = OUTLINE_CANVAS_MESSAGES['hint.shortcuts']!
    for (const key of ['Tab', '⌘Enter', '⌘F', '←→↑↓', '双击空白', '拖到另一条事件上', '⌘2']) {
      assert.ok(shortcuts.includes(key), `那行键位说明漏了 ${key}：作者按它没有反应，而没人告诉他该按什么`)
    }
  })

  test('措辞里没有一句带 markdown 星号（它们全渲染成 plain text）', () => {
    // `title` 与按钮文字不吃 markdown：留着 `**这句**` 就是让作者看见两个星号
    // （画布窗口那一头已经犯过三次，判据立在这里钉住整张表）
    const withStars = Object.entries(OUTLINE_CANVAS_MESSAGES).filter(([, text]) => text?.includes('**'))
    assert.deepEqual(withStars.map(([key]) => key), [], '这些句子里有 markdown 星号，界面会原样画出来')
  })

  test('覆盖那一份不许造组件不会替换的 `{token}`（那种占位符会原样画给作者看）', () => {
    // `t()` 只替换调用点真传进来的那些名字。这一头写错一个名字（`{count}` 而组件给的是 `{at}`），
    // 作者看见的就是那句字面量 —— 而这条只能在这里对账：两边的表都只有这一头同时拿得到。
    for (const [key, text] of Object.entries(OUTLINE_CANVAS_MESSAGES)) {
      const mine = [...(text ?? '').matchAll(/\{(\w+)\}/g)].map((m) => m[1] as string)
      if (!mine.length) continue
      const base = new Set(
        [...zhCN[key as CanvasMessageKey].matchAll(/\{(\w+)\}/g)].map((m) => m[1] as string)
      )
      for (const token of mine) {
        assert.ok(base.has(token), `${key} 用了 {${token}}，而组件那一头只替换 ${[...base].join(' / ') || '（没有占位符）'}`)
      }
    }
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
    'happen', 'conflict_shape', 'choice_cost', 'info_gap', 'hook_in', 'hook_out',
    'emotion_beat', 'setting_check', 'foreshadow',
    'goal', 'core_conflict', 'emotion_arc', 'character_arc', 'in_volumes',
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
