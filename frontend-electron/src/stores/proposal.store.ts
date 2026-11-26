/**
 * 章节未处置改动 store —— 「AI 已落盘、作者还没采纳或撤销」这本账的客户端一侧
 *
 * 语义已经翻面：AI 对已有章节的每一笔改动**当场就写进正文**，同时登记成一条未处置账目。
 * 作者有两个动作，落点完全不同 —— 这里存的、发的、刷新的全都按这两个动作分：
 *
 * · **采纳**：认可，正文一个字不动，只销账（`/drop-hunk`，永不写盘、不记被拒台账）。
 * · **撤销**：把那几处换回原文，**会写盘**（`/apply`、`/reject`、`/reject-all`）。
 *   （屏幕上这两个词就是那两枚把手的名字，与顶栏那一对同套同向；界面上过去写
 *   「收下 / 退回」，2026-11-25 统一到「采纳 / 撤销」。后端存储层 `old/new` 那个
 *   "撤销方向"的说法没变，变的只是措辞。）
 *
 * 五条纪律：
 *
 * 1. **状态的唯一真相在后端磁盘上**，本 store 只是 `/chapter/proposals` 的一份缓存。
 *    所以任何一次处置之后都必须重新拉取，而不是本地乐观地改数组 —— 撤销会改写正文，
 *    其余各处还撤不撤得回去只有后端知道，本地算不出来。
 *
 * 2. **只缓存当前打开的那一章**。账目是"章"级的、且随时可能因作者自己改稿而失效，
 *    攒着一本作品的全部账既没意义又会全是过期数据。
 *
 * 3. 409 不当错误弹提示：那是"这一处的现文已被作者改掉"（退不回去了）或
 *    "这个 id 已不在账上"（客户端那份列表旧了）这一种正常状态。后端一个字都没写，
 *    重新拉一次列表即可 —— 被改掉的那一处会被摘走，其余各处照旧摆在他眼前。
 *
 * 4. **退回之前先把编辑器里没落盘的改动冲出去**。后端的定位判定比的是**磁盘**，
 *    而编辑器每 3 秒才防抖落盘一次 —— 不先 flush 就会出现"磁盘没变、缓冲区变了"
 *    这个它看不见的空档，随后换回去的原文会把作者正在敲的那几句话整段抹掉。
 *    收下不做这一步：它一个字都不写，也就没什么要对齐的。
 *
 * 5. **名字必须和动作同向**（这一轮改名的全部理由）。旧形状是一个名叫 `accept` 的函数
 *    干着退回、一个名叫 `dropHunk` 的函数干着收下 —— 两个名字都指向动作的反面，
 *    下一个人照着名字写调用点，就会把"我以为我认可了"变成"我把稿子退回去了"。
 *    URL 是后端契约不能动，所以只有这一层跟着动作走。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import {
    projectApi,
    type ChapterProposal,
    type InlineHunk,
} from '@/api/project.api'

/**
 * 批量操作占用的 busyId。
 *
 * 顶栏只关心"有没有在忙"（转圈 + 禁用按钮），批量动作不对应任何一份真实账目，
 * 所以给一个不可能与账目 id 相同的哨兵值。
 */
const BATCH = '*'

/**
 * 后端那两个码的判据（axios 的错误对象没有类型，这里收窄一次，不在各处 `error: any`）。
 *
 * 409 是这一本账上**唯一一种正常失败**：退不回去、或那一处已经不在账上。
 * 它在三个处置动作里都要被认出来，所以认法只写一遍 —— 各处自己 `(e as any).status`
 * 就会长出一套"这一处把 409 当错误弹了提示"的界面。
 */
function httpStatusOf(error: unknown): number | undefined {
    return (error as { response?: { status?: number } } | undefined)?.response?.status
}

/** 把编辑器里未落盘的改动推平到磁盘（干净时 saveChapterNow 直接返回 false，不发无谓请求） */
async function flushToDisk(chapterId: string) {
    const { useNovelStore } = await import('@/stores/novel.store')
    await useNovelStore.getState().saveChapterNow(chapterId)
}

/**
 * 从磁盘重读这一章。
 *
 * 退回写盘之后**必须**走这一步：屏幕上留着的还是 AI 那一版，而盘上已经是原文了。
 * 不追平，作者下一次保存就会把他眼前那份（AI 的版本）整章盖回磁盘 ——
 * 那正是这一轮要堵掉的静默覆盖。
 */
async function reloadFromDisk(chapterId: string) {
    const { useNovelStore } = await import('@/stores/novel.store')
    await useNovelStore.getState().refreshChapter(chapterId)
}

/**
 * 逐处收下（`/drop-hunk` 一次只能销一处，所以批量就是这一个小循环）。
 *
 * 单独一个函数而不是让 `settleAll` 去调 `settleHunks`：后者一进一出都要动 busyId
 * 并重拉一次账目，批量套上去就会在整批还没跑完时把顶栏的"忙"标记抹掉 ——
 * 两个批量按钮当场解锁，作者再点一次就发出第二批。
 *
 * 这条路一个字的正文都不写，所以它不需要 `/apply` 那一对 flush/reload；
 * 也不记被拒台账、不带按章回告 —— 循环在这里不会把一句话说成 N 条通知。
 *
 * 返回真销掉的处数。409 gone = 那一处已经不在账上了（被作者改掉现文、或在别处处理过）：
 * 作者要的"这处我认可"其实已经成立，不该弹错误吓他，但**也不能计入已收下**。
 * 非 409 一律往上抛（调用方弹一次提示）。
 */
async function settleHunksOnce(
    chapterId: string,
    proposalId: string,
    hunkIds: string[]
): Promise<number> {
    let settled = 0
    for (const hunkId of hunkIds) {
        try {
            await projectApi.settleChapterProposalHunk(chapterId, proposalId, hunkId)
            settled += 1
        } catch (error) {
            if (httpStatusOf(error) !== 409) throw error
        }
    }
    return settled
}
/**
 * 把"一份账 → 若干处改动"摊平成章节内一个扁平序列，供内联渲染。
 *
 * 之所以要摊平：正文里每一处高亮都得能独立发出"收下这一处 / 退回这一处"，
 * 而那需要同时知道它属于哪份账、是第几处。
 *
 * 后端返回的每一处都点得动：作者把哪一处的现文改掉了，那一处就退不回去，
 * 在拉取时已被摘走（判据落在「处」上，不是「份」上）。所以这里没有"跳过冲突项"
 * 这一类分支 —— 那种状态已经不存在，多留一段判断就是留一个永远不会走的路口。
 */
export function selectInlineHunks(
    proposals: ChapterProposal[],
    proposalChapter: string | null
): InlineHunk[] {
    if (!proposalChapter) return []
    const out: InlineHunk[] = []
    for (const p of proposals) {
        for (const h of p.hunks) {
            out.push({
                ...h,
                key: `${p.id}:${h.id}`,
                proposalId: p.id,
                proposalSize: p.hunks.length,
            })
        }
    }
    // 账目 id 由后端按产生时间给出，这里保持同一顺序即可；
    // "下一处"的实际先后由编辑器按文档位置算（见 setCurrent 的注释）。
    return out
}

/** 「全部退回」的结果：界面必须把退不回去的那几份说出来 */
export interface RevertAllOutcome {
    /** 退回了几处 */
    reverted: number
    /** 几份退不回去（它们的账仍未处置，等作者重读这一章再处理） */
    blocked: number
    /** 该章剩余未处置的份数 */
    remaining: number
}

interface ProposalState {
    /** 当前正在处理的章节（决定拉取哪一章的账） */
    chapterId: string | null
    proposals: ChapterProposal[]
    loading: boolean
    /** 正在处理的账目 id：让对应按钮转圈，避免连点两次发出两个请求 */
    busyId: string | null
    /** 当前聚焦的那一处改动（`proposalId:hunkId`），用于正文里的高亮与跳转 */
    current: string | null
    /**
     * 本次会话在本章已经**收下**了多少处改动。
     *
     * 只用于顶栏那句"已收下 N 处"——它划出的是**「全部退回」打不到的那一段**：
     * 收下即销账，那几处从此不在账上，退回的射程再也不包括它们（想反悔只能去版本历史）。
     * 后端不存"已收下"的记录（销账就是把它从账上摘掉），所以这个数只能由本地累计。
     * 它跟着章节走：切章归零，也不声称是全书或历史总量。
     */
    settledHere: number

    /** 切换章节时调用：换缓存对象，并拉取新章的未处置项 */
    focusChapter: (chapterId: string | null) => Promise<void>
    refresh: () => Promise<void>
    /**
     * 退回选中的那些处（打的是 `/apply`）。hunkIds 省略 = 整份退回；传 id 就只退那几处。
     * **这是唯一会写盘的逐处处置请求** —— 前后都要跟一次磁盘对齐（见纪律 4）。
     */
    revertHunks: (proposalId: string, hunkIds?: string[]) => Promise<void>
    /** 收下选中的那些处（打的是 `/drop-hunk`）：不写盘、不记被拒台账，只销账 */
    settleHunks: (proposalId: string, hunkIds: string[]) => Promise<void>
    /** 退回一整份账（每一处都换回原文，写盘） */
    revertProposal: (proposalId: string) => Promise<void>
    /**
     * 一次性处理完这一章的所有未处置改动。两个动作的射程相同，落点完全不同：
     * `settleAll` 逐份销账、一个字都不写；`revertAll` 把每一处换回原文、**会写盘**。
     *
     * 两者都只作用于还挂在账上的那些：**已经收下的不会被 `revertAll` 退回去** ——
     * 账都销了，这里既看不见也没有凭据去逆（那是另一件事，见 settledHere）。
     */
    settleAll: () => Promise<void>
    revertAll: () => Promise<RevertAllOutcome>
    /**
     * 聚焦到某一处改动（`proposalId:hunkId`），null = 取消聚焦。
     *
     * "跳到下一处"的**顺序**不在这里算：顺序依据的是各处在文档里的实际位置，
     * 而那只有编辑器视图解析得出（本 store 只有账目数据，不知道它落在第几段）。
     * 所以 store 只存"当前是哪一处"，由持有 view 的一侧挑出下一处再写进来。
     */
    setCurrent: (key: string | null) => void
}

export const useProposalStore = create<ProposalState>()(
    devtools(
        (set, get) => ({
            chapterId: null,
            proposals: [],
            loading: false,
            busyId: null,
            current: null,
            settledHere: 0,

            focusChapter: async (chapterId) => {
                if (get().chapterId === chapterId) return
                // 换章时立刻清空：留着上一章的未处置项渲染在新章里，
                // 用户会对着毫不相干的段落点"退回"（那可是会写盘的）。
                // "已收下"那格计数同理 —— 它是**本章**的量，跨章留着会在第一章显示第二章的数。
                set({ chapterId, proposals: [], current: null, settledHere: 0 })
                await get().refresh()
            },

            refresh: async () => {
                const { chapterId } = get()
                if (!chapterId) {
                    set({ proposals: [] })
                    return
                }
                set({ loading: true })
                try {
                    const res = await projectApi.getChapterProposals(chapterId)
                    // 期间用户可能已经切走：晚到的响应不许盖回当前视图
                    if (get().chapterId !== chapterId) return
                    const stillThere =
                        !!get().current &&
                        res.proposals.some((p) =>
                            p.hunks.some((h) => `${p.id}:${h.id}` === get().current)
                        )
                    // 聚焦的那一处被处理掉了、或因为作者改掉了它的现文而被摘走之后，
                    // current 必须跟着落地成 null，否则顶栏会显示"第 3 处 / 共 2 处"
                    // 这种不存在的定位
                    set({ proposals: res.proposals, current: stillThere ? get().current : null })
                } catch (error) {
                    console.error('[proposal] 拉取未处置改动失败:', error)
                } finally {
                    set({ loading: false })
                }
            },

            setCurrent: (key) => set({ current: key }),

            revertHunks: async (proposalId, hunkIds) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    // 先冲掉编辑器里未落盘的改动，定位判定才是对着作者看到的那份正文做的
                    await flushToDisk(chapterId)
                    await projectApi.revertChapterProposal(chapterId, proposalId, hunkIds)
                    // 盘上现在是退回之后的那份：正文与账目都要跟着回到事实，
                    // 否则屏幕上留着 AI 那一版，下一次保存就把刚退回来的原文盖掉了
                    await reloadFromDisk(chapterId)
                    await get().refresh()
                } catch (error) {
                    if (httpStatusOf(error) === 409) {
                        // 两种都一样处理：conflict = 这一处的现文被作者改掉了（退不回去）；
                        // gone = 这个 id 已不在账上（客户端那份列表旧了）。
                        // 后端都一个字没写。重拉一次界面就回到事实：那一处消失了，
                        // 同一份账里其余各处还在原位等他处理。
                        await get().refresh()
                        return
                    }
                    console.error('[proposal] 退回失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            settleHunks: async (proposalId, hunkIds) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    const settled = await settleHunksOnce(chapterId, proposalId, hunkIds)
                    // 只累加真销掉的那几处：这个数划的是「全部退回」打不到的范围，
                    // 报高了等于承诺了一个不存在的豁免
                    if (settled > 0) set({ settledHere: get().settledHere + settled })
                } catch (error) {
                    console.error('[proposal] 收下失败:', error)
                    throw error
                } finally {
                    // 成功、409、别的失败，三种都要重拉；busyId 的复位也不能留在 try 末尾 ——
                    // 那样非 409 抛错时它永久留着，这一章的按钮就再也点不动了。
                    await get().refresh()
                    set({ busyId: null })
                }
            },

            revertProposal: async (proposalId) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    // 整份退回同样是写盘的动作，纪律 4 在这里一样成立
                    await flushToDisk(chapterId)
                    await projectApi.rejectChapterProposal(chapterId, proposalId)
                    await reloadFromDisk(chapterId)
                    await get().refresh()
                } catch (error) {
                    if (httpStatusOf(error) === 409) {
                        await get().refresh()
                        return
                    }
                    console.error('[proposal] 整份退回失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            settleAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId || proposals.length === 0) return
                // 列表里的每一份都可以直送：退不回去的那些在拉取时就被后端摘走了，
                // 不存在"先挑一遍避开冲突项"这种事。
                set({ busyId: BATCH })
                let settled = 0
                try {
                    for (const p of proposals) {
                        settled += await settleHunksOnce(chapterId, p.id, p.hunks.map((h) => h.id))
                    }
                    if (settled > 0) set({ settledHere: get().settledHere + settled })
                } catch (error) {
                    console.error('[proposal] 本章全部收下失败:', error)
                    throw error
                } finally {
                    // 复位不能留在 try 末尾：抛错时它会永久留着，顶栏一直转圈、
                    // 两个批量按钮永远禁用，这一章就再也点不动了，只能重开窗口。
                    set({ busyId: null })
                    // 成功、半路抛错都要重拉：已经销掉的账若还留在列表里，
                    // 界面就摆着一堆"还没处置"的既成事实，作者会对着它们再点一次退回。
                    await get().refresh()
                }
            },

            /**
             * 把这一章账上的每一处都退回原文（会写盘）。
             *
             * 一次请求而不是逐份循环：被拒记录与"作者拒绝了 N 处"这条回告都是**按章**发的，
             * 前端循环 N 次就把一句话说成 N 条几乎一样的通知，正好灌满模型下一轮的注入额度。
             * 也就不用在这里处理"某一份已经被别处处理掉了"—— 后端按盘上此刻有什么就退什么。
             *
             * 但**章级整批不是一个大事务**：每一份账各自原子，某一份退不回去就一字不写、
             * 账也原样留着。所以这里把 `blocked` 原样交给界面 —— 只报"已退回"就是在撒谎：
             * 作者会以为整章都回到了原文，而那几份里 AI 那一版还在稿子里挂着。
             */
            revertAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId || proposals.length === 0) {
                    return { reverted: 0, blocked: 0, remaining: 0 }
                }
                set({ busyId: BATCH })
                let outcome: RevertAllOutcome = { reverted: 0, blocked: 0, remaining: 0 }
                try {
                    // 与逐份退回同一条纪律：先把自己手上那份推平到磁盘，判定才对得上
                    await flushToDisk(chapterId)
                    const res = await projectApi.rejectAllChapterProposals(chapterId)
                    outcome = {
                        reverted: res.rejected,
                        blocked: res.blocked,
                        remaining: res.remaining,
                    }
                    // 退回去的每一处都改了盘：正文必须重读，否则屏幕上还是 AI 那一版
                    await reloadFromDisk(chapterId)
                } catch (error) {
                    console.error('[proposal] 本章全部退回失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
                await get().refresh()
                return outcome
            },
        }),
        { name: 'ProposalStore' }
    )
)
