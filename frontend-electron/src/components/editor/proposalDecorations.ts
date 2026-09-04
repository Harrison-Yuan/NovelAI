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
 * 1. **新内容是 widget，不是文档内容。** 绿字不在 ProseMirror 的 doc 里。
 *    所以字数统计、复制、自动保存看到的都还是原文 —— 采纳之前改动确实不存在，
 *    如果它进了 doc，用户点✕之后还得反向删一遍，那才是丢稿的源头。
 *
 * 2. **位置按内容解析，不按段落序号。** 提案里的 old 段落文本拿去和文档中
 *    各块的 textContent 对，因为：编号会漂（用户在段首敲一个字就把整章的
 *    markdown 结构挪位），而段落文本本身就是锚。与后端 apply_hunks 同一套逻辑。
 *
 * 3. **每次 docChanged 都重解析。** 装饰的行号不会跟着用户的编辑自动走对 ——
 *    在一处改动里打字，那段就该不再是红色（它已经不是提案所指的那句话了）。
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
    // ProseMirror 的 observer 再把它当正文吸收 —— 于是一段"从未被采纳的改动"
    // 悄悄进了文档，而且字数、复制、保存全都算它。
    wrap.setAttribute('contenteditable', 'false')

    if (hunk.new.length) {
        const body = document.createElement('div')
        body.className = 'proposal-new'
        for (const para of hunk.new) {
            const p = document.createElement('p')
            p.className = 'proposal-new-para'
            p.textContent = para
            body.appendChild(p)
        }
        wrap.appendChild(body)
    } else {
        const note = document.createElement('div')
        note.className = 'proposal-new proposal-delete-note'
        note.textContent = '采纳后以上段落将从正文中移除'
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

    const mkButton = (text: string, cls: string, handler: () => void) => {
        const btn = document.createElement('button')
        btn.type = 'button'
        btn.className = `proposal-btn ${cls}`
        btn.textContent = text
        // mousedown 上 preventDefault：否则点击会把焦点抢走并改变选区，
        // 编辑器随即触发一次 selectionUpdate，看起来像"点了一下光标乱跳"。
        btn.addEventListener('mousedown', (e) => e.preventDefault())
        btn.addEventListener('click', handler)
        return btn
    }

    bar.appendChild(
        mkButton('采纳', 'proposal-btn-accept', () => onAccept(hunk))
    )
    bar.appendChild(
        mkButton('放弃', 'proposal-btn-reject', () => onReject(hunk))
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
                    // 少一个都会把"未采纳的绿字"当成用户编辑吸进正文。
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
