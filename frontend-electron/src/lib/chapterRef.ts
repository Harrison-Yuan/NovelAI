/**
 * chapterRef.ts —— 「第N章」这个句式的唯一念法产地
 *
 * 本仓规矩（后端已立，判据 `backend/tests/test_chapter_numbering.py`；前端这一族的化身是
 * `src/lib/chapterRef.test.ts`）：
 *
 *   **「第N章」这个句式只许配 `order`（顺序表里的位置 = 作者眼里的"第几章"）。**
 *   手上只有**身份号**、又换算不到 order 的地方，就念身份原样 `chapter_00014`，绝不编一个序数。
 *
 * 为什么要这一刀：仓里有两套章号。`chapter_no` 是身份号（`chapters.json` 单调发放、**永不复用**，
 * 删过章就留空洞），`order` 是顺序表位置（侧栏与页签显示的那个数）。删过章的书里两者必然错开 ——
 * 实测《第九条》`chapter_nos: [12, 13, 14]`，作者嘴里的"第3章"是 `chapter_00014`。资产字段存的都是
 * **身份号**（伏笔 `planted_at` / `hints[].chapter` / `resolved_at`、设定 `source_chapters`、
 * 候选 `origin_chapters`、矛盾时间线 `chapter`），把它们直接塞进"第N章"就得到那句事故：
 * "我让 agent 改第3章，屏幕上却写着第13章"。
 *
 * 所以本文件之外，src 下任何一处都不许拿身份号拼"第{no}章"；身份号 → `chapter_00014`
 * 那个补零形状（五位、`chapter_` 前缀，逐字对后端 `chapter_identity.format_id`）也只能住在这里拼 ——
 * 第三种写法一旦出现，前端念的与盘上寻址的就_again_ 是两个东西。
 */

/** 章节清单里这一条需要带的三格（与 `stores/novel.store.ts` 的 `Chapter` 结构相容） */
export interface ChapterRefSource {
  id: string
  order: number
  title?: string
}

/** 换算不到 order 又没有章可指时那句话 —— 措辞的产地只在这里 */
const NO_CHAPTER_TEXT = '（没落在任何一章上）'

/** 一次念一屏就够读完的条数：再多只给总数（几十个章号念完，作者一行都读不完） */
const MAX_LISTED = 4

/**
 * 身份号 → 规范标识 `chapter_00014`。
 *
 * 形状逐字对后端 `chapter_identity.format_id`（`f"chapter_{no:05d}"`）：五位补零、`chapter_` 前缀，
 * 超过五位不截断（10 万章那本书上仍是 `chapter_100000`）。
 */
function identityOf(no: number): string {
  return `chapter_${String(no).padStart(5, '0')}`
}

/**
 * 归一成身份号：裸数字与纯数字串都算；0、负数、小数**归不出身份**（判据对后端
 * `chapter_identity.to_chapter_no`：身份号是 >= 1 的整数）。
 */
function toNo(no: number | string): number | null {
  const raw = typeof no === 'number' ? no : /^\d+$/.test(no.trim()) ? Number(no.trim()) : null
  if (raw === null || !Number.isInteger(raw) || raw < 1) return null
  return raw
}

/** 空读数：null / undefined / 只有空白 */
function isMissing(no: number | string | null | undefined): boolean {
  if (no === null || no === undefined) return true
  return typeof no === 'string' && no.trim() === ''
}

/**
 * 单个章号念法：查到 ⇒ `第{order}章「{title}」（{id}）`；
 * 查不到（章已删、列表还没到货）⇒ 身份原样 `chapter_00014`，**不编序数**；
 * 空读数或归不出身份的脏读数 ⇒ `（没落在任何一章上）`。
 */
export function chapterRef(
  no: number | string | null | undefined,
  chapters?: readonly ChapterRefSource[]
): string {
  if (isMissing(no)) return NO_CHAPTER_TEXT
  const value = toNo(no as number | string)
  // 归不出身份：数字是脏读数（说"没落在哪一章上"），字符串则交回它自己（那已经是某种引用）
  if (value === null && typeof no === 'number') return NO_CHAPTER_TEXT
  const wanted = value === null ? (no as string).trim() : identityOf(value)
  const found = chapters?.find((ch) => ch.id === wanted)
  // `order` 读不到（缺格 / 脏数据）就等于换算不到 order：这一支不许说"第N章"
  if (!found || !Number.isFinite(found.order)) return wanted
  const title = found.title?.trim()
  return title ? `第${found.order}章「${title}」（${wanted}）` : `第${found.order}章（${wanted}）`
}

/**
 * 一串身份号的念法（设定 `source_chapters`、候选 `origin_chapters` 那一族）。
 *
 * 每一项都单独走 `chapterRef`：这一族的输入**全程是身份号**，这里绝不套"第…章"的外壳 ——
 * 外壳一旦留在调用方，第 5 处那种"把身份号念成序数"就又长回来了。
 */
export function formatChapters(
  nos?: readonly (number | string | null | undefined)[] | null,
  chapters?: readonly ChapterRefSource[]
): string {
  const list = (nos ?? []).filter((no) => !isMissing(no))
  if (list.length === 0) return NO_CHAPTER_TEXT
  const shown = list.slice(0, MAX_LISTED).map((no) => chapterRef(no, chapters)).join('、')
  return list.length > MAX_LISTED ? `${shown} 等 ${list.length} 章` : shown
}
