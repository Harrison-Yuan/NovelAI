/**
 * 未处置改动的编辑器内联渲染 —— AI 改的字就长在正文里，这里只负责"看得见、点得动"
 *
 * 先说方向，因为这一整块的每一个字色都取决于它，读反一次就会画出一个
 * "指着没变的字说这里变了"的界面：
 *
 * · AI 对已有章节的每一笔改动**当场落盘**。所以此刻正文里躺着的那些字是 `landed`
 *   （AI 改成的），而不是"等着被写进去的新文"。它不再是 guest，它是正文本尊 ——
 *   把它划成"将被删掉的旧稿"是撒谎，把它挂在 widget 里更是无中生有。
 * · `original`（改前的原文）**已经不在文档里了**，作者点「撤销」才会把它换回来。
 *   它只能出现在 widget 里，作为"这处原本长这样"的凭据。
 * · 于是两个角色与旧实现正好对调：就地高亮打在 `landed` 上（它就是被 AI 改过的那些字），
 *   widget 里给作者看 `original`。字级增量的 `+` 也必然落在 `landed` 上 ——
 *   作者是先在稿子里认出"改在这几个字"，才谈得上决定采纳还是撤销。
 * · 两个动作的落点也不同：「采纳」只销账（正文一个字不动），「撤销」要写盘。
 *   名字与方向最危险的那一层在存储侧 —— 后端那份 hunk 是**撤销方向**的
 *   （它的 old 是现文、new 是撤销目标），视图层已按作者视角改名成 landed/original
 *   才外送。前端读到的这一层，landed 才是此刻正文里的字。
 *
 * 为什么不做成弹窗：弹窗把"改了什么"搬到另一个地方，作者要在"文章"和"改动"之间
 * 来回跳，而改动是否合适恰恰取决于上下文（这一段的语气、上一段留的钩子）。
 *
 * 关键实现约束：
 *
 * 1. **widget 里的原文不是文档内容。** `original` 不在 ProseMirror 的 doc 里。
 *    所以字数统计、复制、自动保存看到的都是正文那份 —— 这是对的：那些字确实已经在稿子里。
 *    反过来，绝不允许把 `original` 写进 doc：那会在作者还没点撤销时就把正文改回去。
 *
 * 2. **位置按内容解析，不按段落序号。** 拿 `landed` 的段落文本去和文档中各块的
 *    textContent 对，因为：编号会漂（用户在段首敲一个字就把整章的 markdown 结构挪位），
 *    而段落文本本身就是锚。AI 删掉的那一处（`landed` 为空）正文里没有字可对，
 *    只能靠 `anchor`（现正文里紧邻其前的那一段）定位。与后端的定位同一套逻辑。
 *
 * 3. **每次 docChanged 都重解析。** 作者在一处高亮里敲一个字，那段就不再是 AI 改成的
 *    那几个字了 —— 继续标它等于说"这里还是那一版"，而它已经不是。这一条在新语义下
 *    比旧语义更要紧：旧语义里"未保留的绿字"本来就配不上正文，新语义里被改掉的那一处
 *    后端已经把它从账上摘走（退不回去了），界面必须跟着把它收掉。
 *
 * 4. **widget 与正文同款排版，增量只标在字上。** widget 里不许出现任何挪动文字的声明；
 *    差别只落在那几个字（底色 + 下划线）。一整片色等于"改动有个形状"，
 *    一小截下划线才是"改在这几个字"。
 */

import { Plugin, PluginKey } from 'prosemirror-state'
import type { Transaction } from 'prosemirror-state'
import { Decoration, DecorationSet } from 'prosemirror-view'
import type { EditorView } from 'prosemirror-view'
import type { InlineHunk } from '@/api/project.api'

/** 文档根节点类型。从 EditorView 派生，避免为 prosemirror-model 另配一条 alias。 */
type Doc = EditorView['state']['doc']

const MAX_ANCHOR_HINT = 34

interface Block {
    from: number
    to: number
    text: string
}

/** 一处改动在文档里的落点：整段区间 + 与 landed 逐段对上号的那些块 */
interface HunkSpan {
    from: number
    to: number
    /** 只在"一段对一块"对得准时才有内容：字级增量靠它换算位置 */
    paired: { block: Block; landed: string; original: string }[]
}

export interface ProposalPluginState {
    hunks: InlineHunk[]
    current: string | null
    decorations: DecorationSet
    /** 每处改动解析到的文档区间，供「跳到下一处」滚动定位 */
    ranges: Record<string, { from: number; to: number }>
}

export const proposalKey = new PluginKey<ProposalPluginState>('novelaiProposal')

/** 折叠一切空白后比对（全角空格 U+3000 也在 \s 内，正文首行缩进不会碍事） */
const norm = (s: string) => (s || '').replace(/\s+/g, '')

/**
 * 顶层文本块（段落）列表。H1 标题不在编辑器里，所以第一个块就是正文第一段。
 */
function topBlocks(doc: Doc): Block[] {
    const blocks: Block[] = []
    doc.forEach((node, pos) => {
        if (node.isTextblock) {
            blocks.push({ from: pos + 1, to: pos + node.nodeSize - 1, text: node.textContent })
        }
    })
    return blocks
}

/** 块内"归一化下标 → 原始下标"的表：折叠空白之后还能把位置换算回文档 */
function flatMap(block: Block): { flat: string; map: number[] } {
    const flat: string[] = []
    const map: number[] = []
    for (let i = 0; i < block.text.length; i++) {
        const ch = block.text[i].replace(/\s+/g, '')
        if (!ch) continue
        flat.push(ch)
        map.push(i)
    }
    return { flat: flat.join(''), map }
}

/**
 * 在一块之内按"忽略空白"找出 target 的字符区间，并给出它在块内归一化串里的起点。
 *
 * 为什么要精确到字而不是整段：改一个词却把整段上色，读起来等于"这段是 AI 写的"，
 * 作者会去核对一个根本没有的改动。`at` 一并交出去，是因为字级增量还要在 target 内部
 * 再往前挪几个字（见 `diffSpan`）—— 没有这张换算表就只能整段涂。
 */
function locateInBlock(
    block: Block,
    target: string
): { from: number; to: number; at: number; map: number[] } | null {
    const wanted = norm(target)
    if (!wanted) return null

    const { flat, map } = flatMap(block)
    const at = flat.indexOf(wanted)
    if (at < 0) return null
    const startRaw = map[at]
    const endRaw = map[at + wanted.length - 1]
    return { from: block.from + startRaw, to: block.from + endRaw + 1, at, map }
}

/**
 * 解析一处改动落在文档的哪些区间；解析不到返回 null（该处不做内联展示）。
 *
 * ⚠️ 拿去和文档比对的是 **`landed`**：此刻正文里就是这几个字。旧实现这里对的是
 * 存储层的 `old`（那是"磁盘上那份"，当时等于原文），名字换了、要对着正文找这件事没换，
 * 但**含义整个翻了** —— 照名字读会以为该拿 `original` 去定位，那样画出来的高亮
 * 会停在作者从没见过的段落上（或者一处都对不上、什么都不显示）。
 */
function resolveHunk(hunk: InlineHunk, blocks: Block[]): HunkSpan | null {
    if (!hunk.landed.length) {
        // AI 把那段删掉了：正文里没有可标的字，挂在锚点段之后（撤销就是插回这里）
        if (!hunk.anchor) {
            return blocks.length ? { from: blocks[0].from, to: blocks[0].from, paired: [] } : null
        }
        const at = blocks.findIndex((b) => norm(b.text) === norm(hunk.anchor))
        return at < 0 ? null : { from: blocks[at].to, to: blocks[at].to, paired: [] }
    }

    // 先看 landed 各段能不能逐个对上连续的块（严格相等）—— 对得准时才谈字级增量
    const exact = hunk.landed.map(norm)
    for (let i = 0; i + exact.length <= blocks.length; i++) {
        if (blocks.slice(i, i + exact.length).every((b, k) => norm(b.text) === exact[k])) {
            const paired =
                hunk.original.length === hunk.landed.length
                    ? hunk.landed.map((landed, k) => ({
                          block: blocks[i + k],
                          landed,
                          original: hunk.original[k],
                      }))
                    : []
            return {
                from: blocks[i].from,
                to: blocks[i + exact.length - 1].to,
                paired,
            }
        }
    }

    // 退化：TipTap 可能把源文件里的多行段合成一块，逐块子串匹配。
    // 这条路不产出 paired：段落都不一对一是猜的，猜错的代价是下划线指着没变的字。
    const first = hunk.landed[0]
    for (const b of blocks) {
        const span = locateInBlock(b, first)
        if (span) {
            let to = span.to
            for (const rest of hunk.landed.slice(1)) {
                const next = blocks.find((x) => x.from > span.from && norm(x.text).includes(norm(rest)))
                if (next) to = Math.max(to, next.to)
            }
            return { from: span.from, to, paired: [] }
        }
    }
    return null
}

function truncate(text: string) {
    return text.length > MAX_ANCHOR_HINT ? `${text.slice(0, MAX_ANCHOR_HINT)}…` : text
}

/**
 * 展示层的字级差异：剥掉公共前缀与公共后缀，中间那段就是"真正变了的字"。
 *
 * 方向跟着账本翻过来：base 取 `original`（作者已经看不到的那版），被比较的取
 * `landed`（此刻正文里的字），于是返回的 `changed` 是 **landed 的一个连续切片**，
 * `+` 只能落在 landed 身上。反着传就会把没变的字标成"改过的"，而那是作者自己写的句子。
 *
 * 它只决定下划线落在哪几个字上，不决定写盘内容 —— 撤销时换回去的永远是整段
 * `original`。所以这不算"第二套 diff"：段落级那一套（哪一段被换、算错就意味着
 * 作者点的可能不是他看到的那一处）的权威留在后端，这里连一份数据都不新增，也不进接口。
 *
 * 刻意不用 LCS 求全局最优：它会把"他很伤心"改成"他非常伤心"算成几处零散跳字，
 * 看着像噪声。前后缀剥离给出的是**一整块连续**的改动区间，恰好对应 AI 实际做的那个
 * 动作（中间插一句、把某个词换掉）。
 *
 * 按码点比而不是按 UTF-16 单元：否则边界可能停在半个 emoji 上。
 */
function diffSpan(base: string, text: string): { keep: string; changed: string } | null {
    if (!base) return null // 没有原文可比（AI 新增）：整段都是新写的，底色已经说完
    const b = Array.from(base)
    const t = Array.from(text)
    const maxPrefix = Math.min(b.length, t.length)
    let p = 0
    while (p < maxPrefix && b[p] === t[p]) p += 1
    const maxSuffix = Math.min(b.length - p, t.length - p)
    let s = 0
    while (s < maxSuffix && b[b.length - 1 - s] === t[t.length - 1 - s]) s += 1
    const changed = t.slice(p, t.length - s).join('')
    if (!changed) return null
    return { keep: t.slice(0, p).join(''), changed }
}

/**
 * 把 landed 里"真正变了的那几个字"换算成文档区间。
 *
 * 换算只走块内那张归一化下标表：正文里的空格/全角缩进与 landed 不一致是常态，
 * 拿 raw 长度直接加会错位，错位的下划线比没有下划线更糟 —— 它指着别的字说"这里变了"。
 * 任何一步对不上就什么都不画（整段 landed 已经带了底色，那是这一处改动的下限）。
 */
function addMarkFor(paired: { block: Block; landed: string; original: string }): {
    from: number
    to: number
} | null {
    const span = diffSpan(paired.original, paired.landed)
    if (!span) return null
    const loc = locateInBlock(paired.block, paired.landed)
    if (!loc) return null

    const start = loc.at + norm(span.keep).length
    const end = start + norm(span.changed).length - 1
    if (start < 0 || end >= loc.map.length) return null
    // 改动铺满整段（例如 landed 与块同宽且一个字符都没留住）时不再叠一层：
    // 那时那一圈底色和这一层是同一个矩形，多画一遍只是把颜色加深一档
    if (norm(span.changed).length >= norm(paired.landed).length) return null

    return { from: paired.block.from + loc.map[start], to: paired.block.from + loc.map[end] + 1 }
}

/**
 * 图标按钮（叉 = 撤销 / 对勾 = 采纳，摆序固定为「撤销在左、采纳在右」）。
 *
 * 手写 SVG 而不是引 lucide-react：这是一段原生 DOM（widget 会被 ProseMirror 反复
 * 重建），挂 React 组件会和视图生命周期打架。path 数据取自 lucide 的同名图标。
 *
 * 文案（「采纳」/「撤销」）不是靠 title 浮出来，而是长在按钮里、平时被 `.proposal-fold`
 * 横向裁掉，移入才推开（动效与顶栏「全部撤销 / 全部采纳」同一份产地）。
 * 因此**不再设 title**：那句话已经在按钮上了，再挂一层原生 tooltip 就是同两句话的
 * 两个产地，而且 tooltip 要停一下才出现、推开只要 0.26s。
 */
function iconButton(d: string, label: string, cls: string, handler: () => void): HTMLElement {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.className = `proposal-btn proposal-fold ${cls}`
    // 折叠态里屏幕上没有这句话，可访问名得照样在（读屏与 `aria-label` 不吃 CSS）
    btn.setAttribute('aria-label', label)
    // mousedown 上 preventDefault：否则点击会把焦点抢走并改变选区，
    // 编辑器随即触发一次 selectionUpdate，看起来像"点了一下光标乱跳"。
    btn.addEventListener('mousedown', (e) => e.preventDefault())
    btn.addEventListener('click', handler)

    const slot = document.createElement('span')
    slot.className = 'proposal-fold-icon'
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    svg.setAttribute('viewBox', '0 0 24 24')
    svg.setAttribute('fill', 'none')
    svg.setAttribute('stroke', 'currentColor')
    svg.setAttribute('stroke-width', '2.5')
    svg.setAttribute('stroke-linecap', 'round')
    svg.setAttribute('stroke-linejoin', 'round')
    svg.setAttribute('aria-hidden', 'true')
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path')
    path.setAttribute('d', d)
    svg.appendChild(path)
    slot.appendChild(svg)
    btn.appendChild(slot)

    const text = document.createElement('span')
    text.className = 'proposal-fold-label'
    text.textContent = label
    btn.appendChild(text)
    return btn
}

const ICON_CHECK = 'M20 6 9 17l-5-5'
const ICON_X = 'M18 6 6 18M6 6l12 12'

/** 三种 kind 各自那句"这里发生了什么"。措辞不许暗示改动还没生效。 */
function noteFor(hunk: InlineHunk): string {
    if (hunk.kind === 'insert') return '新增一段 · 这里原本没有文字'
    if (hunk.kind === 'delete') return '这里原本有下面这段 · 撤销可恢复'
    return '改前的原文 · 撤销就变回它'
}

/**
 * widget：改前的原文 + 一对「撤销 / 采纳」。
 *
 * 用原生 DOM 而不是 React 挂载：widget 会被 ProseMirror 反复重建，
 * 每建一次就起一个 React 根的话，事件与渲染时机都会和编辑器视图打架。
 */
function buildWidget(
    hunk: InlineHunk,
    onSettle: (h: InlineHunk) => void,
    onRevert: (h: InlineHunk) => void,
    isCurrent: boolean
): HTMLElement {
    const wrap = document.createElement('div')
    wrap.className = 'proposal-widget'
    if (isCurrent) wrap.classList.add('proposal-widget-current')
    wrap.dataset.proposalKey = hunk.key
    // 必须关掉 contenteditable：widget 的 DOM 挂在编辑器的 contenteditable 区域里，
    // 不关的话用户点中原文直接打字，浏览器会把它写进这块 DOM，
    // ProseMirror 的 observer 再把它当正文吸收 —— 于是一段"作者从没撤销过的旧稿"
    // 悄悄进了文档，而且字数、复制、保存全都算它。
    wrap.setAttribute('contenteditable', 'false')

    // 说明行摆在原文**上面**：它是这块原文的标题，回答的是"这段不在正文里的字是什么"。
    // AI 新增的那一处没有原文可看，这一行就是"为什么这里没有旧文可对"的答案 ——
    // 不写清楚，作者看到的就是"该出现的旧文不见了"，第一反应是渲染坏了。
    const note = document.createElement('div')
    note.className = `proposal-note${hunk.kind === 'insert' ? '' : ' proposal-note-del'}`
    note.textContent = noteFor(hunk)
    wrap.appendChild(note)

    if (hunk.original.length) {
        const body = document.createElement('div')
        body.className = 'proposal-original'
        // 字级增量不画在这里：`+` 属于 landed（作者新看到的那几个字），
        // 而 landed 就在正文原位，由就地高亮那层负责（见 addMarkFor）。
        hunk.original.forEach((para) => {
            const p = document.createElement('p')
            p.className = 'proposal-original-para'
            p.textContent = para
            body.appendChild(p)
        })
        wrap.appendChild(body)
    }

    const bar = document.createElement('div')
    bar.className = 'proposal-bar'

    const label = document.createElement('span')
    label.className = 'proposal-label'
    const kindText =
        hunk.kind === 'insert' ? 'AI 新增' : hunk.kind === 'delete' ? 'AI 删除' : 'AI 改写'
    const rest = hunk.proposalSize - 1
    label.textContent =
        hunk.kind === 'insert' && hunk.anchor
            ? `${kindText} · 接在「${truncate(hunk.anchor)}」之后`
            : `${kindText} · 这份账还剩 ${rest} 处`
    bar.appendChild(label)

    const spacer = document.createElement('span')
    spacer.className = 'proposal-bar-spacer'
    bar.appendChild(spacer)

    // 摆序定死为「撤销在左、采纳在右」，与顶栏那一对同一朝向：
    // 采纳是这一族的默认出口（正文一个字都不写），所以它占右手那颗；
    // 撤销要写盘，摆在左手、用中性底色，鼠标一路往右划过去不会先撞上它。
    // 标签只写两个字：这一对长在**那一处**的 widget 里，上面那行说明已经写着
    // "改前的原文 · 撤销就变回它"，再补"这处改动"四个字是把同一句话数一遍。
    bar.appendChild(
        iconButton(ICON_X, '撤销', 'proposal-btn-revert', () => onRevert(hunk))
    )
    bar.appendChild(
        iconButton(ICON_CHECK, '采纳', 'proposal-btn-settle', () => onSettle(hunk))
    )
    wrap.appendChild(bar)

    return wrap
}

function buildDecorations(
    doc: Doc,
    hunks: InlineHunk[],
    current: string | null,
    onSettle: (h: InlineHunk) => void,
    onRevert: (h: InlineHunk) => void
): { decorations: DecorationSet; ranges: Record<string, { from: number; to: number }> } {
    if (hunks.length === 0) {
        return { decorations: DecorationSet.empty, ranges: {} }
    }

    const blocks = topBlocks(doc)
    const decorations: Decoration[] = []
    const ranges: Record<string, { from: number; to: number }> = {}

    for (const hunk of hunks) {
        const span = resolveHunk(hunk, blocks)
        if (!span) continue
        // 只留区间：`paired` 里夹着块节点，没必要让插件状态长期攥着文档节点
        ranges[hunk.key] = { from: span.from, to: span.to }

        // 就地高亮打在 landed 上。**不能**画成"划掉的旧稿"：这些字就是正文本尊，
        // 作者此刻读到的、复制走的、字数统计算进去的都是它们；划掉等于告诉他
        // "这一段马上要没了"，而那正是他点「撤销」之后才会发生的事。
        // 逐块加：inline decoration 跨块时表现不如分块稳定，而分块的视觉效果本来就是一致的。
        if (hunk.landed.length && span.to > span.from) {
            for (const b of blocks) {
                const from = Math.max(b.from, span.from)
                const to = Math.min(b.to, span.to)
                if (to > from) {
                    decorations.push(
                        Decoration.inline(from, to, {
                            class: `proposal-landed${current === hunk.key ? ' proposal-landed-current' : ''}`,
                        })
                    )
                }
            }
            // 增量层叠在上面：整段有底色只说"这一处被动过"，那几个字才说"动在哪里"
            for (const paired of span.paired) {
                const mark = addMarkFor(paired)
                if (mark) decorations.push(Decoration.inline(mark.from, mark.to, { class: 'proposal-diff-add' }))
            }
        }

        decorations.push(
            Decoration.widget(
                span.to,
                () => buildWidget(hunk, onSettle, onRevert, current === hunk.key),
                {
                    side: 1,
                    block: true,
                    // editable:false 与 DOM 上的 contenteditable=false 是一对：
                    // 后者拦住浏览器输入，前者让 PM 的 observer 明确忽略这块的变动，
                    // 少一个都会把"widget 里那份旧稿"当成用户编辑吸进正文。
                    editable: false,
                    key: `proposal-${hunk.key}`,
                }
            )
        )
    }

    return { decorations: DecorationSet.create(doc, decorations), ranges }
}

/**
 * 注册用的插件工厂。回调在创建时注入（走 zustand getState 取当前账目与章节，
 * 因此不需要随 React 生命周期重建插件）。
 */
export function createProposalPlugin(handlers: {
    /** 采纳这一处：不写盘，只销账 */
    onSettle: (h: InlineHunk) => void
    /** 撤销这一处：把那几个字换回原文，会写盘 */
    onRevert: (h: InlineHunk) => void
}) {
    return new Plugin<ProposalPluginState>({
        key: proposalKey,
        state: {
            init(): ProposalPluginState {
                return { hunks: [], current: null, decorations: DecorationSet.empty, ranges: {} }
            },
            apply(tr: Transaction, old: ProposalPluginState): ProposalPluginState {
                const hunksMeta = tr.getMeta('proposalHunks') as InlineHunk[] | undefined
                const currentMeta = tr.getMeta('proposalCurrent') as
                    | string
                    | null
                    | undefined
                const hunks = hunksMeta ?? old.hunks
                const current = currentMeta === undefined ? old.current : currentMeta

                // 只有"账变了/当前定位变了/正文变了"才重解析。
                // 正文一变就重解析是刻意的：作者在某一处高亮里敲一个字，
                // 那段就不再是 AI 改成的那几个字了，继续标它等于撒谎。
                if (hunks === old.hunks && current === old.current && !tr.docChanged) {
                    return old
                }
                if (hunks.length === 0) {
                    return { hunks, current, decorations: DecorationSet.empty, ranges: {} }
                }

                const { decorations, ranges } = buildDecorations(
                    tr.doc,
                    hunks,
                    current,
                    handlers.onSettle,
                    handlers.onRevert
                )
                return { hunks, current, decorations, ranges }
            },
        },
        props: {
            decorations(state) {
                return proposalKey.getState(state)?.decorations
            },
        },
    })
}

/** 把一批未处置改动推进插件并触发重解析（preventSave：这只是渲染，没动正文） */
export function dispatchProposals(
    view: EditorView,
    hunks: InlineHunk[],
    current?: string | null
) {
    let tr = view.state.tr.setMeta('proposalHunks', hunks).setMeta('preventSave', true)
    if (current !== undefined) tr = tr.setMeta('proposalCurrent', current)
    view.dispatch(tr)
}
