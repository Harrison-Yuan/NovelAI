/**
 * `punctuationNotice.ts` 的化身测试 —— `npm run test:lib`
 *
 * 标点形状这一刀分两半：agent 那一侧由闸门拒写，作者这一侧由这枚命令做。
 * 命令跑完之后，界面上只有**一句话**的位置，而这句话最容易坏的三种形状都在这里钉：
 * · 把"一次什么都没转"说成"已统一" —— 作者以为全书已经是一个形状，盘上还是两套；
 * · 把"判不准所以没动"咽掉只报成功 —— 规范化最坏的失败不是没统一，是把闭引号转成
 *   开引号（屏幕上看着正常，读起来是一句语义错误的话），算法选择不动并回报，
 *   界面不念出来就等于把回报丢在半路；
 * · 把"整章跳过"混在"一字未动"里 —— 那些章是**作者还有没处置的 AI 改动**才跳过的，
 *   不清账就再也等不到统一，而屏幕上少一句指引就是让作者自己去猜为什么还有直引号。
 *
 * 另有两条跨仓的账：
 * · 回执的键集合逐字对后端 `project.py::normalize_punctuation` 那个字典（读源码文本比对，
 *   与 `test_frontend_bible_routes.py` 对 GRID_LABEL 那个写法同族）；
 * · 命令名逐字对后端闸门回执点名的「统一标点（整本书）」（那条判据在
 *   `test_punctuation_boundary.py::test_the_control_named_in_the_refusal_actually_exists_on_screen`
 *   —— 它在本文件里找那七个字，所以这里也得钉住它们还在）。
 *
 * 该仓没有 React 渲染夹具（只有 node --test），"这一面接没接上"照旧用读源码的封条钉。
 */
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  PUNCTUATE_COMMAND_LABEL,
  punctuationNotice,
  punctuationReloadNote,
  punctuationShouldReload,
  type PunctuationReloadState,
} from './punctuationNotice.ts'
import type { PunctuationReceipt } from '../api/project.api.ts'

const PUNCTUATION_PATH = '/api/project/normalize-punctuation'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（认动作不认文本提及：把调用删掉、注释留着，"必须存在"那几条就该红） */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

/** 递归收 `src` 下的源文件（本文件自己写着那条路径，不参与"只有一个构造点"的核对）。 */
function walk(dirUrl: URL): string[] {
  const out: string[] = []
  for (const entry of readdirSync(dirUrl, { withFileTypes: true })) {
    const here = new URL(`${entry.name}${entry.isDirectory() ? '/' : ''}`, dirUrl)
    if (entry.isDirectory()) out.push(...walk(here))
    else if (/\.(ts|tsx)$/.test(entry.name) && !entry.name.endsWith('.test.ts')) {
      out.push(fileURLToPath(here))
    }
  }
  return out
}

const SRC_ROOT = fileURLToPath(new URL('../', import.meta.url))

/** 绝对路径 → 根之下那个**与机器无关**的相对名（一律 `/` 分隔）。
 *  下面那条封条拿它与 `'api/project.api.ts'` 这个字面量**逐字**比；Windows 上
 *  `fileURLToPath` 给的是 `api\project.api.ts` ⇒ 第七次真跑念回的正是
 *  `not ok 1 - /api/project/normalize-punctuation 在 src 下只住在 api/project.api.ts`，
 *  而那时候构造点**仍然只有一处**（读数说的是尺子，不是被量的东西）。
 *  ⚠️ `relFrom` 收根路径，是为了把那台机器的形状搬进本机判一次（见文件末尾那一格）。 */
function relFrom(root: string, abs: string): string {
  return abs.slice(root.length).split('\\').join('/')
}

function relOf(abs: string): string {
  return relFrom(SRC_ROOT, abs)
}

const API = codeOnly(sourceOf('../api/project.api.ts'))
const PALETTE = codeOnly(sourceOf('../components/layout/CommandPalette.tsx'))
const BACKEND_ENDPOINT = new URL('../../../backend/app/api/endpoints/project.py', import.meta.url)
const BACKEND_GATE = new URL(
  '../../../backend/app/services/chapter/punctuation.py',
  import.meta.url
)

function receipt(over: Partial<PunctuationReceipt> = {}): PunctuationReceipt {
  return {
    success: true,
    total: 20,
    fixed: 0,
    skipped: 20,
    changed_chapters: [],
    converted_pairs: 0,
    uncertain: 0,
    uncertain_spots: [],
    blocked_by_pending: [],
    errors: [],
    ...over,
  }
}

describe('三种读数各说一句不同的话', () => {
  test('本来就一致：说的是"一个字没动"，不许冒充"统一过了"', () => {
    const text = punctuationNotice(receipt())
    assert.match(text, /本来就一致/)
    assert.match(text, /一个字没动/)
    assert.doesNotMatch(text, /已统一|成功|完成/, '什么都没发生却说成了办妥一件事')
  })

  test('转了的那些：念对数', () => {
    assert.equal(
      punctuationNotice(receipt({ converted_pairs: 12, fixed: 3, changed_chapters: [1, 2, 3] })),
      '转了 12 对引号'
    )
  })

  test('一对没转但还有别的事要说：不能落进"本来就一致"那一支', () => {
    const text = punctuationNotice(receipt({ uncertain: 3, uncertain_spots: ['第12章 ¶3（引号 3 个，不成对）'] }))
    assert.match(text, /没有转任何引号/)
    assert.doesNotMatch(text, /本来就一致/)
  })

  test('判不准：必须出现"没动"，并给出位置', () => {
    const text = punctuationNotice(
      receipt({
        converted_pairs: 12,
        uncertain: 3,
        uncertain_spots: [
          '第12章 ¶3（引号 3 个，不成对）',
          '第12章 ¶7（同段混用两种形状）',
          '第14章 ¶2（对内没有中文）',
        ],
      })
    )
    assert.match(text, /3 处判不准没动/)
    assert.match(text, /第12章 ¶3/)
    assert.match(text, /第14章 ¶2/, '位置只念第一个就等于没念')
  })

  test('判不准但后端没交出位置（旧回执）：数照样念，不许把整段咽掉', () => {
    const text = punctuationNotice(receipt({ uncertain: 2 }))
    assert.match(text, /2 处判不准没动/)
  })

  test('位置太多只念前几处，但总数要说清', () => {
    const spots = Array.from({ length: 7 }, (_, i) => `第${i + 1}章 ¶1（引号 3 个，不成对）`)
    const text = punctuationNotice(receipt({ uncertain: 7, uncertain_spots: spots }))
    assert.match(text, /7 处判不准没动/)
    assert.match(text, /等 7 个位置/)
    assert.ok(!text.includes(spots[5]), '七条全念完 = 一行读不完的那一种')
  })

  test('有账跳过的章：念第几章、说清是"没处置的改动"、给下一步', () => {
    // `blocked_by_pending` 装的是**显示序号** order（后端 `project.py` 交的就是它），
    // 不是身份号 chapter_no —— 那一串只出现在 `changed_chapters`，且不进任何句子。
    const text = punctuationNotice(receipt({ converted_pairs: 12, blocked_by_pending: [12, 14] }))
    assert.match(text, /第12、14章/, '章位没念出来，作者不知道该去清哪几章的账')
    assert.match(text, /没处置/)
    assert.match(text, /跳过/)
    assert.match(text, /清账/)
  })

  test('章位很长不铺满一句：给前几个与总数', () => {
    const nos = Array.from({ length: 9 }, (_, i) => i + 1)
    const text = punctuationNotice(receipt({ blocked_by_pending: nos }))
    assert.match(text, /9 章因为你还有没处置的 AI 改动/)
    assert.match(text, /等 9 章/)
  })

  test('处理失败的章也要念出来，不许被 success 盖住', () => {
    const text = punctuationNotice(receipt({ converted_pairs: 4, errors: [7] }))
    assert.match(text, /1 章没处理成/)
    assert.match(text, /第7章/)
  })

  test('三段同时有话：按"转了多少 → 没动在哪 → 哪些章没做"接起来', () => {
    const text = punctuationNotice(
      receipt({
        converted_pairs: 12,
        uncertain: 3,
        uncertain_spots: ['第12章 ¶3（引号 3 个，不成对）'],
        blocked_by_pending: [12, 14],
      })
    )
    assert.ok(text.startsWith('转了 12 对引号；'), text)
    assert.ok(text.includes('3 处判不准没动：第12章 ¶3（引号 3 个，不成对）'), text)
    assert.ok(
      text.includes('2 章因为你还有没处置的 AI 改动，跳过了（第12、14章），先清账再来一次'),
      text
    )
  })

  test('三种下落的三句话互不重样，脏稿那一支给 ⌘S', () => {
    const states: PunctuationReloadState[] = ['reloaded', 'held', 'failed']
    const said = states.map((s) => punctuationReloadNote(s))
    assert.equal(new Set(said).size, 3, '三种下落说成同一句，作者就不知道自己该做什么')
    assert.match(punctuationReloadNote('held'), /没保存的改动/)
    assert.match(punctuationReloadNote('held'), /⌘S/, '要说的是"先落盘"，不是"再按一次"')
    assert.match(punctuationReloadNote('failed'), /旧字形/)
  })
})

describe('要不要重读当前那一章', () => {
  test('当前章在 changed_chapters 里才重读', () => {
    const r = receipt({ changed_chapters: [3, 7] })
    assert.equal(punctuationShouldReload(r, 7), true)
    assert.equal(punctuationShouldReload(r, 3), true)
    assert.equal(punctuationShouldReload(r, 5), false, '一字未动的章不需要重读（白推进一次基线）')
  })

  test('空清单什么都不重读', () => {
    assert.equal(punctuationShouldReload(receipt(), 1), false)
  })

  test('章号读不到 ≠ 第 0 章，也不许顺手重读', () => {
    const r = receipt({ changed_chapters: [0, 12] })
    assert.equal(punctuationShouldReload(r, null), false)
    assert.equal(punctuationShouldReload(r, undefined), false)
  })

  test('比的是章号（chapter_no），不是显示序号 order', () => {
    // 挪过章 / 删过章的书上两者会长期错开：拿 order 去比就会重读错的那一章，
    // 屏幕上留着旧字形、磁盘上已经是新的，而下一次保存会把落后那一份整章写回去。
    const r = receipt({ changed_chapters: [14] })
    assert.equal(punctuationShouldReload(r, 12), false, '第 12 章位置上的那一章章号是 14')
    assert.equal(punctuationShouldReload(r, 14), true)
  })
})

describe('封条：命令名逐字不许改', () => {
  test('PUNCTUATE_COMMAND_LABEL 就是那七个字加括号这一段', () => {
    assert.equal(PUNCTUATE_COMMAND_LABEL, '统一标点（整本书）')
    assert.doesNotMatch(PUNCTUATE_COMMAND_LABEL, /\s/, '半角/全角空格都会让后端那条对账找不到人')
  })

  test('后端闸门拒写时点名的就是这一枚命令', (t) => {
    if (!existsSync(BACKEND_GATE)) {
      t.skip('后端不在场：这一条只在两处同仓时才有意义')
      return
    }
    const gate = sourceOf('../../../backend/app/services/chapter/punctuation.py')
    assert.ok(
      gate.includes(`「${PUNCTUATE_COMMAND_LABEL}」`),
      '回执指着的那七个字与界面这一枚不同名 = 让模型去用一个屏幕上不存在的动作'
    )
  })
})

describe('封条：路径只有一个构造点、回执键逐字对后端', () => {
  test(`${PUNCTUATION_PATH} 在 src 下只住在 api/project.api.ts`, () => {
    const files = walk(new URL('../', import.meta.url))
    const hits = files
      .filter((f) => readFileSync(f, 'utf8').includes(PUNCTUATION_PATH))
      .map((f) => relOf(f))
    assert.deepEqual(hits, ['api/project.api.ts'], `构造点有 ${hits.length} 处：${hits}`)
    const calls = API.match(/apiClient\.post\(\s*['"`]\/api\/project\/normalize-punctuation['"`]/g) || []
    assert.equal(calls.length, 1, 'POST 那一处不止一个：早晚只在一处加上参数')
  })

  test('回执的键集合逐字是后端 normalize_punctuation 返回的那些', (t) => {
    if (!existsSync(BACKEND_ENDPOINT)) {
      t.skip('后端不在场：这一条对的是跨仓那本账，缺文件就没有尺子')
      return
    }
    const py = sourceOf('../../../backend/app/api/endpoints/project.py')
    const start = py.indexOf('async def normalize_punctuation(')
    assert.ok(start >= 0, '后端源码里没找到 normalize_punctuation —— 选择器失效了，这条封条就是摆设')
    const rest = py.slice(start)
    const nextTop = rest.slice(1).search(/\n(?:@router\.|async def |def |class )/)
    // 找不到下一个顶层结构 = 这就是文件里最后一个端点（今天它正是）：函数读到文件尾
    const fn = nextTop >= 0 ? rest.slice(0, nextTop + 1) : rest
    const returns = fn.match(/return\s*\{[\s\S]*?\n\s*\}/g) || []
    assert.equal(returns.length, 1, `那个端点该只有一个返回字典，读到 ${returns.length} 个`)
    const backendKeys = [...returns[0].matchAll(/["']([a-z_]+)["']\s*:/g)].map((m) => m[1])

    const iface = /export interface PunctuationReceipt\s*\{([\s\S]*?)\n\}/.exec(API)
    assert.ok(iface, '没读到 `PunctuationReceipt` 那一块 —— 选择器失效了，这条封条就是摆设')
    const tsKeys = [...iface[1].matchAll(/^\s*([a-z_]+):/gm)].map((m) => m[1])

    assert.deepEqual(
      [...tsKeys].sort(),
      [...new Set(backendKeys)].sort(),
      `键名对不上：前端 ${tsKeys} / 后端 ${backendKeys}`
    )
    assert.equal(tsKeys.length, backendKeys.length, '同一个键写了两遍（前端这份字典就有两个家）')
  })

  test('这把尺子自己：Windows 那一形的绝对路径折出来还是同一个相对名', () => {
    /**
     * 上一格在 mac 上永远绿：`fileURLToPath` 在本机就是 `/` 分隔。
     * 第七次真跑（Windows runner）它红了，读数是 `构造点有 1 处：api\project.api.ts` ——
     * 构造点**一直**只有一处，坏的是那把用来点名的尺子。
     * 所以把另一台机器的形状搬进来判一次（同一个办法见门禁的 `repo_relative(path_cls=)`）。
     */
    const winRoot = 'D:\\a\\NovelAI\\frontend-electron\\src\\'
    assert.equal(relFrom(winRoot, `${winRoot}api/project.api.ts`), 'api/project.api.ts')
    assert.equal(relFrom(winRoot, `${winRoot}api\\project.api.ts`), 'api/project.api.ts')
    // 而"构造点只有一处"这条判据用的就是这个名字：折完必须等于那个 posix 字面量
    const hits = walk(new URL('../', import.meta.url))
      .filter((f) => readFileSync(f, 'utf8').includes(PUNCTUATION_PATH))
      .map(relOf)
    assert.deepEqual(hits, ['api/project.api.ts'], `尺子换了台机器就不认得同一个产地：${hits}`)
  })
})

describe('封条：命令面板那一面真的接上了', () => {
  test('那一枚命令存在，名字用常量而不是就地再拼一遍', () => {
    assert.match(PALETTE, /PUNCTUATE_COMMAND_LABEL/)
    assert.match(PALETTE, /label:\s*PUNCTUATE_COMMAND_LABEL/)
    // 后端那条对账在本文件里逐字找那七个字（注释里留一份，产地仍是常量）
    assert.ok(
      sourceOf('../components/layout/CommandPalette.tsx').includes(PUNCTUATE_COMMAND_LABEL),
      '七个字在命令面板源码里找不到了：后端那条跨仓判据会当场红'
    )
  })

  test('句子交给 punctuationNotice，这一面不自己拼', () => {
    assert.match(PALETTE, /punctuationNotice\(/)
    assert.match(PALETTE, /toast\.success\(/, '念出来的那一句要真送到作者眼前')
    assert.doesNotMatch(
      PALETTE,
      /receipt\.(converted_pairs|uncertain|uncertain_spots|blocked_by_pending|changed_chapters|errors)/,
      '面板自己数回执里的数 = 措辞长了第二个产地，加一档下落时迟早漏一处'
    )
    assert.doesNotMatch(PALETTE, /转了|对引号|判不准|清账/, '这一面重述了一遍那句话')
  })

  test('重读走磁盘那一路（refreshChapter），不在内存里换正文', () => {
    assert.match(PALETTE, /punctuationShouldReload\(/, '没问判据就决定重读 = 第二个判据')
    assert.match(PALETTE, /refreshChapter\(/, '正文变了就必须从磁盘重读并推进基线')
    assert.doesNotMatch(
      PALETTE,
      /content:\s*receipt|content:\s*normaliz|updateChapterContent\(/,
      '本地置入 = 屏幕与磁盘两份稿子，而基线还停在旧的那一版'
    )
  })

  test('脏稿不许覆盖屏幕：认 dirtyChapterIds，并说那半句', () => {
    assert.match(PALETTE, /dirtyChapterIds\[/, '没查脏就直接重读 = 把作者没保存的字冲掉')
    // 认形状不认写法：`held` 这一支必须真的交给 `punctuationReloadNote` 说过一遍
    assert.match(PALETTE, /'held'/)
    assert.match(PALETTE, /punctuationReloadNote\(/)
    assert.doesNotMatch(PALETTE, /没保存的改动/, '那半句的产地在 lib 里，面板不许自己写一遍')
  })

  test('跑的过程中不许重复触发', () => {
    assert.match(PALETTE, /if \(punctuatingRef\.current\) return/)
    assert.match(PALETTE, /punctuatingRef\.current = false/)
  })

  test('失败不再叠一句 toast：拦截器已经把后端原文说出去了', () => {
    assert.doesNotMatch(PALETTE, /toast\.error\(/, '同一句失败话术说两遍，作者只看得见噪声')
    assert.match(PALETTE, /console\.error\('统一标点失败/)
  })

  test('这条线只走 api 层，组件不自己拼 URL', () => {
    assert.doesNotMatch(PALETTE, /['"`]\/api\/project\//, '组件里不该自己拼这条 URL，要走 api 层')
    assert.match(PALETTE, /projectApi\.normalizePunctuation\(\)/)
  })
})
