/**
 * 对话左边缘那条「我都在哪儿说过话」的导航（Trae 式）—— 纯函数那一半。
 *
 * 它解决的具体问题：一轮对话能长到几十屏，作者想回头找"我第三句让他改的是什么"，
 * 只有滚轮一条路，而滚过头就不知道自己在哪。导航条把**作者说过的每一句**摆成一列
 * 刻度，点一下就落到那一轮的开头。
 *
 * 为什么判据住在这里而不是组件里：`npm run test:lib` 只跑 `src/lib/*.test.ts`
 * （`.tsx` 要起 DOM，这一族的两个错法都是静默的，测不动就等于没守）——
 * · 漏掉 `unclaimed`（当时没人接住的那几句）：它们在屏幕上明明占着一格，
 *   导航里却找不到，作者会以为那句话根本没发出去；
 * · 把作废轮的那句当成正常的：它确实还在屏幕上（记录一字未少），
 *   但模型已经读不到它了 —— 列表里必须带着这个区别，不然作者照它去问会得到"查无此轮"。
 *
 * ⚠️ 这里只**摊平与判位**，不碰 DOM：位置由 `ChatNavRail` 量、滚动由它做。
 */

/** 导航只需要 `TurnView` 的这三格（结构化类型：不必为了测试造一整条 TurnView）。 */
export interface ChatNavTurn {
  turn: number
  user_text: string
  voided: boolean
}

/** 同上，只取 `UnclaimedUserMessage` 的两格。 */
export interface ChatNavUnclaimed {
  seq: number
  text: string
}

/** 导航条上的一格 = 作者说过的一句话。 */
export interface ChatNavItem {
  /** 与 DOM 上 `data-chat-nav` 逐字相同，滚动定位靠它配对（不是靠下标：下标会漂） */
  key: string
  /** 列表里显示的那一句（折叠成一行、截断过） */
  preview: string
  /** 作者原本的整句（悬停用）：列表里那一行被 `preview` 截过一次、还要被 CSS ellipsis 再截一次，
      悬停再给同一个 `preview` 就等于没给 —— 作者看到的还是那半句。 */
  full: string
  /** `turn` = 某一轮的开场白；`unclaimed` = 当时没人接住的那一句 */
  kind: 'turn' | 'unclaimed'
  /** 这一轮已被作者撤回：记录还在屏幕上，但模型不再记得它 */
  voided: boolean
}

/** 列表里一行最多留多少个字（再长就截断：导航是索引，不是正文）。 */
export const CHAT_NAV_PREVIEW_MAX = 46

/**
 * 一句话 → 导航列表里那一行。
 *
 * 折叠所有空白（换行、连续空格）成单个空格：列表是一行一行的，留着换行会把
 * 一条消息撑成好几行高，几条之后列表就看不完了。
 * 截断按**字素**（grapheme）而不是 `slice`：`slice` 会从中间劈开一个 emoji，
 * 屏幕上留下半格方块（一个环回代理项）。`Intl.Segmenter` 是这条判据唯一
 * 说得准的尺子；老运行时不支持时退回按码点切 —— 那也远好过切在代理对中间。
 */
export function chatNavPreview(text: string, max = CHAT_NAV_PREVIEW_MAX): string {
  const flat = String(text ?? '').replace(/\s+/g, ' ').trim()
  if (!flat) return ''
  const units = splitGraphemes(flat)
  return units.length > max ? `${units.slice(0, max).join('')}…` : flat
}

type GraphemeSegmenter = { segment(input: string): Iterable<{ segment: string }> }

/**
 * 按"人眼看到的一个字"切。
 *
 * `Intl.Segmenter` 不在 tsconfig 的 ES2020 lib 里（运行时有，Node 18+ / Chromium 都支持），
 * 所以这里只声明用到的那一格，不做 `any`（那会让整个 `Intl` 失去类型）。
 */
function splitGraphemes(text: string): string[] {
  const Segmenter = (Intl as unknown as {
    Segmenter?: new (
      locale?: string,
      options?: { granularity: 'grapheme' },
    ) => GraphemeSegmenter
  }).Segmenter
  if (Segmenter) {
    const segmenter = new Segmenter('zh', { granularity: 'grapheme' })
    return Array.from(segmenter.segment(text), (part) => part.segment)
  }
  return Array.from(text)
}

/**
 * 把投影摊成导航项（按屏幕上的顺序：先是各轮，后是没人接住的那几句）。
 *
 * 空白的输入不进列表：那种"消息"没有可读的内容，占一格只会让作者点过去看见一片空。
 */
export function buildChatNavItems(
  turns: readonly ChatNavTurn[],
  unclaimed: readonly ChatNavUnclaimed[] = [],
): ChatNavItem[] {
  const items: ChatNavItem[] = []
  for (const turn of turns) {
    const preview = chatNavPreview(turn.user_text)
    if (!preview) continue
    items.push({
      key: `turn:${turn.turn}`,
      preview,
      full: turn.user_text,
      kind: 'turn',
      voided: !!turn.voided,
    })
  }
  for (const message of unclaimed) {
    const preview = chatNavPreview(message.text)
    if (!preview) continue
    items.push({
      key: `unclaimed:${message.seq}`,
      preview,
      full: message.text,
      kind: 'unclaimed',
      voided: false,
    })
  }
  return items
}

/**
 * 现在滚到第几项（`offsets` 与导航项一一对应，是**滚动内容坐标系**里的上沿）。
 *
 * 取"上沿已经越过视口顶部那一档里的最后一个"——`lead` 是留给容器顶部内边距的余量，
 * 不然刚跳过去的那一项会被判成"还没到"，高亮落在前一项上。
 * 全部还没到（例如滚在最顶上而第一项有上边距）→ 返回 `0`：一支空高亮看着像坏了。
 */
export function activeNavIndex(
  offsets: readonly number[],
  scrollTop: number,
  lead = 24,
): number {
  let found = -1
  for (let i = 0; i < offsets.length; i += 1) {
    const top = offsets[i]
    if (!Number.isFinite(top)) continue
    if (top - lead <= scrollTop) {
      found = i
    } else {
      break
    }
  }
  return found === -1 && offsets.length > 0 ? 0 : found
}
