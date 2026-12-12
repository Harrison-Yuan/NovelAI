/**
 * 本项目 ↔ 画布组件 那层胶水的化身测试 —— `npm run test:canvas`
 *
 * 这一族判据管的是"解耦解没解干净"与"转形状转错了会怎样"：
 * · **投影那一族的四种"看不见"不许折叠成一种**：空格子、`adoption` 的 `null` 与 `undefined`、
 *   读不到的 `source` —— 每折叠一次，界面上就少说一句真话。
 * · **列名与动作名要核对**：核对不上就当场抛，而不是让一个没人认的键发到后端换一句 400。
 * · **本体的那些字只许出现在这一头**：`happen` / `groups` 里的那些键名 / `adoption` / `volumes`。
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
import { t, zhCN } from './canvas/messages.ts'
import type { CanvasMessageKey } from './canvas/messages.ts'
import type { OutlineEntryReceipt, OutlineView } from '@/types/outline.types'
import type { ProposalSlot } from '@/lib/entryAdoption'

/** 一条待采纳的改法（v1.28）：形状逐字对后端 `models.proposal_to_api`。 */
const PROPOSAL: ProposalSlot = {
  cells: [{ key: 'happen', label: '写', value: 'AI 想改的那一版' }],
  note: '和第一章的出场对齐',
  by: 'agent',
  session_id: 's_1',
  turn_seq: 3,
  at: '2026-11-10T12:00:00',
}

const VIEW: OutlineView = {
  exists: true,
  parsable: true,
  parse_error: '',
  missing_cells: [],
  events: [
    {
      id: 'ev_001', label: '采季站的冬天', adoption: null, groups: ['g_001'], threads: ['th_001'],
      chapters: ['chapter_00003'],
      // 这一条挂着一条待采纳的改法（作者面那一格：`cells` + 理由 + 轮次坐标）
      proposed_edit: PROPOSAL,
      cells: [
        { key: 'label', label: '卡片名', text: '采季站的冬天', blank: false },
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
      // （`proposed_edit` 同一族：这条读路也没交那一格。）
      id: 'ev_002', label: 'ev_002', groups: [], threads: [],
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
      id: 'ev_003', label: 'ev_003', adoption: 'pending', groups: ['g_001'], threads: [],
      chapters: [],
      // `null` = 后端把这一格交出来了、而这一条上没人提过改法（与 ev_002 的"没交"是两件事）
      proposed_edit: null,
      cells: [{ key: 'happen', label: '写', text: '他跑了', blank: false }],
    },
  ],
  edges: [{ id: 'e_001', from_id: 'ev_001', to_id: 'ev_002', main: true }],
  groups: [
    {
      id: 'g_001', label: '卷一 签字台', adoption: null, groups: [], threads: [], chapters: [],
      cells: [
        { key: 'name', label: '分组名', text: '卷一 签字台', blank: false },
        { key: 'goal', label: '目标', text: '', blank: true },
      ],
    },
  ],
  threads: [
    {
      id: 'th_001', label: '主线', adoption: null, groups: [], threads: [], chapters: [],
      cells: [{ key: 'name', label: '线名', text: '主线', blank: false }],
    },
  ],
  unknown_keys: [],
  event_count: 3,
  group_count: 1,
  thread_count: 1,
  pending_count: 1,
  proposal_count: 1,
  cell_labels: {
    events: [
      { key: 'label', label: '卡片名', hint: '这张卡在你自己眼里叫什么——空着界面上显示「未命名」' },
      { key: 'happen', label: '写', hint: '这一场实际发生了什么，一句话就够（唯一必填）' },
      { key: 'conflict_shape', label: '冲突形态', hint: '什么在挡着他、怎么挡——阻力长在哪儿' },
      { key: 'choice_cost', label: '选择代价', hint: '他为了往前走，交出了什么' },
      { key: 'info_gap', label: '信息差', hint: '谁知道、谁不知道——读者手里比哪个角色多一张牌' },
      { key: 'hook_in', label: '进钩', hint: '这一场凭什么把读者接住——接的是上一场留下的哪个问题' },
      { key: 'hook_out', label: '出钩', hint: '读者带着哪个没答的问题离开这一场——他就是靠这个往下翻' },
      { key: 'emotion_beat', label: '情绪落点', hint: '读完这一场读者该是什么感觉：爽 / 紧张 / 憋屈 / 期待，一个词' },
      { key: 'setting_check', label: '设定校验', hint: '这一场用到或守住了哪条设定——有没有跟自己前面写的打架' },
      { key: 'foreshadow', label: '伏笔标记', hint: '这一场挖的坑或填的坑——写明是哪一条，别只写「伏笔」' },
    ],
    groups: [
      { key: 'name', label: '分组名', hint: '这一卷 / 这一段叫什么——你自己认得出的那个名字' },
      { key: 'goal', label: '目标', hint: '这一段要把故事推到哪儿、这一卷凭什么存在' },
      { key: 'bet', label: '押', hint: '这一段读者在等什么——你欠下的一次兑现；兑现它的那场就是「爆」' },
    ],
    threads: [{ key: 'name', label: '线名', hint: '这条线跟踪的变化叫什么——人物弧 / 矛盾 / 伏笔' }],
  },
  chapter_labels: { chapter_00003: '第3章「清场夜」' },
}

describe('读数转形状：那四种"看不见"一种都不许折叠', () => {
  test('格名与中文名从读数带来，空着的那一格也在', () => {
    const data = toCanvasData(VIEW)
    assert.deepEqual(data.schema.event.cells.map((c) => c.label),
      ['卡片名', '写', '冲突形态', '选择代价', '信息差', '进钩', '出钩', '情绪落点', '设定校验', '伏笔标记'])
    const first = data.events[0]!
    assert.equal(first.cells.choice_cost, '', '空格子被演成了"没有这一格"')
    assert.equal(first.cells.happen, '他签了「待核」')
    assert.deepEqual(first.groupIds, ['g_001'], '归属没从 `groups` 转过来')
    assert.deepEqual(first.threadIds, ['th_001'], '线没从 `threads` 转过来')
  })

  test('章绑定：ids 给写回、显示名来自后端、`kind` 说得清是哪一类节点', () => {
    const data = toCanvasData(VIEW)
    assert.equal(data.events[0]!.payload!.kind, 'event')
    // `chapters` 是**形状上的一等标签**（与 `groupIds` / `threadIds` 同族），不住 payload：
    // 命令那一层要照着它算"撤销重建这条时要交哪几格"，而组件不许读 `payload`。
    assert.deepEqual(data.events[0]!.chapters, ['chapter_00003'])
    assert.deepEqual(data.events[0]!.payload!.chapter_texts, ['第3章「清场夜」'])
    assert.equal(data.groups[0]!.payload!.kind, 'group')
    assert.deepEqual(data.groups[0]!.chapters, [])
  })

  test('`adoption`：`null` 是"没记过"、`undefined` 是"这条读路没交出这一格"，两个都不许折', () => {
    const data = toCanvasData(VIEW)
    assert.equal(data.events[0]!.payload!.adoption, null)
    assert.equal(data.events[1]!.payload!.adoption, undefined, '读不到被折成"没记过" ⇒ 界面少说一句真话')
    assert.equal(data.events[2]!.payload!.adoption, 'pending')
  })

  test('`source` 读不到就说读不到，不许编一个填上', () => {
    assert.equal(toCanvasData(VIEW).events[0]!.payload!.source, null)
  })

  test('`proposed_edit`：`null` 是"没人提过改法"、`undefined` 是"这条读路没交出这一格"，两个都不许折', () => {
    // 插槽那一头判"有没有改法"只认 `pendingProposal`：把"读不到"折成 `null`，
    // 那一枚徽标与详情里那两枚按钮就把一件没说成的事演成"这一条没有改法"。
    const data = toCanvasData(VIEW)
    assert.deepEqual(data.events[0]!.payload!.proposed_edit, PROPOSAL)
    assert.equal(
      data.events[1]!.payload!.proposed_edit,
      undefined,
      '读不到被折成"没人提过" ⇒ 界面少说一句真话'
    )
    assert.equal(data.events[2]!.payload!.proposed_edit, null)
  })

  test('三列的 `headline` 各点名一格，且只此一处', () => {
    const schema = toCanvasData(VIEW).schema
    assert.equal(schema.event.headline, 'happen', '事件收起时要画的该是唯一必填那一格')
    assert.equal(schema.group.headline, 'name')
    assert.equal(schema.thread.headline, 'name')
    const src = sourceOf('./outlineCanvasBridge.ts')
    assert.equal((src.match(/headline: 'happen'/g) ?? []).length, 1)
    assert.equal((src.match(/headline: 'name'/g) ?? []).length, 2, '分组与线都只画名字')
  })

  test('卡片名那一格由调用方点名（`nameKey`），组件不猜', () => {
    const schema = toCanvasData(VIEW).schema
    assert.equal(schema.event.nameKey, 'label', '事件卡头要画的那一格没点名')
    assert.equal(schema.event.headline, 'happen', '「写」仍是收起时画的那一格（身份 ≠ 内容）')
    assert.equal(schema.group.nameKey, 'name')
    assert.equal(schema.thread.nameKey, 'name')
    // 名字来自读数（投影交的 cells），不是前端另拼的
    assert.equal(toCanvasData(VIEW).events[0]!.cells[schema.event.nameKey!], '采季站的冬天')
  })

  test('边从 `from_id` / `to_id` / `main` 转过来', () => {
    const data = toCanvasData(VIEW)
    assert.deepEqual(data.edges, [{ id: 'e_001', from: 'ev_001', to: 'ev_002', main: true }])
  })
})

describe('发出去之前核对：列名与动作名都要对上那张表', () => {
  test('逐格换形，不多带一个键', () => {
    const body = toEntryPatch({ collection: 'events', action: 'update', entry_id: 'ev_001', fields: { conflict_shape: '期限到了' } })
    assert.deepEqual(body, { collection: 'events', action: 'update', entry_id: 'ev_001', fields: { conflict_shape: '期限到了' } })
  })

  test('`create` 不带 `entry_id`（编号的家在后端），带 `to_index`', () => {
    const body = toEntryPatch({ collection: 'groups', action: 'create', fields: { name: '新的一组' }, to_index: 2 })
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
      collection: 'events', action: 'update', entry_id: 'ev_002', written: [], unlinked: [],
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

  test('内容那条路的回执**没交** `proposed_edit` ⇒ 不许凭空补一个 undefined 进 payload', () => {
    // `commitPayload` 是按键合并的：凭空那一个 `undefined` 会盖掉画布那一行上真实挂着的一条改法
    // —— 屏幕上没了、盘上还在，正是"屏幕与磁盘两份稿子"那一族。
    const base: OutlineEntryReceipt = {
      collection: 'events', action: 'update', entry_id: 'ev_002', written: ['happen'],
      unlinked: [], index: 0, shifted: {}, adoption: null, source: 'user',
    }
    assert.equal('proposed_edit' in toCanvasReceipt(base).node!.payload!, false,
      '回执没交这一格时，payload 里也不许多出这一格')
    // 交出来了就原样带回去（`null` 是"没人提过改法"，是一句真话）
    assert.equal(
      toCanvasReceipt({ ...base, proposed_edit: null }).node!.payload!.proposed_edit,
      null
    )
  })
})

describe('措辞的产地在本项目这一头', () => {
  test('带本体味的几句都在这里，不在组件里', () => {
    assert.equal(OUTLINE_CANVAS_MESSAGES['toolbar.newSequence'], '新建一场')
    // ⚠️ 这一句必须**带 `{noun}`**：分组与线共用同一个键，写成静态的「新的一卷」时，
    // 右键菜单与工具条上会长出两条一模一样的「新的一卷」，而"新建一条线"根本没有入口
    // （作者实测就这么撞上过：卷多了一条、线不见了）。
    assert.equal(OUTLINE_CANVAS_MESSAGES['toolbar.newLane'], '新建{noun}')
    // 删分组/线那一句要说清"撤销会重建新号并把标签补回去"
    assert.match(OUTLINE_CANVAS_MESSAGES['selection.deleteLaneTitle']!, /新号/)
  })

  test('P2 术语收口：两张话术表里不许再说「事件」，也不许说「动作数」', () => {
    // 为什么钉**表里的值**而不是钉源文件：这两张表就是界面上会出现的全部句子，
    // 后来人新加一句只要往表里加一行 —— 钉文件的那条会漏，钉值的不会。
    // 「事件」被赶走是因为它一个词两个所指（大纲里的一场戏 vs 每章 L1 那几十个动作）；
    // 「动作数」是 L1 那个数的名字，它不许进画布（画布谈的是一场戏，不是一章里的动作）。
    const banned = /事件|动作数/
    // ⚠️ 反向自核：谓词得抓得住这两件东西，否则"零命中"是空对空通过
    assert.ok(banned.test('新的事件') && banned.test('- 动作数: 12'), '这条判据的谓词本身抓不住字面')
    const scan = (name: string, table: Record<string, string | undefined>) => {
      const dirty = Object.entries(table).filter(([, text]) => text !== undefined && banned.test(text))
      assert.deepEqual(
        dirty.map(([key, text]) => `${key} → ${text}`),
        [],
        `${name}里还有句子在说被赶走的词（画布对作者一律叫「场」）`
      )
    }
    scan('本项目那一份覆盖', OUTLINE_CANVAS_MESSAGES as Record<string, string | undefined>)
    scan('组件那份缺省表', zhCN as Record<string, string | undefined>)
    // 正面参照物：收口是**换词**，不是把话删干净（删掉半张表也能骗过上面那条）
    assert.match(OUTLINE_CANVAS_MESSAGES['toolbar.newSequence']!, /一场/)
    assert.match(OUTLINE_CANVAS_MESSAGES['node.insertAfterTitle']!, /一场/)
    assert.match(OUTLINE_CANVAS_MESSAGES['node.detachLaneTitle']!, /这场/)
    const sceneSentences = Object.values(OUTLINE_CANVAS_MESSAGES).filter((x) => x && x.includes('场')).length
    assert.ok(sceneSentences >= 10, `满屏只余 ${sceneSentences} 句提到「场」：话术不像被收口，像被整片删掉`)
  })

  test('分组与线的按钮话不一样（共用一句静态话会让两枚按钮同名）', () => {
    const group = t('toolbar.newLane', { noun: '一个分组' }, OUTLINE_CANVAS_MESSAGES)
    const thread = t('toolbar.newLane', { noun: '一条线' }, OUTLINE_CANVAS_MESSAGES)
    assert.equal(group, '新建一个分组')
    assert.equal(thread, '新建一条线')
    assert.notEqual(group, thread, '分组与线在界面上同名 ⇒ 作者分不出哪一枚是新建线')
  })

  test('增删改查那几件的新话也在这一头（组件那份只能讲"一条/一组/一条线"）', () => {
    for (const key of [
      'toolbar.newSequence', 'node.insertAfterTitle', 'node.deleteTitle',
      'search.none', 'empty.title', 'hint.shortcuts',
      'selection.deleteMany', 'selection.deleteManyTitle',
    ] as const) {
      assert.ok(OUTLINE_CANVAS_MESSAGES[key], `那一句没在本项目这头定下来：${key}`)
    }
    assert.match(OUTLINE_CANVAS_MESSAGES['toolbar.newSequence']!, /一场/)
    assert.match(OUTLINE_CANVAS_MESSAGES['node.deleteTitle']!, /撤销/)
    assert.match(OUTLINE_CANVAS_MESSAGES['empty.title']!, /空的/)
    assert.match(OUTLINE_CANVAS_MESSAGES['search.none']!, /没有哪一格/)
    const shortcuts = OUTLINE_CANVAS_MESSAGES['hint.shortcuts']!
    for (const key of ['Tab', '⌘Enter', '⌘F', '←→↑↓', '⌘2']) {
      assert.ok(shortcuts.includes(key), `那行键位说明漏了 ${key}`)
    }
  })

  test('措辞里没有一句带 markdown 星号（它们全渲染成 plain text）', () => {
    const withStars = Object.entries(OUTLINE_CANVAS_MESSAGES).filter(([, text]) => text?.includes('**'))
    assert.deepEqual(withStars.map(([key]) => key), [], '这些句子里有 markdown 星号，界面会原样画出来')
  })

  test('覆盖那一份不许造组件不会替换的 `{token}`（那种占位符会原样画给作者看）', () => {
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

  test('`schema` 那份措辞材料交给组件（`noun` / `unit` / `hint`），组件不许自己拼', () => {
    const schema = outlineCanvasSchema(VIEW.cell_labels)
    assert.equal(schema.event.noun, '一场戏')
    assert.equal(schema.group.unit, '组')
    assert.equal(schema.thread.unit, '条')
    assert.equal(schema.event.collection, 'events')
    assert.equal(schema.group.collection, 'groups')
    assert.equal(schema.thread.collection, 'threads')

    // 「押」这一格那句人话必须**原样透传**：它一旦在胶水或组件里被重写一遍，
    // 界面上说的就和 guide §四 不是同一句了（本口新加的那族判据管的就是这个）。
    const bet = schema.group.cells.find((cell) => cell.key === 'bet')
    assert.equal(bet?.hint, '这一段读者在等什么——你欠下的一次兑现；兑现它的那场就是「爆」')
    assert.deepEqual(
      schema.event.cells.map((cell) => cell.hint),
      VIEW.cell_labels.events.map((cell) => cell.hint),
      '事件那九格的 hint 不是照投影交的那份：胶水自己拼了一份解释'
    )
  })
})

describe('反向封条：组件目录里一个项目字面量都不许有', () => {
  const FORBIDDEN = [
    'happen', 'conflict_shape', 'choice_cost', 'info_gap', 'hook_in', 'hook_out',
    'emotion_beat', 'setting_check', 'foreshadow',
    'goal', 'core_conflict', 'emotion_arc', 'character_arc', 'in_volumes',
    'adoption', 'pending', 'approved', 'agent', 'volumes',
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
