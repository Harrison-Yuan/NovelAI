/**
 * 「统一标点（整本书）」跑完之后，那句给作者读的人话（本仓规矩：措辞的产地在项目这一头）。
 *
 * 作者定形（2026-11-11）：「我更希望 agent 不要用来处理标点符号这种浪费资源的事情，
 * 标点符号的格式交给编辑器来」。后端那一侧是一道闸门（纯换标点的写入直接拒），
 * 这一侧是这枚命令 + 这一层把回执念成人话。中间没有任何一次模型调用。
 *
 * 这一层只做**搬运与措辞**，不重算任何判断：数都算好了（`api/project.api.ts` 的
 * `PunctuationReceipt`，键名逐字对后端 `project.py::normalize_punctuation`）。
 * 三件事必须分别有话说，缺一句就是那次跑被界面说成了另一件事：
 *
 * · **本来就一致**：`converted_pairs` 为 0 且没有判不准、没有跳过的章 ⇒ 那是一句实话
 *   （"一个字没动"），不许写成"已统一 N 章"这种什么都没发生的成功。
 * · **判不准就不动**：规范化最坏的失败不是"没统一"，是把闭引号转成开引号 —— 屏幕上
 *   看着正常，读起来是一句语义错误的话。所以算法选择"不动并回报"（见后端
 *   `punctuation.normalize_quotes`），界面就必须把**处数与位置**一起念出来，
 *   只报"成功"等于把一个没做完的动作说成做完了。
 * · **有账的章整章跳过**：任何改到"已高亮那一段字形"的整章变换，都会让对应那处改动
 *   被判成"退不回去"而回收 —— 拿标点规范化冲掉作者还没看的真改动，是这本账最不能
 *   犯的错误。所以那些章一个字节都没动，界面必须给出**第几章**并说清为什么，
 *   否则作者会以为全书都已经统一了。
 *
 * ⚠️ 两套章号（判据 `src/lib/chapterRef.test.ts` 与后端 `tests/test_chapter_numbering.py`）：
 * 这一层同时拿到两种数，**别把它们混成一种**：
 * `blocked_by_pending` / `errors` 是念给作者读的那一串，后端交的是**显示序号** `order`
 * （侧栏上那个数），所以它们可以直接进「第N章」这个句式；
 * `changed_chapters` 是拿来**寻址**的（比对当前打开的那一章），后端交的是**身份号**
 * `chapter_no`，它一个字的句子都不进 —— 拿身份号拼"第N章"会念出一个这本里不存在的章号。
 */

import type { PunctuationReceipt } from '@/api/project.api'

/**
 * 命令面板里那一枚命令的名字。**逐字不许改**：那一段全角括号是名字的一部分，前后不许加空格。
 *
 * 后端那道闸门拒写时念的就是这一串（`punctuation.PUNCTUATION_ONLY_REFUSAL`），并且有一条
 * 跨仓判据拿它在命令面板的源码里找这枚控件（见
 * `backend/tests/test_punctuation_boundary.py::test_the_control_named_in_the_refusal_actually_exists_on_screen`）。
 * 改了名字，模型收到的那句拒写就指着一枚屏幕上不存在的按钮 —— 比不指路更糟。
 */
export const PUNCTUATE_COMMAND_LABEL = '统一标点（整本书）'

/** 判不准的位置最多念几处：toast 是横幅不是报告，念不完的那部分给出总数即可。 */
const MAX_SPOTS_IN_NOTICE = 3

/** 序号最多念几个，超出只说"N 章"（几十个念完，作者一行都读不完）。 */
const MAX_ORDINALS_IN_NOTICE = 6

/**
 * 显示序号列表 → `第1、3章`；太长则 `第1、3、5、6、8、9等 9 章`。
 *
 * 入参必须是 `order`（后端那两个列表交的就是它），**不是身份号 `chapter_no`** ——
 * 「第N章」这个句式只许配 order。
 */
function chapterOrderList(orders: number[]): string {
  const head = orders.slice(0, MAX_ORDINALS_IN_NOTICE)
  const ordinals = head.join('、')
  if (orders.length > head.length) return `第${ordinals}等 ${orders.length} 章`
  return `第${ordinals}章`
}

function nonEmptySpots(spots: string[]): string[] {
  return spots.filter((s) => typeof s === 'string' && s.trim().length > 0)
}

/** 这一份回执里，"没有任何东西可报"是不是唯一的事实。 */
function nothingHappened(receipt: PunctuationReceipt): boolean {
  return (
    receipt.converted_pairs === 0 &&
    receipt.uncertain === 0 &&
    receipt.blocked_by_pending.length === 0
  )
}

/**
 * 跑完一次要念给作者的那句话。
 *
 * 各段用 `；` 相接，顺序固定：先说转了多少，再说没动的地方，最后说整章跳过的与失败的 ——
 * 作者扫一眼就知道下一步该做什么（清账 / 去那几段看一眼 / 再来一次）。
 */
export function punctuationNotice(receipt: PunctuationReceipt): string {
  const parts: string[] = []

  if (receipt.converted_pairs > 0) {
    parts.push(`转了 ${receipt.converted_pairs} 对引号`)
  } else if (!nothingHappened(receipt)) {
    // 有别的可报却没转任何一对：这一句先说清"这一次一个字都没换"，
    // 否则后半句"3 处判不准没动"会被读成"那 3 处之外都转好了"
    parts.push('没有转任何引号')
  } else {
    parts.push('全书引号形状本来就一致，一个字没动')
  }

  if (receipt.uncertain > 0) {
    const spots = nonEmptySpots(receipt.uncertain_spots)
    if (spots.length === 0) {
      // 后端只给了数没给位置（旧回执/被截断）：数照样念，不许因此把这一整段咽掉
      parts.push(`${receipt.uncertain} 处判不准没动`)
    } else {
      const shown = spots.slice(0, MAX_SPOTS_IN_NOTICE).join('；')
      const rest =
        spots.length > MAX_SPOTS_IN_NOTICE ? `；等 ${spots.length} 个位置` : ''
      parts.push(`${receipt.uncertain} 处判不准没动：${shown}${rest}`)
    }
  }

  if (receipt.blocked_by_pending.length > 0) {
    const n = receipt.blocked_by_pending.length
    parts.push(
      `${n} 章因为你还有没处置的 AI 改动，跳过了（${chapterOrderList(
        receipt.blocked_by_pending
      )}），先清账再来一次`
    )
  }

  if (receipt.errors.length > 0) {
    const n = receipt.errors.length
    parts.push(`${n} 章没处理成（${chapterOrderList(receipt.errors)}）`)
  }

  return parts.join('；')
}

/**
 * 屏幕上这一章要不要从磁盘重读。
 *
 * 判据只有一条：这一章在 `changed_chapters` 里（正文真的被改写过）。一字未动的章不需要
 * 重读 —— 重读会推进保存基线，把"我看过磁盘这一版"这个事实推到一次根本没发生的改动上。
 *
 * `currentChapterNo` 是**章号**（`chapter_no`，后端那个不可复用的身份），不是显示序号
 * `order`：挪过章、删过章之后两者会长期错开，拿 `order` 去比就会重读错章。
 * 传 `null` / `undefined`（这一格拿不到）就是"不知道"：不重读 —— 屏幕上那份稿子与磁盘的
 * 分叉另有基线校验兜着（保存时 409 `external_modification` 会拦下来问作者），
 * 这一层不许替作者猜"你看的这一章大概就是第 N 章"。
 */
export function punctuationShouldReload(
  receipt: PunctuationReceipt,
  currentChapterNo: number | null | undefined
): boolean {
  if (currentChapterNo === null || currentChapterNo === undefined) return false
  return receipt.changed_chapters.includes(currentChapterNo)
}

/** 重读那一下的三种下落（调用方只能报这三种之一，没有"没做"这一档 —— 那一档不需要说话）。 */
export type PunctuationReloadState = 'reloaded' | 'held' | 'failed'

/**
 * 重读那一下之后补在句子后面的半句。
 *
 * 三种下落必须分开说：`held` 是**作者手上有没保存的字**，我们绝不用磁盘那份覆盖屏幕
 * （那才是真丢稿），所以这里给的是"先落盘再看新形状"；`failed` 是重读没成，屏幕上还是
 * 旧字形，作者得知道"界面上看到的不是盘上现在这份"。
 */
export function punctuationReloadNote(state: PunctuationReloadState): string {
  if (state === 'held') return '这一章你还有没保存的改动，先 ⌘S 再看新形状'
  if (state === 'failed') return '这一章没能从磁盘重读，屏幕上还是旧字形'
  return '屏幕上这一章已经换成磁盘那份'
}
