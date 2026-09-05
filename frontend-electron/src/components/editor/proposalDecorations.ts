/**
 * 提案的编辑器内联渲染 —— AI 的改动直接长在正文里
 *
 * 为什么不是弹窗：弹窗把"改了什么"搬到另一个地方，读者要在"文章"和"改动"之间
 * 来回跳，而改动是否合适恰恰取决于上下文（这一段的语气、上一段留的钩子）。
 * 这里做的是：原文标红留在原位，新文紧跟在它下面，两者都在文章该在的位置上 ——
 * 读起来就是"改完的这一章"，不用脑内合并。
 *
 * 关键实现约束：
 *
 * 1. **新内容是 widget，不是文档内容。** 新文不在 ProseMirror 的 doc 里。
 *    所以字数统计、复制、自动保存看到的都还是原文 —— 用户点头之前改动确实不存在，
 *    如果它进了 doc，用户点✕之后还得反向删一遍，那才是丢稿的源头。
 *
 * 2. **位置按内容解析，不按段落序号。** 提案里的 old 段落文本拿去和文档中
 *    各块的 textContent 对，因为：编号会漂（用户在段首敲一个字就把整章的
 *    markdown 结构挪位），而段落文本本身就是锚。与后端 apply_hunks 同一套逻辑。
 *
 * 3. **每次 docChanged 都重解析。** 装饰的行号不会跟着用户的编辑自动走对 ——
 *    在一处改动里打字，那段就该不再是红色（它已经不是提案所指的那句话了）。
 *
 * 4. **预览块与正文同款排版，改动只标在字上。** 新文的字体、字号、行距、字色、
 *    首行缩进全部沿用编辑器那套规则，widget 里不许出现任何挪动文字的声明；
 *    差别只落在 diffParts 算出的那几个字上（底色 + 下划线）。
 *    一整片绿等于"改动有个形状"，一小截下划线才是"改在这几个字"。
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

/**
 * 在一块之内按"忽略空白"找出 old 段落 Precise 的字符区间。
 *
 * 为什么要精确到字而不是整段：改一个词却把整段标红，读起来等于"这段没了"，
 * 用户会去核对一个根本没有的改动。建一张 归一化下标 → 原始下标 的映射表，
 * 命中后再换算回去，红色就只盖住真正变了的那几个字。
 */
function spanInBlock(block: Block, target: string): { from: number; to: number } | null {
    const raw = block.text
    const wanted = norm(target)
    if (!wanted) return null

    if (raw.includes(target)) {
        const s = raw.indexOf(target)
        return { from: block.from + s, to: block.from + s + target.length }
    }

    const flat: string[] = []
    const map: number[] = []
    for (let i = 0; i < raw.length; i++) {
        const ch = raw[i].replace(/\s+/g, '')
        if (!ch) continue
        flat.push(ch)
        map.push(i)
    }
    const joined = flat.join('')
    const at = joined.indexOf(wanted)
    if (at < 0) return null
    const startRaw = map[at]
    const endRaw = map[at + wanted.length - 1]
    return { from: block.from + startRaw, to: block.from + endRaw + 1 }
}

/** 解析一处改动落在文档的哪些区间；解析不到返回 null（该处不做内联展示）。 */
function resolveHunk(hunk: InlineHunk, blocks: Block[]): { from: number; to: number } | null {
    if (!hunk.old.length) {
        // 纯插入：没有"旧文"可标，挂在锚点段之后
        if (!hunk.anchor) return blocks.length ? { from: blocks[0].from, to: blocks[0].from } : null
        const at = blocks.findIndex((b) => norm(b.text) === norm(hunk.anchor))
        return at < 0 ? null : { from: blocks[at].to, to: blocks[at].to }
    }

    // 先看 old 各段能不能逐个对上连续的块（严格相等）
    const exact = hunk.old.map(norm)
    for (let i = 0; i + exact.length <= blocks.length; i++) {
        if (blocks.slice(i, i + exact.length).every((b, k) => norm(b.text) === exact[k])) {
            return { from: blocks[i].from, to: blocks[i + exact.length - 1].to }
        }
    }

    // 退化：TipTap 可能把源文件里的多行段合成一块，逐块子串匹配
    const first = hunk.old[0]
    for (const b of blocks) {
        const span = spanInBlock(b, first)
        if (span) {
            let to = span.to
            for (const rest of hunk.old.slice(1)) {
                const next = blocks.find((x) => x.from > span.from && norm(x.text).includes(norm(rest)))
                if (next) to = Math.max(to, next.to)
            }
            return { from: span.from, to }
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
 * 它只决定高亮落在哪几个字上，不决定写盘内容 —— 保留时落下去的永远是整段
 * hunk.new。所以这不算"第二套 diff"：段落级那一套（哪一段被替换、算错就意味着
 * 用户点头的和看到的不是同一份）的权威留在后端，这里连一份数据都不新增，
 * 也不进接口。
 *
 * 刻意不用 LCS 求全局最优：它会把"他很伤心"改成"他非常伤心"算成几处零散跳字，
 * 看着像噪声。前后缀剥离给出的是**一整块连续**的改动区间，恰好对应作者改写时
 * 实际做的那个动作（中间插一句、把某个词换掉）。
 *
 * 按码点比而不是按 UTF-16 单元：否则边界可能停在半个 emoji 上。
 */
function diffParts(base: string, text: string): [string, string, string] {
    if (!base) return ['', text, '']
    const b = Array.from(base)
    const t = Array.from(text)
    const maxPrefix = Math.min(b.length, t.length)
    let p = 0
    while (p < maxPrefix && b[p] === t[p]) p += 1
    const maxSuffix = Math.min(b.length - p, t.length - p)
    let s = 0
    while (s < maxSuffix && b[b.length - 1 - s] === t[t.length - 1 - s]) s += 1
    return [
        t.slice(0, p).join(''),
        t.slice(p, t.length - s).join(''),
        s > 0 ? t.slice(t.length - s).join('') : '',
    ]
}

/** 把一段新文按"没变 / 变了 / 没变"拆成三个节点挂进 parent */
function appendDiffText(parent: HTMLElement, base: string, text: string) {
    const [keep, changed, tail] = diffParts(base, text)
    if (keep) parent.appendChild(document.createTextNode(keep))
    if (changed) {
        const mark = document.createElement('span')
        mark.className = 'proposal-diff-add'
        mark.textContent = changed
        parent.appendChild(mark)
    }
    if (tail) parent.appendChild(document.createTextNode(tail))
}

/**
 * 图标按钮（对勾 / 叉）。
 *
 * 手写 SVG 而不是引 lucide-react：这是一段原生 DOM（widget 会被 ProseMirror 反复
 * 重建），挂 React 组件会和视图生命周期打架。path 数据取自 lucide 的同名图标。
 */
function iconButton(d: string, label: string, cls: string, handler: () => void): HTMLElement {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.className = `proposal-btn ${cls}`
    // title = 鼠标移入按钮才浮出的文案。按钮本身只有图标：一排绿块上到处摆着
    // "保留/撤回"四个字，比两个图标更难读，而且每一处都在重复同一句话。
    btn.title = label
    btn.setAttribute('aria-label', label)
    // mousedown 上 preventDefault：否则点击会把焦点抢走并改变选区，
    // 编辑器随即触发一次 selectionUpdate，看起来像"点了一下光标乱跳"。
    btn.addEventListener('mousedown', (e) => e.preventDefault())
    btn.addEventListener('click', handler)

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
    btn.appendChild(svg)
    return btn
}

const ICON_CHECK = 'M20 6 9 17l-5-5'
const ICON_X = 'M18 6 6 18M6 6l12 12'

/**
 * 绿字与按钮：一个块级 widget。
 *
 * 用原生 DOM 而不是 React 挂载：widget 会被 ProseMirror 反复重建，
 * 每建一次就起一个 React 根的话，事件与渲染时机都会和编辑器视图打架。
 */
function buildWidget(
    hunk: InlineHunk,
    onAccept: (h: InlineHunk) => void,
    onReject: (h: InlineHunk) => void,
    isCurrent: boolean
): HTMLElement {
    const wrap = document.createElement('div')
    wrap.className = 'proposal-widget'
    if (isCurrent) wrap.classList.add('proposal-widget-current')
    wrap.dataset.proposalKey = hunk.key
    // 必须关掉 contenteditable：widget 的 DOM 挂在编辑器的 contenteditable 区域里，
    // 不关的话用户点中绿字直接打字，浏览器会把它写进这块 DOM，
    // ProseMirror 的 observer 再把它当正文吸收 —— 于是一段"从未被保留的改动"
    // 悄悄进了文档，而且字数、复制、保存全都算它。
    wrap.setAttribute('contenteditable', 'false')

    if (!hunk.old.length && hunk.new.length) {
        // 纯新增没有红色可看。不写清楚，作者看到的就是"一整块绿 + 该出现的红色不见了"，
        // 第一反应是红色丢了 —— 而这份改动确实从来没有旧文可对。
        const kind = document.createElement('div')
        kind.className = 'proposal-kind'
        kind.textContent = '新增一段 · 这里原本没有文字'
        wrap.appendChild(kind)
    }

    if (hunk.new.length) {
        const body = document.createElement('div')
        body.className = 'proposal-new'
        // 只有"一段换一段"才做字级比对。段落数不等（AI 把两段并成一段、或插了新段）时
        // 拿旧文当 base 就是在猜配对，猜错的代价是高亮指着没变的字说"这里变了"；
        // 那种整段都是新写的，绿底已经说完了，再给每个字加下划线只是一整条绿色横线。
        const paired = hunk.old.length === hunk.new.length && hunk.old.length > 0
        hunk.new.forEach((para, i) => {
            const p = document.createElement('p')
            p.className = 'proposal-new-para'
            if (paired) appendDiffText(p, hunk.old[i], para)
            else p.textContent = para
            body.appendChild(p)
        })
        wrap.appendChild(body)
    } else {
        const note = document.createElement('div')
        note.className = 'proposal-new proposal-delete-note'
        note.textContent = '保留后以上段落将从正文中移除'
        wrap.appendChild(note)
    }

    const bar = document.createElement('div')
    bar.className = 'proposal-bar'

    const label = document.createElement('span')
    label.className = 'proposal-label'
    const kindText = hunk.kind === 'insert' ? '新增' : hunk.kind === 'delete' ? '删除' : '改写'
    const rest = hunk.proposalSize - 1
    label.textContent =
        hunk.kind === 'insert' && hunk.anchor
            ? `${kindText} · 接在「${truncate(hunk.anchor)}」之后`
            : `${kindText} · 本提案还剩 ${rest} 处`
    bar.appendChild(label)

    const spacer = document.createElement('span')
    spacer.className = 'proposal-bar-spacer'
    bar.appendChild(spacer)

    bar.appendChild(
        iconButton(ICON_CHECK, '保留这处改动', 'proposal-btn-accept', () => onAccept(hunk))
    )
    bar.appendChild(
        iconButton(ICON_X, '撤回这处改动', 'proposal-btn-reject', () => onReject(hunk))
    )
    wrap.appendChild(bar)

    return wrap
}

function buildDecorations(
    doc: Doc,
    hunks: InlineHunk[],
    current: string | null,
    onAccept: (h: InlineHunk) => void,
    onReject: (h: InlineHunk) => void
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
        ranges[hunk.key] = span

        // 旧文标红。逐块加：inline decoration 跨块时表现不如分块稳定，
        // 而分块的视觉效果本来就是一致的。
        if (hunk.old.length && span.to > span.from) {
            for (const b of blocks) {
                const from = Math.max(b.from, span.from)
                const to = Math.min(b.to, span.to)
                if (to > from) {
                    decorations.push(
                        Decoration.inline(from, to, {
                            class: `proposal-old${current === hunk.key ? ' proposal-old-current' : ''}`,
                        })
                    )
                }
            }
        }

        decorations.push(
            Decoration.widget(
                span.to,
                () => buildWidget(hunk, onAccept, onReject, current === hunk.key),
                {
                    side: 1,
                    block: true,
                    // editable:false 与 DOM 上的 contenteditable=false 是一对：
                    // 后者拦住浏览器输入，前者让 PM 的 observer 明确忽略这块的变动，
                    // 少一个都会把"未保留的绿字"当成用户编辑吸进正文。
                    editable: false,
                    key: `proposal-${hunk.key}`,
                }
            )
        )
    }

    return { decorations: DecorationSet.create(doc, decorations), ranges }
}

/**
 * 注册用的插件工厂。回调在创建时注入（走 zustand getState 取当前提案与章节，
 * 因此不需要随 React 生命周期重建插件）。
 */
export function createProposalPlugin(handlers: {
    onAccept: (h: InlineHunk) => void
    onReject: (h: InlineHunk) => void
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

                // 只有"提案变了/当前定位变了/正文变了"才重解析。
                // 正文一变就重解析是刻意的：用户在红字里敲一个字，
                // 那段就不再是提案所指的那句话了，继续标红等于撒谎。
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
                    handlers.onAccept,
                    handlers.onReject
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

/** 把一批改动推进插件并触发重解析（preventSave：这只是渲染，没动正文） */
export function dispatchProposals(
    view: EditorView,
    hunks: InlineHunk[],
    current?: string | null
) {
    let tr = view.state.tr.setMeta('proposalHunks', hunks).setMeta('preventSave', true)
    if (current !== undefined) tr = tr.setMeta('proposalCurrent', current)
    view.dispatch(tr)
}
