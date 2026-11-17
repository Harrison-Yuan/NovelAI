/**
 * `chapterRef.ts` 的化身测试 —— `npm run test:lib`
 *
 * 这个仓有两套章号：`chapter_no`（身份号，`chapters.json` 单调发放、**永不复用**，删过章就有空洞）
 * 与 `order`（顺序表位置 = 作者眼里的"第几章"，侧栏与页签显示的那个数）。删过章的书里两者必然错开
 * —— 实测《第九条》`chapter_nos: [12, 13, 14]`，作者嘴里的"第3章"是 `chapter_00014`。
 *
 * 界面上最容易坏的形状是"拿资产里存的身份号套进「第N章」这个句式念给作者看"，表现就是
 * "我让 agent 改第3章，屏幕上却写着第13章"。这一族判据钉的就是那句话的规矩：
 * · **「第N章」只许配 `order`**；换算不到 order 就念身份原样 `chapter_00014`，绝不编一个序数；
 * · 反向的一半也要钉：换算不到时那句返回值里连"第"字都不许出现（否则"编一个序数"
 *   只要换个写法就能从正向那条缝里漏回来）；
 * · 身份号 → 那个补零形状只有一个产地（第三种写法一旦出现，前端念的与盘上寻址的就又是两个东西）；
 * · 五处站点（矛盾时间线、伏笔列表行、伏笔提示行、设定出处、L1 候选出处）真的接上了产地，
 *   并且把换算要的章节清单传进去了 —— 少传一个参数，那一面就整屏念身份。
 *
 * 该仓没有 React 渲染夹具（只有 node --test），"这一面接没接上"照旧用读源码的封条钉，
 * 剥掉注释再判（与 `punctuationNotice.test.ts` / `entryAdoption.test.ts` 同一个写法）。
 */
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import { chapterRef, formatChapters, type ChapterRefSource } from './chapterRef.ts'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（认动作不认文本提及：把调用删掉、注释留着，"必须存在"那几条就该红） */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

/** 递归收 `src` 下的源文件（`.test.ts` 与本模块不参与扫描，理由见各条封条） */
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

/**
 * 绝对路径 → 根之下那个**与机器无关**的相对名（一律 `/` 分隔）。
 *
 * 为什么这里必须自己折一次：`fileURLToPath` 给的是**这台机器**的分隔符，
 * 而下面那些封条拿这个相对名与 `'lib/chapterRef.ts'` 这样的字面量比对、
 * 还要用它排除"产地自己"。在 Windows 上那个名字是 `lib\chapterRef.ts` ⇒
 * 排除条件失效，**产地自己漏进扫描集**，于是"只有一个产地"被读成"长出了第二个"。
 * 第七次真跑（Windows runner）在这里念回两条：
 * `not ok 1 - \`chapter_\` 那个补零形状只在 lib/chapterRef.ts 里拼` /
 * `not ok 11 - 封条：身份号→念法只有一个产地`。
 * 同一个病在门禁那边有一条形状判（`path_key_separator_gaps` 第③条）。
 * ⚠️ `relFrom` 收根路径是为了**把那台机器的形状搬进本机判一次**（见文件末尾那条），
 * 与门禁的 `repo_relative(path_cls=)` / `tool_command(system=)` 同一个办法。
 */
function relFrom(root: string, abs: string): string {
  return abs.slice(root.length).split('\\').join('/')
}

function relOf(abs: string): string {
  return relFrom(SRC_ROOT, abs)
}

/** 《第九条》那一本删过章的书：身份号 12/14/15 排在顺序表第 1/2/3 位，13 已被删掉 */
const CHAPTERS: ChapterRefSource[] = [
  { id: 'chapter_00012', order: 1, title: '旧屋' },
  { id: 'chapter_00014', order: 2, title: '四人份' },
  { id: 'chapter_00015', order: 3, title: '雨夜' },
]

/** 作者看到的那句空位（措辞只有一个产地） */
const NOTHING = '（没落在任何一章上）'

/** 「第…章」这个句式：JSX 的 `第{x}章` 与模板串的 `第 ${x} 章` 都算同一句话 */
const ORDINAL_PHRASE = /第\s*\$?\{([^{}]*)\}\s*章/g

/** 手上只有身份号的那些名字（资产字段与就地截出来的那份清单） */
const IDENTITY_NAMES = /planted_at|resolved_at|chapter_no|source_chapters|origin_chapters|\.chapter\b|\bshown\b/

/** 把句式拆开取中间那个表达式 */
function exprOf(match: string): string {
  return match.replace(/^第\s*\$?\{/, '').replace(/\}\s*章$/, '')
}

/** 这一处插值念的是 order 吗（是 ⇒ 合规；身份号名字出现 ⇒ 直接不合格） */
function readsOrdinal(match: string): boolean {
  const expr = exprOf(match)
  return /(^|\.)order\b|ordinal/.test(expr) && !IDENTITY_NAMES.test(expr)
}

/**
 * 已知未结的一格：一条都不许有。
 *
 * 这里曾经有过一项 `lib/punctuationNotice.ts`（它念的是后端回执 `blocked_by_pending`/`errors`
 * 那一串身份号）。v1.30 已结：那两个列表由后端改交 `order`（见 `project.py::normalize_punctuation`
 * 与 `api/project.api.ts` 的 `PunctuationReceipt`），界面拿到的本来就是章位。
 * ⇒ 名单必须是空表。多一项就红，而且下面那条会说出违规的到底是哪一处。
 */
const ORDINAL_EXEMPT: string[] = []

const SOURCES = walk(new URL('../', import.meta.url))
  .map((f) => relOf(f))
  .filter((rel) => !rel.endsWith('.test.ts') && rel !== 'lib/chapterRef.ts')

/** 违规（念身份号当序数）的文件集合 */
function ordinalOffenders(): string[] {
  const files = new Set<string>()
  for (const rel of SOURCES) {
    const src = codeOnly(sourceOf(`../${rel}`))
    for (const m of src.match(ORDINAL_PHRASE) || []) {
      if (!readsOrdinal(m)) files.add(rel)
    }
  }
  return [...files].sort()
}

describe('一个身份号怎么念', () => {
  test('查得到：念 order 与标题，并把身份一起带上', () => {
    assert.equal(chapterRef(14, CHAPTERS), '第2章「四人份」（chapter_00014）')
    assert.equal(chapterRef(12, CHAPTERS), '第1章「旧屋」（chapter_00012）')
    // 作者嘴里的"第3章"是 chapter_00015，绝不是"第15章"
    assert.equal(chapterRef(15, CHAPTERS), '第3章「雨夜」（chapter_00015）')
    assert.notEqual(chapterRef(15, CHAPTERS), '第15章「雨夜」（chapter_00015）')
  })

  test('输入已经是规范标识也认（同一章只有一个身份，换个写法不该念成两句话）', () => {
    assert.equal(chapterRef('chapter_00014', CHAPTERS), '第2章「四人份」（chapter_00014）')
    assert.equal(chapterRef('14', CHAPTERS), '第2章「四人份」（chapter_00014）')
    assert.equal(chapterRef('chapter_00014', CHAPTERS), chapterRef(14, CHAPTERS))
  })

  test('章已被删：念身份原样，绝不编一个序数', () => {
    assert.equal(chapterRef(13, CHAPTERS), 'chapter_00013')
    assert.equal(chapterRef(99999, CHAPTERS), 'chapter_99999')
  })

  test('章节清单还没到货：同样只念身份，不许顺手把身份号当第几章念', () => {
    assert.equal(chapterRef(14), 'chapter_00014')
    assert.equal(chapterRef(14, []), 'chapter_00014')
    assert.equal(chapterRef(14, undefined), 'chapter_00014')
  })

  test('补零形状逐字对后端 chapter_identity.format_id（五位、前缀、超长不截断）', () => {
    assert.equal(chapterRef(1), 'chapter_00001')
    assert.equal(chapterRef(35), 'chapter_00035')
    assert.equal(chapterRef(100000), 'chapter_100000')
  })

  test('归不出身份的脏读数（0 / 负数 / 小数）：不编身份也不编序数，念那句空位', () => {
    // 判据对后端 `chapter_identity.to_chapter_no`：身份号是 >= 1 的整数。
    // 拿 `chapter_00000` 冒充一章，比说"没落在任何一章上"更糟 —— 它长得像个能寻址的键。
    assert.equal(chapterRef(0, CHAPTERS), NOTHING)
    assert.equal(chapterRef(-3, CHAPTERS), NOTHING)
    assert.equal(chapterRef(14.5, CHAPTERS), NOTHING)
  })

  test('order 读不到的脏数据那一行：宁可只念身份，也不说"第N章"', () => {
    assert.equal(chapterRef(14, [{ id: 'chapter_00014', order: Number.NaN }]), 'chapter_00014')
    assert.equal(
      chapterRef(14, [{ id: 'chapter_00014', order: undefined as never }]),
      'chapter_00014'
    )
  })

  test('没有标题的章不留下空的引号壳', () => {
    assert.equal(chapterRef(14, [{ id: 'chapter_00014', order: 2 }]), '第2章（chapter_00014）')
    assert.equal(
      chapterRef(14, [{ id: 'chapter_00014', order: 2, title: '  ' }]),
      '第2章（chapter_00014）'
    )
  })

  test('空读数那一支：null / undefined / 空串都念成那句"没落在任何一章上"', () => {
    for (const empty of [null, undefined, '', '   ', Number.NaN]) {
      assert.equal(chapterRef(empty as never, CHAPTERS), NOTHING, `input=${String(empty)}`)
    }
  })
})

describe('一串身份号怎么念', () => {
  test('每一项各自换算：已删的那一项留在身份原样', () => {
    assert.equal(
      formatChapters([12, 13, 14], CHAPTERS),
      '第1章「旧屋」（chapter_00012）、chapter_00013、第2章「四人份」（chapter_00014）'
    )
  })

  test('太长只念前几项，但总数要说清', () => {
    const text = formatChapters([12, 14, 15, 16, 17, 18], CHAPTERS)
    assert.ok(text.startsWith('第1章「旧屋」（chapter_00012）'), text)
    assert.match(text, /等 6 章$/)
    assert.ok(!text.includes('chapter_00017'), '六条全念完 = 一行读不完的那一种')
  })

  test('空清单与 undefined：念那句空位，不摆一个光秃秃的"暂无"', () => {
    assert.equal(formatChapters([], CHAPTERS), NOTHING)
    assert.equal(formatChapters(undefined, CHAPTERS), NOTHING)
    assert.equal(formatChapters(null, CHAPTERS), NOTHING)
    assert.equal(formatChapters([null, undefined, ''], CHAPTERS), NOTHING)
  })

  test('没有清单：整串都是身份原样（这正是"作者的第几章"与"我们存的号"错开的现场）', () => {
    assert.equal(formatChapters([12, 14]), 'chapter_00012、chapter_00014')
  })
})

describe('反向钉死：换算不到 order 的返回值里不许出现"第"字', () => {
  const unresolvable: Array<[string, string]> = [
    ['chapterRef(13, 有清单但 13 已删)', chapterRef(13, CHAPTERS)],
    ['chapterRef(14) 无清单', chapterRef(14)],
    ['chapterRef(14, [])', chapterRef(14, [])],
    ['chapterRef("chapter_99999")', chapterRef('chapter_99999', CHAPTERS)],
    ['chapterRef(NaN)', chapterRef(Number.NaN, CHAPTERS)],
    ['chapterRef(null)', chapterRef(null, CHAPTERS)],
    ['formatChapters([13], 清单)', formatChapters([13], CHAPTERS)],
    ['formatChapters([12,14]) 无清单', formatChapters([12, 14])],
    ['formatChapters([])', formatChapters([], CHAPTERS)],
    ['formatChapters(undefined)', formatChapters(undefined, CHAPTERS)],
  ]
  for (const [name, text] of unresolvable) {
    test(`${name}：念得出身份，但一个序数都不许编`, () => {
      assert.ok(!text.includes('第'), `${name} 念成「${text}」：换算不到 order 就不该出现"第"字`)
      assert.ok(text.length > 0, `${name} 空得等于没说`)
    })
  }
})

describe('封条：「第N章」这个句式只许配 order', () => {
  test('src 下每一处 `第{…}章` 的插值念的都是 order，没有身份号', () => {
    const bad: string[] = []
    for (const rel of SOURCES) {
      if (ORDINAL_EXEMPT.includes(rel)) continue
      const src = codeOnly(sourceOf(`../${rel}`))
      for (const m of src.match(ORDINAL_PHRASE) || []) {
        if (!readsOrdinal(m)) bad.push(`${rel}: ${m}`)
      }
    }
    assert.deepEqual(bad, [], `拿身份号拼了"第N章"：\n${bad.join('\n')}`)
  })

  test('豁免名单必须是空表：违规的产地集合恰好为 0', () => {
    // 上面那条念出每一处句式，这一条给出**文件**集合 —— 结掉一格之后回来把名单清空，
    // 清空之后若又有人添豁免，本条会先红（新增一项就是往回走）。
    assert.deepEqual(ORDINAL_EXEMPT, [], '这条线已经结掉，不许再留未结的一格')
    assert.deepEqual(ordinalOffenders(), [], '这些文件拿身份号拼了"第N章"')
  })

  test('五处站点都不在自己那份源码里重述那句措辞', () => {
    for (const rel of [
      'components/conflict/ConflictDetail.tsx',
      'components/foreshadowing/ForeshadowingPanel.tsx',
      'components/foreshadowing/ForeshadowingEditor.tsx',
      'components/setting/SettingEditPanel.tsx',
      'components/bible/BibleCandidates.tsx',
    ]) {
      const src = codeOnly(sourceOf(`../${rel}`))
      // 外壳留在站点上（`第 {formatChapters(…)} 章`）就等于把换算结果又当序数包一遍
      assert.doesNotMatch(
        src,
        /第\s*\$?\{[^{}]*?(chapterRef|formatChapters)[^{}]*?\}\s*章/,
        `${rel} 又给念法套了一层"第…章"外壳`
      )
      assert.doesNotMatch(src, /没落在任何一章上|暂无出处/, `${rel} 重述了那句空位措辞`)
    }
  })
})

describe('封条：身份号→念法只有一个产地', () => {
  test('`chapter_` 那个补零形状只在 lib/chapterRef.ts 里拼', () => {
    const SHAPE = /chapter_[\d{$]|['"`]chapter_['"`]/
    const hits = SOURCES.filter((rel) => SHAPE.test(codeOnly(sourceOf(`../${rel}`))))
    assert.deepEqual(hits, [], `第二处身份写法长在：${hits.join(', ')}`)
    const HOME = codeOnly(sourceOf('./chapterRef.ts'))
    assert.equal(
      (HOME.match(/chapter_[\d{$]/g) || []).length,
      1,
      '产地自己也不该拼两遍那个形状（补零改一处就该全改）'
    )
  })

  test('五处站点真的引用了产地，并把章节清单传了进去', () => {
    const sites: Array<[string, string]> = [
      ['矛盾时间线', 'components/conflict/ConflictDetail.tsx'],
      ['伏笔列表行', 'components/foreshadowing/ForeshadowingPanel.tsx'],
      ['伏笔提示行', 'components/foreshadowing/ForeshadowingEditor.tsx'],
      ['设定出处', 'components/setting/SettingEditPanel.tsx'],
      ['候选出处', 'components/bible/BibleCandidates.tsx'],
    ]
    for (const [name, rel] of sites) {
      const src = codeOnly(sourceOf(`../${rel}`))
      // 认形状不认写法：import 路径怎么写、从常量还是函数调用来都行，只要真引了产地
      assert.match(src, /lib\/chapterRef/, `${name} 没引用 lib/chapterRef：那一面还在自己拼句子`)
      assert.match(
        src,
        /(chapterRef|formatChapters)\(/,
        `${name} 没调用产地：念出来的还是身份号套"第N章"`
      )
      assert.match(
        src,
        /(chapterRef|formatChapters)\([^()]*,[^()]*\)/,
        `${name} 调用时没把章节清单传进去：换算不到 order，那一面只会念身份`
      )
      assert.match(src, /currentNovel\?\.chapters/, `${name} 的清单不是从 store 现取的`)
    }
  })

  test('换算要的清单从 store 现取，不为此新发一次请求', () => {
    for (const rel of [
      'components/conflict/ConflictDetail.tsx',
      'components/foreshadowing/ForeshadowingPanel.tsx',
      'components/foreshadowing/ForeshadowingEditor.tsx',
      'components/setting/SettingEditPanel.tsx',
      'components/bible/BibleCandidates.tsx',
    ]) {
      const src = codeOnly(sourceOf(`../${rel}`))
      assert.doesNotMatch(
        src,
        /getChapters|refreshChapterList|apiClient\.(get|post)\(/,
        `${rel} 为了拿清单自己发了一次请求：列表本来就在 store 里`
      )
    }
  })

  test('产地自己也不留一句"第{非 order}章"', () => {
    const HOME = codeOnly(sourceOf('./chapterRef.ts'))
    const phrases = HOME.match(ORDINAL_PHRASE) || []
    assert.ok(phrases.length >= 1, '产地不念"第N章"了？那这句式住在哪')
    for (const m of phrases) {
      assert.match(m, /order/, `产地里这句「${m}」把非 order 的东西念成了序数`)
    }
  })
})

describe('封条：手填章号那几格把话说清是编号还是第几章', () => {
  const EDITOR = codeOnly(sourceOf('../components/foreshadowing/ForeshadowingEditor.tsx'))

  test('伏笔那三格（埋下 / 提示 / 解决）都点明了是章节编号', () => {
    const said = EDITOR.match(/章节编号|那一章的编号/g) || []
    assert.ok(said.length >= 4, `说清的只有 ${said.length} 处：作者会拿"第几章"填进编号格`)
    assert.doesNotMatch(EDITOR, /placeholder="章节"/, '那个光秃秃的「章节」格子又回来了')
    assert.doesNotMatch(EDITOR, /埋下章节<\/label>/, 'label 只剩"埋下章节"三个字，读不出是哪一套号')
    assert.match(EDITOR, /不是第几章/, '反面那半句也要在：只说"编号"仍会被读成第几章')
  })

  test('其余四处本来没有手填章号的格子（长出来就得一起改文案）', () => {
    for (const rel of [
      'components/conflict/ConflictDetail.tsx',
      'components/conflict/ConflictPanel.tsx',
      'components/bible/BibleCandidates.tsx',
      'components/setting/SettingEditPanel.tsx',
      'components/setting/SettingPanel.tsx',
    ]) {
      const src = codeOnly(sourceOf(`../${rel}`))
      assert.doesNotMatch(
        src,
        /type="number"[^>]*chapter|placeholder="章节"/i,
        `${rel} 长出了手填章号的格子：label/placeholder 必须点明是编号还是第几章`
      )
    }
  })
})

describe('封条的尺子本身：那个相对名必须与机器无关', () => {
  /**
   * 这一格不判产品，判**这把尺子**。
   *
   * 第七次真跑（Windows runner）在这里念回两条 `not ok`，读起来像是"产地多了一处"，
   * 其实产地一处都没多：`fileURLToPath` 给的是那台机器的分隔符，于是
   * `rel !== 'lib/chapterRef.ts'` 这个"排除产地自己"的条件失效，
   * 绝对路径带着 `src\lib\chapterRef.ts` 混进了扫描集。
   * 本机（mac）那个分隔符就是 `/` ⇒ 这把尺子在本机**永远量不到**这件事，
   * 所以把那台机器的形状搬进来判一次（与门禁的 `repo_relative(path_cls=)` 同一个办法）。
   */
  test('Windows 那一形的绝对路径，折出来还是同一个相对名', () => {
    const winRoot = 'D:\\a\\NovelAI\\frontend-electron\\src\\'
    assert.equal(relFrom(winRoot, `${winRoot}lib/chapterRef.ts`), 'lib/chapterRef.ts')
    assert.equal(relFrom(winRoot, `${winRoot}lib\\chapterRef.ts`), 'lib/chapterRef.ts')
    assert.equal(relFrom(winRoot, `${winRoot}components\\outline\\OutlineCanvas.tsx`),
      'components/outline/OutlineCanvas.tsx')
  })

  test('扫描集里不许有反斜杠，也不许有产地自己', () => {
    // 这两句在 mac 上是恒真的（分隔符本来就是 `/`），它们钉的是"别把尺子改回裸 slice"；
    // 真正在本机就能证伪的是上面那一格。
    assert.ok(SOURCES.every((rel) => !rel.includes('\\')),
      `扫描集里出现了这台机器的分隔符：${SOURCES.filter((r) => r.includes('\\')).slice(0, 3)}`)
    assert.ok(!SOURCES.includes('lib/chapterRef.ts'),
      '产地自己漏进了扫描集 ⇒ "只有一个产地"会被读成"长出了第二个"')
    assert.ok(SOURCES.length > 20, `扫描集只剩 ${SOURCES.length} 个文件：这把尺子在量一个空集`)
  })
})
