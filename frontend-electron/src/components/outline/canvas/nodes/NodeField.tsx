/**
 * 视图层 · 一格可编辑的文本
 *
 * 这一只文件里**一个判断都没有**：格名与中文名从 props 来（产地是调用方交的那份 schema），
 * 它唯一的活是把这一格的文本显示出来，并把"作者改完了"这件事原样递回去。
 *
 * 三处做法各有理由，它们不是抄来的惯例：
 *
 * · **只在挂载时写一次初值**（`seeded`）。焦点在这一格里时，Store 的重新读数**不许**覆盖
 *   作者正在敲的那一句 —— 每帧拿数据覆写 `innerText` 会把光标弹回开头，
 *   而那在作者看来就是"我打的字自己乱了"。挂载之后这个 DOM 就是这一格的显示真相。
 * · **一次失焦 = 一条命令**。提交只发生在 `onBlur`：每敲一个字就往撤销栈塞一条，
 *   ⌘Z 会先退回到三个标点之前 —— 那 useless 到没人会用。
 * · **提交时原文与现值一样也要抹一次**。浏览器会在回车之后自己补一个空行，
 *   不抹掉的话下一次重绘就多一行（那是"写进去的和读回来的不是同一件东西"那一族，
 *   这次丢的是一个换行）。
 *
 * ⚠️ 读回来自 `engine/editableText.ts`（用 `innerText` 不用 `textContent`），那只文件是这一处
 * 唯一能信的形状；在这里另写一遍就会有一处丢换行。
 */
import { useRef } from 'react'

import { readEditable } from '../engine/editableText.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

/**
 * 这一格写了多少字：**空白与换行都不算**。
 * 中文作者说"这格三百字"指的是笔画的个数，把换行与空格数进去会让读数比体感大一截 ——
 * 而挂这个数是为了帮他决定"这格还欠多少"，差二十字就得看着像差二十字。
 */
function charCount(text: string): number {
  return text.replace(/\s+/g, '').length
}

interface NodeFieldProps {
  cellKey: string
  /** 中文名（来自 schema，不是这里拼的）。空串 = 这一格不挂牌照（横道自己那一张就是牌照）。 */
  label: string
  text: string
  collapsed: boolean
  readOnly: boolean
  /**
   * 版面。`cell`（缺省）= 一格正文，前面挂中文名；`title` = 摆在头部的标题：
   * 不挂牌照，那三个字改成**空着时的占位**（不写出来作者看不出这一处能打字）。
   *
   * ⚠️ 两种版面**共用同一套落盘时机**（失焦提交、挂载时写一次初值）：
   * 为标题另写一只输入框，就会有两套"什么时候写进大纲"的规矩。
   */
  variant?: 'cell' | 'title'
  /**
   * 刚摆出来就要在这一格里打字（新建一条标签：作者下一步就是改名）。
   *
   * ⚠️ 只在**挂载那一次**生效：焦点已经在这儿时不许再抢（反复 `focus()` 会把光标弹回开头）。
   * 里面预填的那句话是**给作者改掉**的，所以连着把整格选起来 —— 否则他还得先手动删一遍。
   */
  focused?: boolean
  /**
   * 格名右边挂不挂字数（长文格才挂）。
   *
   * 只在抽屉那一侧开：卡上是预览，字数对扫图的人是噪声；
   * 而在逐格改稿时，"这一格写了多少字"是作者自己要看的一读数
   * （短到看不出深浅、长到爆出一页，都得靠它）。
   * 字数按**汉字个数**算（空白与换行不计）：中文作者说"这格三百字"时指的是这个。
   */
  showCount?: boolean
  /**
   * 这一格在填什么（一句人话，**来自调用方那份 schema**，不是这里编的）。
   *
   * 为什么值得占一行：界面上那些牌匾（「押」「出钩」「冲突形态」）说的是这套本体的行话，
   * 新作者看不出该往里填什么，那一格就恒空。作者定形是"编辑处常驻、卡上悬停"——
   * 常驻在这一只文件里（逐格改稿的那一屏），悬停在 `NodeCard` 那一侧。
   * 不传就一行都不画（不许留一行空灰字，那看起来像坏了）。
   */
  hint?: string
  /**
   * 查找命中：`'other'` = 这一格写着那几个字，`'current'` = 作者此刻停在这一处。
   * 不传就什么都不加。**高亮不许由视图层再猜一次"哪一格是标题"**（猜 = 第二个家）。
   */
  hit?: 'other' | 'current'
  messages?: CanvasMessages
  onEditStart: (editing: boolean) => void
  onCommit: (key: string, text: string) => void
}

export function NodeField(props: NodeFieldProps) {
  const {
    cellKey,
    label,
    text,
    collapsed,
    readOnly,
    variant = 'cell',
    focused,
    showCount,
    hint,
    hit,
    messages,
    onEditStart,
    onCommit,
  } = props
  const seeded = useRef(false)
  const isTitle = variant === 'title'

  // ⚠️ 键名只进 `data-cell`（那只 hook 用它定位某一格），**绝不进 `title`**：
  // `title` 是作者会看见的 —— 把 API 键名挂到界面上就是本仓批过好几轮的那处漏。
  const cls = ['oc-cell-text']
  if (isTitle) cls.push('oc-cell-title')
  if (!text) cls.push('oc-cell-blank')
  if (hit) cls.push('oc-cell-hit')
  if (hit === 'current') cls.push('oc-cell-hit-current')

  /* 两种版面共用这**同一只**可编辑的格子。这不是省几行：为抽屉那套版面另写一只输入框，
     就会长出第二套"什么时候写进大纲"的规矩（挂载写初值、失焦提交，两处都得各抄一遍）。 */
  const editable = (
    <span
      className={cls.join(' ')}
      data-cell={cellKey}
      // 空着时把"这一格还空着"直接画在格子里：占位不画，作者看不出这一块能下笔
      // （标题那一格拿格名当占位 —— 那一处该说的是"这里写名字"）。
      data-placeholder={isTitle ? label : t('node.blankCell', undefined, messages)}
      contentEditable={!readOnly}
      suppressContentEditableWarning
      ref={(el) => {
        if (!el || seeded.current) return
        seeded.current = true
        el.innerText = text
        if (!focused || readOnly) return
        el.focus({ preventScroll: true })
        if (!text) return
        const range = document.createRange()
        range.selectNodeContents(el)
        const selection = window.getSelection()
        selection?.removeAllRanges()
        selection?.addRange(range)
      }}
      onFocus={() => onEditStart(true)}
      onBlur={(event) => {
        onEditStart(false)
        const next = readEditable(event.currentTarget)
        if (next !== text) onCommit(cellKey, next)
        else event.currentTarget.innerText = text
      }}
    />
  )

  if (isTitle) {
    return (
      <p className="oc-cell oc-cell-title-row">
        {editable}
        {!text && !collapsed && (
          <span className="oc-sr-only">{t('node.blankCell', undefined, messages)}</span>
        )}
        {/* 头部那一格也把人话带上，但**只挂悬停**：这一处摆的是标题，
            再压一行灰字会把卡片名与正文之间的距离拆开（版面是一件事，不是第二处解释）。 */}
        {hint && <span className="oc-sr-only">{hint}</span>}
      </p>
    )
  }

  // 抽屉那一侧：格名与内容各占一行（原来挤在同一行，中文长格名后面跟一长段正文，
  // 眼睛要先跨过格名才知道这段是什么）。格名因此是"这一块的标题"，不再是行首的一个前缀。
  return (
    <p className="oc-cell oc-cell-field">
      <span className="oc-cell-head">
        {label && (
          <span className="oc-cell-label" title={hint || undefined}>
            {label}
          </span>
        )}
        {showCount && (
          <span className="oc-cell-count">
            {t('node.charCount', { n: charCount(text) }, messages)}
          </span>
        )}
      </span>
      {/* 格名下面那一行**常驻**的人话：作者定形「类似『押』这种文案要写清楚具体概念，
          对新人友好点」。常驻而不是悬停，是因为不知道那个词的人**不会想到去悬停**
          （与卡底那两枚"改成带字"同一个理由）。收起那一侧不画，交给卡上的悬停。 */}
      {hint && !collapsed && <span className="oc-cell-hint">{hint}</span>}
      {editable}
      {!text && !collapsed && (
        <span className="oc-sr-only">{t('node.blankCell', undefined, messages)}</span>
      )}
    </p>
  )
}
