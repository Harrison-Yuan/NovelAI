/**
 * `taskChanges.ts` 的化身测试 —— `npm run test:lib`
 *
 * 这里钉的是"作者在点撤回之前看见的那几句话"。它比看起来重要：
 * 落点规则建在"快照存的是被覆盖掉的那一版"这件反直觉的事上，
 * 措辞一旦说成"撤销第 N 次写入"，作者就会以为退的是那一次之后 —— 差一整版。
 *
 * 反面案例全部来自真实会画错的三种：
 *   1. 把没退干净的东西报成成功（note 非空却说"已撤回"）
 *   2. 把"本轮新建的章"说成"退回某一版"（那样作者会以为稿子还在，只是旧一点）
 *   3. 判据随字段缺失而翻转（工具名大小写、state 缺省都算过）
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  chapterActionLine,
  chapterWarningLines,
  flowMixedNote,
  flowRowExpandable,
  flowRowLine,
  flowSummary,
  outcomeIncomplete,
  outcomeText,
  planNeedsConfirmation,
  planText,
  turnMayTouchDrafts,
  voidText,
} from './taskChanges.ts'
import type {
  TaskChangeReport,
  TaskChapterImpact,
  TaskRollbackResult,
  ChapterChange,
} from '@/api/project.api'
import type { TurnView } from '@/types/transcript.types'

function turnWith(nodes: Array<{ name: string; state?: string }>): TurnView {
  return {
    turn: 1,
    user_text: '',
    nodes: nodes.map((n, i) => ({
      node_type: 'tool',
      node_id: `n${i}`,
      call_id: `c${i}`,
      name: n.name,
      state: (n.state ?? 'ok') as 'ok',
      turn: 1,
      step: null,
      kind: 'action',
      headline: '',
      args: {},
      started_ts: '',
    })),
    answer: '',
    counts: {},
    started_ts: '',
    ended_ts: '',
    metadata: {},
  } as unknown as TurnView
}

function impact(over: Partial<TaskChapterImpact> = {}): TaskChapterImpact {
  return {
    chapter_no: 1,
    chapter_id: 'chapter_00001',
    title: '雨夜',
    order: 1,
    word_count: 3000,
    action: 'restore',
    landing_version: 3,
    landing_source: 'pre_accept',
    landing_readable: true,
    task_versions: [3],
    unowned_after_landing: [],
    foreign_after_landing: [],
    pinned_after_landing: [],
    pending_proposals: [],
    foreign_pending_proposals: 0,
    unowned_pending_proposals: 0,
    already_at_landing: false,
    needs_confirmation: false,
    ...over,
  }
}

function report(chapters: TaskChapterImpact[], over: Partial<TaskChangeReport> = {}): TaskChangeReport {
  return {
    success: true,
    session_id: 'sess_x',
    turn_seqs: [1],
    generated_at: 0,
    summary: {
      touched: chapters.filter((c) => c.action !== 'none').length,
      to_delete: chapters.filter((c) => c.action === 'delete').length,
      to_restore: chapters.filter((c) => c.action === 'restore' && !c.already_at_landing).length,
      pending_proposals: chapters.reduce((s, c) => s + c.pending_proposals.length, 0),
      needs_confirmation: chapters.some((c) => c.needs_confirmation),
      blocked: [],
    },
    chapters,
    ...over,
  }
}

function outcome(over: Partial<TaskRollbackResult> = {}): TaskRollbackResult {
  return {
    success: true,
    session_id: 'sess_x',
    turn_seqs: [1],
    deleted: [],
    restored: [],
    skipped_unchanged: [],
    dropped_proposals: [],
    unconfirmed: [],
    blocked: [],
    projection_refresh_failed: [],
    voided_turns: [],
    later_turns: [],
    note: '',
    ...over,
  }
}

describe('要不要出现这张卡', () => {
  test('只有真正写过稿的工具算数', () => {
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'write_file' }])), true)
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'create_chapter' }])), true)
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'read_file' }])), false)
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'search_memory' }])), false)
  })

  test('那一格失败了不算：什么都没写进盘', () => {
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'write_file', state: 'error' }])), false)
    // 还在跑的一格也不能算：这一轮没结束，"任务完成时的状态"还不存在
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'edit_file', state: 'running' }])), false)
  })

  test('工具名区分大小写，也不认没写出来的别名', () => {
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'Write_File' }])), false)
    assert.equal(turnMayTouchDrafts(turnWith([{ name: 'delete_chapter' }])), false)
  })
})

describe('每章那一行怎么说', () => {
  test('本轮新建的章说"删除整章"，不说"退回某一版"', () => {
    // 反例：写成"退回 v1"会让作者以为稿子还在、只是旧一点，而实际是整个删掉
    const line = chapterActionLine(impact({ action: 'delete', landing_version: null }))
    assert.match(line, /本轮新建/)
    assert.match(line, /删除整章/)
    assert.doesNotMatch(line, /退回到 v/)
  })

  test('退回去的那一版是"动手之前"，措辞必须带上这个限定', () => {
    const line = chapterActionLine(impact({ landing_version: 3 }))
    assert.match(line, /退回到 v3/)
    assert.match(line, /动手之前/)
  })

  test('已经在落点上就明说不重复写（幂等判据在界面上的样子）', () => {
    assert.match(
      chapterActionLine(impact({ already_at_landing: true })),
      /已经在这一版上了/
    )
  })

  test('落点快照丢了要说退不了，不能挑另一版冒充', () => {
    assert.match(
      chapterActionLine(impact({ landing_readable: false })),
      /落点快照已丢失，退不了/
    )
  })

  // ⚠️ 这一条钉的是 `lib/taskChanges.ts` **今天**的措辞（任务级撤回那一格）。
  // 章侧账本的语义已经翻面（改动当场落盘），而那一格的「磁盘未动 / N 处待审改动」
  // 要连着任务级撤回的形状一起翻，登记在该模块的缺口里，不在这一轮动它。
  test('只留下未处置账目、读不出落点的章仍声明"磁盘未动"', () => {
    const line = chapterActionLine(
      impact({ action: 'pending_only', landing_version: null, pending_proposals: ['p1', 'p2'] })
    )
    assert.match(line, /磁盘未动/)
    assert.match(line, /2 处待审改动/)
  })
})

describe('交叠保护的话', () => {
  test('作者自己的手改必须点名到版本号', () => {
    const warnings = chapterWarningLines(impact({ unowned_after_landing: [4, 5] }))
    assert.equal(warnings.length, 1)
    assert.match(warnings[0], /无法归属的改动/)
    assert.match(warnings[0], /v4、v5/)
  })

  test('叠着另一次任务时说的是另一次任务，不是"手改"', () => {
    const warnings = chapterWarningLines(impact({ foreign_after_landing: [6] }))
    assert.equal(warnings.length, 1)
    assert.match(warnings[0], /另一次任务/)
  })

  test('什么都没叠就不该有任何警告', () => {
    assert.deepEqual(chapterWarningLines(impact()), [])
  })
})

describe('确认弹窗的正文', () => {
  test('逐章列出，且把需要确认的那几章单列出来', () => {
    const text = planText(
      report([
        impact({ order: 1, landing_version: 3 }),
        impact({ order: 2, action: 'delete', landing_version: null, unowned_after_landing: [7] }),
        impact({ action: 'none' }),
      ])
    )
    assert.match(text, /一共触及 2 章/)
    assert.match(text, /第2章/)
    assert.match(text, /需要先确认/)
    assert.ok(!text.includes('无影响'), 'action=none 的章不该出现在计划里')
  })

  test('定稿版只补充说明，不混进警告里', () => {
    const text = planText(report([impact({ pinned_after_landing: [4] })]))
    assert.match(text, /定过稿/)
    assert.ok(!text.includes('需要先确认'))
  })

  test('needs_confirmation 直接跟着后端的判据走，前端不再算一遍', () => {
    assert.equal(planNeedsConfirmation(report([impact({ needs_confirmation: true })])), true)
    assert.equal(planNeedsConfirmation(report([impact()])), false)
  })

  test('🔴 确认弹窗必须事前就说"这段对话会作废"，不能撤完才告诉作者', () => {
    // 三层里这一层最隐蔽：稿子能从版本历史捞回来，模型忘掉的东西捞不回来。
    // 事前不写清，等于把一次不可补救的动作藏进一个写着"撤回"的按钮里。
    const text = planText(report([impact()], { turn_seqs: [7] }))
    assert.match(text, /第 7 轮/)
    assert.match(text, /上下文里作废/)
    assert.match(text, /一字不动|还在/, '要同时说清聊天记录本身没被删')
  })
})

describe('作废对话这一层怎么说', () => {
  test('🔴 既不能说成"记录已删除"，也不能说成"AI 还记得"', () => {
    const text = voidText(outcome({ voided_turns: [2] }))
    assert.match(text, /第 2 轮/)
    assert.match(text, /作废/)
    // 作者最怕的两件误解，一句里都得压住
    assert.match(text, /记录还在/, '不说"记录还在"，作者会以为聊天记录被删了')
    assert.match(text, /不再记得/, '不说"不再记得"，作者会以为 AI 还照着旧稿推理')
    assert.doesNotMatch(text, /删除|清除/, '这一层一个字都没删，不许用那个词')
  })

  test('稿子退了却什么都没作废 ⇒ 必须说出来，不能沉默', () => {
    // 反例：作者以为"撤回=AI 忘了"，下一轮说"照刚才那个思路"，AI 却全记得
    const text = voidText(outcome({ restored: [{} as never] }))
    assert.ok(text, '这一层什么都没做也要说一句')
    assert.match(text, /没有作废/)
    assert.match(text, /仍然记得/)
  })

  test('更晚的轮次建立在被退的稿子上：只报，不擅自一并作废', () => {
    const text = voidText(outcome({ voided_turns: [2], later_turns: [3, 4] }))
    assert.match(text, /第 3、4 轮/)
    assert.match(text, /没有一并作废/)
    assert.match(text, /整体撤回/, '要告诉作者去哪儿能做那件事')
    // 绝不能在没点过的情况下把 3、4 也说成"已作废"
    assert.doesNotMatch(text.split('\n')[0], /3、4/)
  })

  test('什么都没退也没作废 ⇒ 一句话都不说', () => {
    // 一次被交叠完全挡住的撤回，不该再多弹一条"关于这段对话"的空toast
    assert.equal(voidText(outcome({ unconfirmed: ['chapter_00001'], note: '有章未退' })), '')
  })
})

describe('撤回结果怎么说', () => {
  test('全退干净是一句成功话，没有 note 也没有补充', () => {
    const text = outcomeText(outcome({ deleted: ['chapter_00004'], restored: [{} as never] }))
    assert.match(text, /^已撤回/)
    assert.equal(outcomeIncomplete(outcome({ deleted: ['x'] })), false)
  })

  test('🔴 note 非空就绝不能出现"已撤回："这种完整的成功话', () => {
    // 判据 6 要防的那件事：退不掉却回报成功
    const partial = outcome({ restored: [{} as never], note: '1 章无法归属，未退' })
    assert.match(outcomeText(partial), /^部分撤回/)
    assert.match(outcomeText(partial), /1 章无法归属，未退/)
    assert.equal(outcomeIncomplete(partial), true)

    const nothing = outcome({ unconfirmed: ['chapter_00001'], note: '有章未退' })
    assert.match(outcomeText(nothing), /没有退回任何一章/)
    assert.ok(!outcomeText(nothing).includes('已撤回'))
  })

  test('连点第二次什么都没做，也不谎报成"已撤回"', () => {
    const again = outcome({ skipped_unchanged: ['chapter_00001'] })
    assert.match(outcomeText(again), /本来就在落点上/)
    assert.equal(outcomeIncomplete(again), false)
  })

  test('索引没跟上算没退干净：账本暂时缺这一章必须说', () => {
    const r = outcome({ restored: [{} as never], projection_refresh_failed: ['chapter_00001'] })
    assert.equal(outcomeIncomplete(r), true)
  })
})

// ==================== 变更流视图（§6.8：查看"改了什么"） ====================

function change(over: Partial<ChapterChange> = {}): ChapterChange {
  return {
    chapter_no: 1,
    chapter_id: 'chapter_00001',
    title: '雨夜',
    order: 1,
    kind: 'modified',
    diff: '@@ -1 +1 @@\n-作者原来的开头\n+AI 写的开头',
    stats: { added: 1, removed: 1 },
    content: '',
    base_version: 3,
    reason: '',
    overwritten_after: [],
    pending_count: 0,
    ...over,
  }
}

describe('flowRowLine：不点开时那一行说的必须是要么真要么诚实', () => {
  test('有净改动：报增删行数', () => {
    assert.equal(flowRowLine(change()), '+1 −1 行')
  })

  test('空 diff 分两种事实，不许都画成"无改动"', () => {
    assert.match(flowRowLine(change({ diff: '', reason: 'unchanged' })), /没有净改动/)
    assert.match(
      flowRowLine(change({ diff: '', reason: 'baseline_missing' })),
      /已被淘汰，无从比较/,
    )
  })

  test('新建整章不叫"diff"：没有动手之前就不许造基线', () => {
    const created = change({ kind: 'new_chapter', diff: '', content: '全新的一章。\n\n正文。', stats: { added: 2, removed: 0 } })
    assert.equal(flowRowLine(created), '整章新建 · 2 行')
  })

  test('只压待审：指向行内已有的对比，不渲染第二遍', () => {
    const pending = change({ kind: 'pending', diff: '', pending_count: 2 })
    assert.match(flowRowLine(pending), /2 处待审 · 磁盘未动，逐段对比在正文里/)
    assert.equal(flowRowExpandable(pending), false, '行内已经有的东西这里不许再给一个展开')
  })
})

describe('flowRowExpandable：没有内容的行不许挂 affordance', () => {
  test('点了开不出东西比没有按钮更糟', () => {
    assert.equal(flowRowExpandable(change()), true)
    assert.equal(flowRowExpandable(change({ diff: '', reason: 'baseline_missing' })), false)
    assert.equal(flowRowExpandable(change({ diff: '', reason: 'unchanged' })), false)
    assert.equal(flowRowExpandable(change({ kind: 'new_chapter', diff: '', content: '  ' })), false)
  })
})

describe('flowMixedNote：混着作者自己的字必须摊开说', () => {
  test('落点之后有别的写入 ⇒ 说；没有 ⇒ 一个字都不加', () => {
    assert.match(flowMixedNote(change({ overwritten_after: [4, 6] })), /v4、v6/)
    assert.match(flowMixedNote(change({ overwritten_after: [4] })), /把它们也算进来了/)
    assert.equal(flowMixedNote(change()), '')
  })
})

describe('flowSummary：三种事实各数各的', () => {
  test('混排时各自计数，不合并成含糊的"改动 N 处"', () => {
    const summary = flowSummary([
      change(),
      change({ chapter_no: 2, kind: 'new_chapter', diff: '', content: '新章' }),
      change({ chapter_no: 3, kind: 'pending', diff: '', pending_count: 1 }),
    ])
    assert.equal(summary, '这次任务：改掉 1 章、新建 1 章、1 章只压着待审。')
  })

  test('空视图说"没有触及稿件"，不说"改动 0 处"', () => {
    assert.match(flowSummary([]), /没有触及稿件/)
  })
})
