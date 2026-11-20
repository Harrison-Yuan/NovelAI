/**
 * `conflictFields.ts` 的化身测试 + 那一族的产地封条 —— `npm run test:lib`
 *
 * 起点是矛盾面板要开「新建」与「编辑」两扇门。开门之前先还一笔旧账：
 * `getTypeLabel` / `getStatusLabel` / 状态色在**面板与详情各有一份表**，而且两份已经不一样
 * （`person_vs_person` 在行上叫「人与人的矛盾」，进详情叫「人与人」）——
 * 同一条矛盾在两块屏幕上叫两个名字。这一族把表与措辞收进 `lib/conflictFields.ts` 一处，
 * 于是"改了取值表"只需要改一个地方，也只需要一条判据看着它。
 *
 * 后端那一侧的对账（这两份表与 `ConflictType` / `ConflictStatus` /
 * `ConflictCreateRequest` / `ConflictUpdateRequest` 逐字同一份）住在 Python 那边：
 * `backend/tests/test_frontend_bible_routes.py` 那一族（它读前端源码，反过来不成立）。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  CONFLICT_CREATE_FIELDS,
  CONFLICT_EDITABLE_FIELDS,
  CONFLICT_READ_ONLY_HINT,
  CONFLICT_STATUS_FILTERS,
  CONFLICT_STATUS_OPTIONS,
  CONFLICT_TYPE_OPTIONS,
  INTENSITY_MAX,
  INTENSITY_MIN,
  canSubmitConflictDraft,
  choiceOf,
  conflictStatusLabel,
  conflictStatusColor,
  conflictTypeLabel,
  emptyConflictDraft,
} from './conflictFields.ts'
import type { CreateConflictRequest } from '@/types/conflict.types'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（与 `conflictDelete.test.ts` 同一把尺子：认动作，不认文本提及） */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

const PANEL = codeOnly(sourceOf('../components/conflict/ConflictPanel.tsx'))
const DETAIL = codeOnly(sourceOf('../components/conflict/ConflictDetail.tsx'))
const FORM = codeOnly(sourceOf('../components/conflict/ConflictCreateForm.tsx'))
const FORESHADOW = codeOnly(sourceOf('../components/foreshadowing/ForeshadowingEditor.tsx'))

describe('取值表：一份表、一句话', () => {
  test('六个类型与五个状态都认得，且每个都有一句人话', () => {
    // 张数钉死：跨仓判据（`backend/tests/test_frontend_bible_routes.py::test_the_conflict_type_and_status_tables_are_the_backend_enums`）
    // 管"是否与后端那两个枚举个数相同"，这一条管"抽取器有没有读到东西"——
    // 后端加第三个状态而这里没跟着动时，红的是那一条，不是这一条。
    assert.equal(CONFLICT_TYPE_OPTIONS.length, 6)
    assert.equal(CONFLICT_STATUS_OPTIONS.length, 5)
    for (const option of [...CONFLICT_TYPE_OPTIONS, ...CONFLICT_STATUS_OPTIONS]) {
      assert.ok(option.value, '取值不许是空串')
      assert.ok(option.label.trim().length > 0, `${option.value} 没有对作者说的话`)
      assert.equal(conflictTypeLabel(option.value) === option.label ||
        conflictStatusLabel(option.value) === option.label, true)
    }
  })

  test('认不出来的取值原样念出来，不藏也不猜', () => {
    // 盘上躺着 agent 或旧版本写的陌生取值时，留一个空标签比留一个错标签更难查
    assert.equal(conflictTypeLabel('person_vs_dragon'), 'person_vs_dragon')
    assert.equal(conflictStatusLabel('retired'), 'retired')
    assert.equal(conflictStatusColor('retired'), conflictStatusColor('planning'))
  })

  test('`<select>` 交回来的串只认表里那一个，认不出来就是 null', () => {
    assert.equal(choiceOf(CONFLICT_TYPE_OPTIONS, 'internal'), 'internal')
    // 直接 `as ConflictType` 是让浏览器给什么都当真：那条脏值能一路落到盘上
    assert.equal(choiceOf(CONFLICT_TYPE_OPTIONS, 'person_vs_everyone'), null)
    assert.equal(choiceOf(CONFLICT_STATUS_OPTIONS, ''), null)
  })

  test('顶部那排筛选是「全部」+ 全部状态，不是又一份表', () => {
    assert.deepEqual(
      CONFLICT_STATUS_FILTERS.map((t) => t.value),
      ['', ...CONFLICT_STATUS_OPTIONS.map((o) => o.value)]
    )
    assert.equal(CONFLICT_STATUS_FILTERS[0].label, '全部')
  })

  test('强度的那一段界与后端 `ge=1, le=10` 同一份', () => {
    assert.equal(INTENSITY_MIN, 1)
    assert.equal(INTENSITY_MAX, 10)
    assert.equal(emptyConflictDraft().intensity, 5, '默认强度后端也是 5，两边不许各定一个')
  })
})

describe('开着的格子：五格能改、四格能建、两格只能看', () => {
  test('编辑那五格与新建那四格是两份不同的清单', () => {
    assert.deepEqual(
      [...CONFLICT_EDITABLE_FIELDS].sort(),
      ['description', 'intensity', 'name', 'status', 'type']
    )
    assert.deepEqual(
      [...CONFLICT_CREATE_FIELDS].sort(),
      ['description', 'intensity', 'name', 'type'],
      '新建不许摆「状态」：那条由后端定 planning，摆出来就是让作者填一格系统不吃东西'
    )
  })

  test('新建表单初值的键恰好是那四格', () => {
    const keys = Object.keys(emptyConflictDraft()).sort()
    assert.deepEqual(keys, [...CONFLICT_CREATE_FIELDS].map(String).sort())
  })

  test('名字空着不能提交（后端 `_author_name` 也会拒，界面上先拦一次）', () => {
    const draft: CreateConflictRequest = { ...emptyConflictDraft(), name: '   ' }
    assert.equal(canSubmitConflictDraft(draft), false)
    assert.equal(canSubmitConflictDraft({ ...draft, name: '核证权之争' }), true)
  })

  test('门外那两格在详情里怎么说自己', () => {
    assert.match(CONFLICT_READ_ONLY_HINT, /只能看/)
    assert.match(CONFLICT_READ_ONLY_HINT, /agent/)
  })
})

describe('封条：这两个家不许再长出第二份', () => {
  test('面板与详情都不再自带取值表（以前各有一份，而且两份不一样）', () => {
    for (const [name, src] of [['面板', PANEL], ['详情', DETAIL], ['新建', FORM]] as const) {
      assert.doesNotMatch(src, /internal:\s*['"]/, `${name}里还有一份类型表`)
      assert.doesNotMatch(src, /planning:\s*['"]/, `${name}里还有一份状态表`)
      assert.doesNotMatch(src, /function getTypeLabel|const getTypeLabel/, `${name}自己拼类型标签`)
      assert.doesNotMatch(src, /function getStatusLabel|const getStatusLabel/, `${name}自己拼状态标签`)
      assert.match(src, /from '@\/lib\/conflictFields'/, `${name}没引产地`)
    }
  })

  test('详情开的就是那五格：三条能打字的一打字一失焦就落，两条下拉一选就落', () => {
    // 分工照界面自己：`name` / `description` / `intensity` 是作者一段一段改的 ⇒ 防抖 + 失焦两下都有；
    // `type` / `status` 是 `<select>`，没有"打字"这回事，只有选中那一下 ⇒ 只要求 `commit`。
    // 判据写成"五格都要有 type(" 就是让判据去要一个界面上不可能发生的动作。
    for (const field of ['name', 'description', 'intensity']) {
      assert.match(DETAIL, new RegExp(`type\\('${field}'`), `详情里「${field}」不能打字`)
      assert.match(DETAIL, new RegExp(`commit\\('${field}'`), `详情里「${field}」不落盘`)
    }
    for (const field of ['type', 'status']) {
      assert.match(DETAIL, new RegExp(`commit\\('${field}'`), `详情里「${field}」那条下拉选了不落盘`)
    }
  })

  test('详情没给门外那两格摆输入框（后端没有它们的写入口）', () => {
    assert.doesNotMatch(DETAIL, /type\('participants'|commit\('participants'/)
    assert.doesNotMatch(DETAIL, /type\('timeline'|commit\('timeline'/)
    assert.match(DETAIL, /CONFLICT_READ_ONLY_HINT/, '只读的两格连一句交代都没有')
    // 面板那条 PUT 也只许带五格内的键
    assert.match(PANEL, /updates: UpdateConflictRequest/, '面板送出去的形状不该是任意 dict')
  })

  test('新建那扇门真的接上了（右上角「新建」→ 表单 → 一次 POST）', () => {
    assert.match(PANEL, /<ConflictCreateForm/, '面板没把表单挂上去')
    assert.match(PANEL, /setCreating\(true\)/, '「新建」按钮没接上动作')
    assert.match(PANEL, /import \{ createConflict, getConflicts, updateConflict \} from '@\/api\/conflict\.api'/,
      '面板引的写口不是那两条')
    assert.match(FORM, /onCreate\(\{ \.\.\.draft, name: draft\.name\.trim\(\) \}\)/,
      '表单送出去之前不剪名字 = 盘上会躺着带空格的名字，而它是候选合并键')
  })

  test('表单摆的格子恰好是那四格：多一格少一格都当场红', () => {
    // 多一格 = 作者填了一格后端不吃（`ConflictCreateRequest` 里没有那个键）；
    // 少一格 = 后端必填的那格没人填。两边的清单由 `emptyConflictDraft()` 与这条判据一起看着。
    const sent = [...FORM.matchAll(/setDraft\(\{ \.\.\.draft, (\w+):/g)].map((m) => m[1]).sort()
    assert.deepEqual(sent, [...CONFLICT_CREATE_FIELDS].map(String).sort())
  })
})

describe('封条：落盘手势只有一处实现', () => {
  test('两个编辑器都从 `lib/useFieldAutosave` 拿那套防抖，自己不写计时器', () => {
    for (const [name, src] of [['矛盾详情', DETAIL], ['伏笔编辑器', FORESHADOW]] as const) {
      assert.match(src, /from '@\/lib\/useFieldAutosave'/, `${name}没引那一处`)
      assert.doesNotMatch(src, /debounceTimers/, `${name}还自己养一份计时器`)
      assert.doesNotMatch(src, /setTimeout\(\(\) => save/, `${name}自己排了一次延后保存`)
    }
  })

  test('那句「保存中/已保存」也不在组件里现拼', () => {
    for (const src of [DETAIL, FORESHADOW]) {
      assert.match(src, /autosaveStatusLabel\(status/, '没有把那句话交给产地')
      assert.doesNotMatch(src, /'保存中\.\.\.'/, '组件里自己拼了一句')
      assert.doesNotMatch(src, /'已保存'/, '组件里自己拼了一句')
    }
  })

  test('失败不假装存好了：本地合并只在 await 之后做', () => {
    // 面板那两行 `setConflicts` / `setSelectedConflict` 必须排在 `await updateConflict` 后面，
    // 否则一次被拦下的保存会在屏幕上留下"已经存好了"的样子（与后端 G 组同一族病）
    const at = PANEL.indexOf('await updateConflict(')
    assert.ok(at > 0, '面板没有那条保存通路')
    assert.ok(PANEL.indexOf('setConflicts((prev) => prev.map', at) > at)
    assert.ok(PANEL.indexOf('setSelectedConflict((cur)', at) > at)
  })

  test('回执那格采纳态只能从后端拿（手改即表态是后端的一次动作）', () => {
    assert.match(PANEL, /fresh\.adoption/, '面板没接住后端翻掉的那一格')
    // 详情只把那一格摆出来（`AdoptionStateLine` / `AdoptionFlipButton` 接的那个 prop），
    // 自己**不许判**：pending / approved / null 三态的判据本体在后端 `models.is_adopted`
    // 与前端 `lib/entryAdoption.ts`，判第三遍就是三个家。
    assert.doesNotMatch(DETAIL, /===\s*['"]pending['"]|adoption:\s*['"]/, '详情里自己判了一次采纳态')
  })
})
