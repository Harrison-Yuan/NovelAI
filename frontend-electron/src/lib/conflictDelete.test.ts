/**
 * `conflictDelete.ts` 的化身测试 —— `npm run test:lib`
 *
 * 起点是作者的一句「现在矛盾面板数据无法删除」。取证之后真相是：后端那条路**是通的**，
 * 缺的是界面上的入口、确认，以及一个会把"删掉了"演成假象的第二事实。所以这一族判据钉四件事：
 *
 * · 那句确认话术只有一个产地，而且**只有真的会从候选回来的那一支**才念"候选会回来"
 *   —— 对手填的与 agent 建的条目说这句，是一句假指引；
 * · 删除这个动作在 src 下只有产地一个调用点（两个入口必须按下去做同一件事）；
 * · 行上那枚垃圾桶真的接上了动作，并且**不冒泡**（否则点删除会先打开详情，
 *   作者看到的就是"我点了删除，弹出来的是详情"）；
 * · 删完条目要刷新候选区那句「已收录」——它是按"圣经里有没有同名"现算的第二份读数，
 *   不跟着动就对着一个空位说假话。
 *
 * 该仓没有 React 渲染夹具（只有 node --test），"接没接上"照旧用读源码的封条钉，
 * 剥掉注释再判（与 `chapterRef.test.ts` / `punctuationNotice.test.ts` 同一个写法）。
 * `conflictDelete.ts` 里那条 `confirmAndDeleteConflict` 不在这里调用 —— 它动态 import
 * 界面依赖（DOM 与 axios），这一族跑在 node 里没有那些东西；要动的只有纯措辞。
 */
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import { conflictDeleteMessage } from './conflictDelete.ts'
import type { Conflict } from '@/types/conflict.types'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（认动作不认文本提及：把调用删掉、注释留着，"必须存在"那几条就该红） */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

/** 递归收 `src` 下的源文件（`.test.ts` 不参与扫描） */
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
 *  下面用它的两条封条都拿这个相对名与 `'lib/conflictDelete.ts'` 那样的字面量比：
 *  Windows 上 `fileURLToPath` 给的是反斜杠那一串 ⇒ 排除条件失效、产地自己漏进扫描集
 *  （第七次真跑同一个病在 `chapterRef` / `punctuationNotice` 那两处红了，
 *  这里只是**还没被叫到**——同一把尺子坏的地方不必等它红过才修）。
 *  ⚠️ `relFrom` 收根路径：把那台机器的形状搬进本机判一次（见文件末尾那一格）。 */
function relFrom(root: string, abs: string): string {
  return abs.slice(root.length).split('\\').join('/')
}

function relOf(abs: string): string {
  return relFrom(SRC_ROOT, abs)
}

const SOURCES = walk(new URL('../', import.meta.url)).map((f) => relOf(f))

/** 后端 `DataSource` 的三个取值（面板按它决定要不要念"候选会回来"那半句） */
const L1 = 'l1_extracted'
const HAND = 'user'
const AGENT = 'agent'

function conflict(patch: Partial<Conflict> = {}): Conflict {
  return {
    id: 'cf_1',
    name: '核证权之争',
    type: 'person_vs_person',
    description: '谁有权把事实定下来',
    participants: [],
    status: 'planning',
    intensity: 5,
    timeline: [],
    related_threads: [],
    source: HAND,
    created_at: '',
    updated_at: '',
    ...patch,
  }
}

/** 那句话里必须有的两个成分：不可恢复 + 名字进句子 */
const MUST_HOLD = ['核证权之争', '不可恢复']

describe('确认框那句话（纯措辞，产地唯一）', () => {
  test('两条来源都把名字与「不可恢复」说出口', () => {
    for (const source of [HAND, AGENT, L1]) {
      const text = conflictDeleteMessage(conflict({ source }))
      for (const needle of MUST_HOLD) {
        assert.ok(text.includes(needle), `${source} 那一支漏掉了「${needle}」：${text}`)
      }
    }
  })

  test('只有 L1 采纳来的那一支才念「候选会回来，去点忽略」', () => {
    assert.match(conflictDeleteMessage(conflict({ source: L1 })), /候选/)
    assert.match(conflictDeleteMessage(conflict({ source: L1 })), /忽略/)
    // 手填的与 agent 建的删了不会从候选里回来（候选每次从 l1_index 现算）。
    // 对它们说那半句，作者就会去找一个并不存在的「忽略」按钮 —— 判据认错对象比不判更糟。
    for (const source of [HAND, AGENT]) {
      assert.doesNotMatch(conflictDeleteMessage(conflict({ source })), /候选/)
    }
  })

  test('来源认的是后端那个值，不是别的名字', () => {
    // `source` 这一格后端交的是 `DataSource` 的取值。这里把判据钉在真值上：
    // `adoption === 'approved'` 说的是"作者已采纳这条给 agent 读"，与"它当初是从 L1 候选
    // 采纳来的"是两件事 —— 拿前者去猜后者，就会对手填的条目念出一句根本不存在的指引。
    assert.doesNotMatch(conflictDeleteMessage(conflict({ source: '', adoption: 'approved' })), /候选/)
  })
})

describe('封条：删除这个动作只有一处实现', () => {
  test('src 下 import 后端那条删除口的文件恰好只有产地一个', () => {
    const importer = /import\s*\{[^}]*\bdeleteConflict\b[^}]*\}\s*from\s*'@\/api\/conflict\.api'/
    const offenders = SOURCES.filter(
      (rel) => rel !== 'lib/conflictDelete.ts' && importer.test(codeOnly(sourceOf(`../${rel}`)))
    )
    assert.deepEqual(offenders, [], '这些文件绕开产地自己发删除：\n' + offenders.join('\n'))
  })

  test('两个入口（行上与详情头部）都只把动作交回面板那一个实现', () => {
    const panel = codeOnly(sourceOf('../components/conflict/ConflictPanel.tsx'))
    const detail = codeOnly(sourceOf('../components/conflict/ConflictDetail.tsx'))
    // 产地只有一个调用点：面板。详情只交回意图，不自己确认、不自己删。
    assert.equal((panel.match(/confirmAndDeleteConflict\(/g) || []).length, 1, panel)
    assert.doesNotMatch(detail, /confirmAndDeleteConflict/, '详情里又长出一份删除实现')
    assert.doesNotMatch(detail, /confirmDialog/, '详情里自己弹框 = 第二份措辞')
    assert.match(detail, /onClick=\{onRequestDelete\}/, '详情那枚按钮没把删除交回面板')
    assert.match(panel, /onRequestDelete=\{\(\) => handleDelete\(selectedConflict\)\}/)
  })

  test('确认框的标题与那句危险提示不在组件里现拼', () => {
    for (const rel of [
      'components/conflict/ConflictPanel.tsx',
      'components/conflict/ConflictDetail.tsx',
    ]) {
      const src = codeOnly(sourceOf(`../${rel}`))
      assert.doesNotMatch(src, /'删除矛盾'/, `${rel} 自己拼了确认框的标题`)
      assert.doesNotMatch(src, /确定要删除矛盾/, `${rel} 自己拼了那句措辞`)
    }
  })

  test('行上那枚垃圾桶不冒泡（点了删除不许顺手打开详情）', () => {
    const panel = codeOnly(sourceOf('../components/conflict/ConflictPanel.tsx'))
    const button = panel.slice(panel.indexOf('<Trash2') - 700, panel.indexOf('<Trash2'))
    assert.match(button, /e\.stopPropagation\(\)/, '行上的按钮少了 stopPropagation')
    assert.match(button, /handleDelete\(conflict\)/)
    assert.match(panel, /group-hover:opacity-100/, '垃圾桶要跟着行的 hover 显形（与伏笔同一形状）')
  })
})

describe('封条：删完条目，候选区那句「已收录」必须跟着动', () => {
  test('矛盾面板把自增键传给了候选区，候选区真的听着它', () => {
    const panel = codeOnly(sourceOf('../components/conflict/ConflictPanel.tsx'))
    const candidates = codeOnly(sourceOf('../components/bible/BibleCandidates.tsx'))
    assert.match(panel, /reloadKey=\{candidatesReload\}/)
    assert.match(panel, /setCandidatesReload\(\(n\) => n \+ 1\)/, '删除成功后没让候选区重拉')
    assert.match(candidates, /\}, \[reloadKey\]\)/, '候选区收了这一格却没挂着它')
  })

  test('这一格是可选的：另外三个面板不传就一次请求都不多发', () => {
    const candidates = sourceOf('../components/bible/BibleCandidates.tsx')
    assert.match(candidates, /reloadKey\?: number/, '这一格必须是可选的，否则另外三处被迫改')
    for (const rel of [
      'components/character/CharacterPanel.tsx',
      'components/setting/SettingPanel.tsx',
      'components/foreshadowing/ForeshadowingPanel.tsx',
    ]) {
      assert.doesNotMatch(
        codeOnly(sourceOf(`../${rel}`)),
        /reloadKey=/,
        `${rel} 被顺手接上了本轮范围之外的改动`
      )
    }
  })
})

describe('封条的尺子本身：那个相对名必须与机器无关', () => {
  /**
   * 上面那两条"只有一个调用点"的封条靠 `rel !== 'lib/conflictDelete.ts'` 排除产地自己。
   * 在 Windows 上那个名字是 `lib\conflictDelete.ts` ⇒ 排除条件**一次都不会命中**，
   * 产地混进扫描集，读数念成"长出了第二个调用点"。第七次真跑里同一个病在
   * `chapterRef` / `punctuationNotice` 各红了两条，这一处只是还没被叫到。
   * ⚠️ 本机（mac）那个分隔符就是 `/`，所以只有第一格能在这儿被证伪：
   * 把 `relFrom` 里那次折符删掉，它当场红（实测过）。
   */
  test('Windows 那一形的绝对路径，折出来还是同一个相对名', () => {
    const winRoot = 'D:\\a\\NovelAI\\frontend-electron\\src\\'
    assert.equal(relFrom(winRoot, `${winRoot}lib/conflictDelete.ts`), 'lib/conflictDelete.ts')
    assert.equal(relFrom(winRoot, `${winRoot}components\\conflict\\ConflictPanel.tsx`),
      'components/conflict/ConflictPanel.tsx')
  })

  test('扫描集用的是那个 posix 名字（排除条件因此才认得产地）', () => {
    assert.ok(SOURCES.every((rel) => !rel.includes('\\')),
      `扫描集里出现了这台机器的分隔符：${SOURCES.filter((r) => r.includes('\\')).slice(0, 3)}`)
    assert.ok(SOURCES.includes('lib/conflictDelete.ts'),
      '扫描集里认不出产地的 posix 名字 ⇒ 那条 `rel !== …` 的排除条件在这里根本不会命中')
    assert.ok(SOURCES.length > 20, `扫描集只剩 ${SOURCES.length} 个文件：这把尺子在量一个空集`)
  })
})
