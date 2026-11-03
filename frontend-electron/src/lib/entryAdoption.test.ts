/**
 * `entryAdoption.ts` 的化身测试 —— `npm run test:lib`
 *
 * 这一族判据管的是"作者认不认这一条"，界面上兑现为一枚徽标、一枚按钮、一句话。
 * 所以这里钉的全是"说错一次会怎样"那几种形状：
 * · 把 `undefined`（这条读路没交出这一格）当成 `null`（没记过）→ 界面上说"没记过"，
 *   而作者按下"退回待批"就把一条本来 agent 读得到的条目收走了；
 * · 把 `null` 判成待批 → 他一开面板历史条目全背着标记，等于我们替他声明了"我还没同意"；
 * · 措辞借用候选区那个「已收录」→ 两个正交的东西共用一个词，下一次没人分得清（作者定过：
 *   「前端角色和后端角色应该统一，不要有歧义」）；
 * · 面板里自己写一遍 `=== 'pending'` → 判据就有了第二个家，加一档说法时迟早有一处漏。
 *
 * 后端那条通路（五格各自的读路真交出这一格）不靠这里的文本封条证明，
 * 它住在 `backend/tests/test_frontend_bible_routes.py` —— 那边跑真路由，这边只管说人话。
 * 该仓没有 React 渲染夹具（只有 node --test），所以"按钮在不在、字段长在哪一行"
 * 用读源码的封条钉，与 `approveLandPending.test.ts` / `rightPanel.test.ts` 同一个理由。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  GRID_LABEL,
  adoptionAction,
  adoptionActionLabel,
  adoptionBadge,
  adoptionBlocked,
  adoptionDoneMessage,
  adoptionNext,
  adoptionNotice,
  adoptionStateSentence,
  isPendingAdoption,
  type BibleGrid,
  type EntryAdoption,
} from './entryAdoption.ts'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（认动作不认文本提及：把调用删掉、注释留着，"必须存在"那几条就该红） */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

const LIB_SRC = codeOnly(sourceOf('./entryAdoption.ts'))
const MARK = codeOnly(sourceOf('../components/bible/AdoptionMark.tsx'))
const API = codeOnly(sourceOf('../api/bible-adoption.api.ts'))
const CANDIDATE_API = codeOnly(sourceOf('../api/bible-candidate.api.ts'))

/** 面板与详情：`[显示名, 源码, 后端那一格的键名]` —— 键名逐字对 `assets.ASSET_MODULES` */
const SURFACES: Array<[string, string, BibleGrid]> = [
  ['角色列表', codeOnly(sourceOf('../components/character/CharacterPanel.tsx')), 'characters'],
  ['角色详情', codeOnly(sourceOf('../components/character/CharacterEditPanel.tsx')), 'characters'],
  ['矛盾列表', codeOnly(sourceOf('../components/conflict/ConflictPanel.tsx')), 'conflicts'],
  ['矛盾详情', codeOnly(sourceOf('../components/conflict/ConflictDetail.tsx')), 'conflicts'],
  ['伏笔列表', codeOnly(sourceOf('../components/foreshadowing/ForeshadowingPanel.tsx')), 'foreshadowing'],
  ['伏笔详情', codeOnly(sourceOf('../components/foreshadowing/ForeshadowingEditor.tsx')), 'foreshadowing'],
  ['设定列表', codeOnly(sourceOf('../components/setting/SettingPanel.tsx')), 'worldbuilding'],
  ['设定详情', codeOnly(sourceOf('../components/setting/SettingEditPanel.tsx')), 'worldbuilding'],
  // 第 29 格结掉的那一枚：2026-11-03 长在画布的节点卡里，同日组件化那一口把它**搬到插槽实现**
  // （`canvas/` 那目录现在不许认识采纳态 —— 它一认识，这块画布就还是本项目专属的）。
  // 零件换地方了，同一族判据跟着换：五格里若有一格漏接，作者那一格就还是"看得见点不动"。
  ['大纲画布', codeOnly(sourceOf('../components/outline/OutlineCanvasAdoption.tsx')), 'outline'],
]

const STATES: EntryAdoption[] = ['pending', 'approved', null, undefined]

describe('三态各是一件事，不许折叠', () => {
  test('只有 pending 算待批', () => {
    assert.equal(isPendingAdoption('pending'), true)
    assert.equal(isPendingAdoption('approved'), false)
    assert.equal(isPendingAdoption(null), false, '没记过的历史条目不该被判成待批')
    assert.equal(isPendingAdoption(undefined), false)
  })

  test('徽标只给待批画，其余什么都不画', () => {
    assert.equal(adoptionBadge('pending'), '待批')
    for (const state of ['approved', null, undefined] as EntryAdoption[]) {
      assert.equal(adoptionBadge(state), null, `state=${String(state)}：有标记就该是异常`)
    }
  })

  test('undefined 不是 null：读不到那一格要单独 disable', () => {
    assert.equal(adoptionBlocked(undefined), true)
    for (const state of ['pending', 'approved', null] as EntryAdoption[]) {
      assert.equal(adoptionBlocked(state), false, `state=${String(state)} 是能按的`)
    }
  })

  test('点一下送出的值：待批的去采纳，已采纳与没记过的退回待批', () => {
    assert.equal(adoptionNext('pending'), 'approved')
    assert.equal(adoptionNext('approved'), 'pending')
    assert.equal(adoptionNext(null), 'pending', '没记过的那一条也允许作者显式收起来')
    assert.deepEqual(
      { approve: adoptionAction('pending'), revert: adoptionAction('approved') },
      { approve: 'approve', revert: 'revert' }
    )
  })

  test('四个读数说四句话，一句都不重样', () => {
    const said = STATES.map((s) => adoptionStateSentence(s))
    assert.equal(new Set(said).size, 4, `读数撞了：${said}`)
    for (const s of said) assert.ok(s.length > 3, '那句话空得等于没说')
    assert.match(adoptionStateSentence(null), /没记过/)
    assert.match(adoptionStateSentence('approved'), /已采纳/)
    assert.match(adoptionStateSentence('pending'), /待批/)
    assert.match(adoptionStateSentence(undefined), /读不到/)
  })

  test('按钮名字与状态一致，且读不到时说的是"读不到状态"', () => {
    assert.equal(adoptionActionLabel('pending'), '采纳')
    assert.equal(adoptionActionLabel('approved'), '退回待批')
    assert.equal(adoptionActionLabel(null), '退回待批')
    assert.equal(adoptionActionLabel(undefined), '读不到状态')
  })
})

describe('悬停那句要说清后果，而且只点界面上真有的东西', () => {
  test('待批的那一条：采纳之后 agent 读得到', () => {
    assert.match(adoptionNotice('pending', 'characters'), /agent/)
    assert.match(adoptionNotice('pending', 'characters'), /读不到/)
    assert.match(adoptionNotice('approved', 'conflicts'), /读不到/)
  })

  test('没记过那一条：先说清它本来读得到，退回是往里收', () => {
    const text = adoptionNotice(null, 'worldbuilding')
    assert.match(text, /本来就读得到/)
    assert.match(text, /退回/)
  })

  test('读不到那一格：不许给一个能按的假希望', () => {
    assert.match(adoptionNotice(undefined, 'foreshadowing'), /读不到/)
    assert.match(adoptionNotice(undefined, 'foreshadowing'), /别按|不要点|刷新/)
  })

  test('措辞里出现过的控件名只有「采纳」与「退回待批」', () => {
    // 本仓立过这条判据：不许在提示文字里造一个界面上不存在的按钮名
    for (const state of STATES) {
      for (const grid of Object.keys(GRID_LABEL) as BibleGrid[]) {
        assert.doesNotMatch(
          adoptionNotice(state, grid) + adoptionActionLabel(state),
          /「(通过|批准|接受|收录|标记为已读)」/,
          `造了一个界面上没有的按钮名（state=${String(state)} grid=${grid}）`
        )
      }
    }
  })

  test('不许借候选区那个「已收录」：那是另一条轴', () => {
    const all = [
      ...STATES.map((s) => adoptionStateSentence(s)),
      ...STATES.flatMap((s) => (Object.keys(GRID_LABEL) as BibleGrid[]).map((g) => adoptionNotice(s, g))),
      ...STATES.map((s) => adoptionActionLabel(s)),
      adoptionDoneMessage('approved', 'characters'),
      adoptionDoneMessage('pending', 'conflicts'),
    ].join('\n')
    assert.doesNotMatch(all, /已收录/, '「已收录」是候选区说"圣经里已有同名条目"的那个词')
    assert.doesNotMatch(all, /候选/, '这条线管的是已落盘的条目，不是候选')
  })

  test('点完 toast 那两句：说得不同，且都带上后果', () => {
    const approved = adoptionDoneMessage('approved', 'characters')
    const pending = adoptionDoneMessage('pending', 'conflicts')
    assert.notEqual(approved, pending)
    assert.match(approved, /进入 agent 可读范围/)
    assert.match(pending, /agent 读不到/)
    assert.match(approved, new RegExp(GRID_LABEL.characters), 'toast 要说这是哪一格')
    assert.match(pending, new RegExp(GRID_LABEL.conflicts))
  })
})

describe('格名：四个面板说的是后端认的那四个键', () => {
  test('类型 `BibleGrid` 那几个字面量与 `GRID_LABEL` 是同一张清单', () => {
    // 变异 m-p4 实测出来的洞：把 union 里的 `foreshadowing` 拼成 `foreshadows` 时，
    // 只断 `Object.keys(GRID_LABEL)` 的那条照绿（表里的键名没动），而后端两条当场红——
    // 一侧有尺子一侧没有，就是跨仓那条边最容易漏的形状。
    const union = /export type BibleGrid\s*=\s*([^\n]+)/.exec(LIB_SRC)
    assert.ok(union, '没读到 `BibleGrid` 那一行——选择器失效了，这条封条就是摆设')
    const keys = (union[1].match(/'([^']+)'/g) || []).map((s) => s.slice(1, -1))
    assert.deepEqual([...new Set(keys)].sort(), Object.keys(GRID_LABEL).sort(),
      'union 与那张中文名表不是一张清单')
  })

  test('GRID_LABEL 的键逐字是 ASSET_MODULES 那五格（2026-11-03 起含 outline）', () => {
    // 这一条原来是 `- {"outline"}` 的形状：四格，大纲刻意不在。作者要画布那一口把
    // 大纲的「看得见待批」变成「点得动」，于是这份名单跟着后端那五格齐了。
    // 反向的一半由后端钉：test_frontend_bible_routes.py::test_the_sealed_grids_are_exactly_the_five_the_panel_offers
    assert.deepEqual(Object.keys(GRID_LABEL).sort(), [
      'characters',
      'conflicts',
      'foreshadowing',
      'outline',
      'worldbuilding',
    ])
    assert.equal(GRID_LABEL.characters, '角色')
    assert.equal(GRID_LABEL.worldbuilding, '设定', '设定面板背后那一格在 API 里叫 worldbuilding')
    assert.equal(GRID_LABEL.outline, '大纲', '这一格的名字只住后端 ASSET_LABELS，界面不许再拼一个')
  })

  test('对作者说话一律用中文名，不许把 API 键名漏到界面上', () => {
    const visible = [
      ...Object.values(GRID_LABEL),
      ...STATES.flatMap((s) => (Object.keys(GRID_LABEL) as BibleGrid[]).map((g) => adoptionNotice(s, g))),
      ...STATES.map((s) => adoptionStateSentence(s)),
      adoptionDoneMessage('approved', 'characters'),
    ].join('\n')
    for (const key of Object.keys(GRID_LABEL)) {
      assert.doesNotMatch(visible, new RegExp(`\\b${key}\\b`), `界面上漏了 API 键名 ${key}`)
    }
  })
})

describe('封条：八个面真的接上了，判据没有第二个家', () => {
  test('四张列表行画徽标、四份详情画按钮与状态句', () => {
    for (const [name, src, grid] of SURFACES) {
      const isList = name.includes('列表')
      const wanted = isList ? '<AdoptionRowMark' : '<AdoptionFlipButton'
      assert.match(src, new RegExp(wanted), `${name} 里没有 ${wanted}：那一面没接上`)
      assert.match(src, new RegExp(`grid="${grid}"`), `${name} 的格名不是 ${grid}`)
      if (!isList) {
        assert.match(src, /<AdoptionStateLine/, `${name} 详情少了那句状态`)
      }
    }
  })

  test('列表打完标要回写本地那一条（不是只 toast 一下就完）', () => {
    for (const [name, src] of SURFACES) {
      // ⚠️ 认的是**回写挂在成功回调上**，不是"文件里有个 `applyAdoption(` 调用"：
      // 变异验真抓到过 —— 把 `onFlipped={(next) => applyAdoption(next)}` 换成
      // `onFlipped={() => {}}` + `onClick={() => applyAdoption('approved')}`，
      // 旧那条正则照样绿，而语义已经翻成"点下去就先算已采纳"（门还没开就宣布开了）。
      assert.match(
        src,
        /onFlipped=\{[^}]*applyAdoption|onFlipped=\{onAdoptionFlipped\}/,
        `${name} 的回写没挂在翻牌成功那一下：要么根本没回写，要么在本地下得太早`
      )
    }
  })

  test('四格各自的类型都带上这一格（少一处就是那一面永远看不见标记）', () => {
    const carriers: Array<[string, string]> = [
      ['角色面板', SURFACES[0][1]],
      ['矛盾类型', codeOnly(sourceOf('../types/conflict.types.ts'))],
      ['伏笔面板', SURFACES[4][1]],
      ['设定面板', SURFACES[6][1]],
      ['设定详情', SURFACES[7][1]],
      ['角色 API', codeOnly(sourceOf('../api/character.api.ts'))],
      ['伏笔 API', codeOnly(sourceOf('../api/world-bible.api.ts'))],
    ]
    for (const [name, src] of carriers) {
      assert.match(src, /adoption\?:\s*EntryAdoption/, `${name} 的类型里没有 adoption 那一格`)
    }
  })

  test('判 pending 只有一个家：组件里不许自己写 === "pending"', () => {
    const forbidden: Array<[string, string]> = [
      ['AdoptionMark.tsx', MARK],
      ...SURFACES.map(([name, src]) => [name, src] as [string, string]),
    ]
    for (const [name, src] of forbidden) {
      assert.doesNotMatch(src, /=== ['"]pending['"]/, `${name} 里自己判了一遍 pending`)
    }
  })

  test('措辞与判据不许在组件里重述一遍', () => {
    for (const [name, src] of SURFACES) {
      assert.doesNotMatch(src, /早于采纳标记|进入 agent 可读范围/, `${name} 里重述了一遍那句话`)
    }
  })
})

describe('封条：写侧只有那一扇门', () => {
  test('路径逐字是 /api/bible/entry/adoption，且全仓只有这一处构造点', () => {
    const hits = API.match(/['"`]\/api\/bible\/entry\/adoption['"`]/g) || []
    assert.equal(hits.length, 1, `构造点有 ${hits.length} 个：早晚只在一处加上参数`)
    for (const [, src] of SURFACES) {
      assert.doesNotMatch(src, /\/api\/bible\/entry/, '组件里不该自己拼这条 URL，要走 api 层')
    }
  })

  test('请求体三个字段逐字对后端 AdoptionRequest', () => {
    const body = /apiClient\.post\(\s*['"`]\/api\/bible\/entry\/adoption['"`]\s*,\s*\{([\s\S]*?)\}/.exec(API)
    assert.ok(body, '没读到请求体那一处 —— 选择器失效了，这条封条就是摆设')
    for (const key of ['module', 'entry_id', 'adoption']) {
      assert.match(body[1], new RegExp(`\\b${key}\\b`), `请求体少了 ${key}`)
    }
  })

  test('回执要对不上就不改本地状态（不假定"我送什么回来什么"）', () => {
    assert.match(API, /data\.entry_id !== entryId/)
    assert.match(API, /data\.adoption !== adoption/)
    assert.match(API, /throw new Error/)
  })

  test('失败只 console，不再叠一句 toast：拦截器已经把后端原文说出去了', () => {
    assert.doesNotMatch(MARK, /toast\.error/, '组件里再 toast 一次，作者会同时看到两句')
    assert.match(MARK, /console\.error\('打标失败/)
  })

  test('连点两下要有一次被挡掉（否则同一格翻两次，看着像没反应）', () => {
    assert.match(MARK, /if \(busy\) return/)
    assert.match(MARK, /disabled=\{busy/)
  })

  test('这条线与候选那条线不共用代码', () => {
    assert.doesNotMatch(API, /bible-candidate/, '两条轴各走各的门：候选的 adopt 造条目，这里只翻状态')
    assert.doesNotMatch(CANDIDATE_API, /entry\/adoption/, '反过来也一样')
  })
})
