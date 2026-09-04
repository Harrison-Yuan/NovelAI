/**
 * 章节改动提案 store —— 审阅模式的客户端一侧
 *
 * 这里存的是"AI 想改但还没改"的东西。四条纪律：
 *
 * 1. **状态的唯一真相在后端磁盘上**，本 store 只是 `/chapter/proposals` 的一份缓存。
 *    所以任何一次决策（采纳/拒绝）之后都必须重新拉取，而不是本地乐观地改数组 ——
 *    采纳会改变整份视图（其余提案可能因此变成冲突），本地算不出来。
 *
 * 2. **只缓存当前打开的那一章**。提案是"章"级的、且随时可能因作者自己改稿而失效，
 *    攒着一本作品的全部提案既没意义又会全是过期数据。
 *
 * 3. 409（基线已变动）不当错误弹提示：那是"请重新审阅"这一种正常状态，
 *    重新拉列表就会看到带冲突标记的提案。
 *
 * 4. 采纳之前先把编辑器里没落盘的改动冲出去。后端的冲突判定比的是**磁盘**，
 *    而编辑器每 3 秒才防抖落盘一次 —— 不先 flush 就会出现"磁盘没变、缓冲区变了"
 *    这个它看不见的空档，随后刷新正文会把作者正在敲的那几句话整段抹掉。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import {
    projectApi,
    type ChapterProposal,
    type InlineHunk,
} from '@/api/project.api'

/** 把编辑器里未落盘的改动推平到磁盘，再把最新正文拉回 store */
async function syncChapterWithDisk(chapterId: string) {
    const { useNovelStore } = await import('@/stores/novel.store')
    const store = useNovelStore.getState()
    // 不脏时 saveChapterNow 直接返回 false，不会发无谓请求
    await store.saveChapterNow(chapterId)
    await store.refreshChapter(chapterId)
}

/**
 * 把"提案 → 若干处改动"摊平成内联渲染要的形状。
 *
 * 有冲突的提案整份跳过：它的 hunk 已经定位不上正文了，画出来只会是在错误的位置
 * 上标一片红。冲突的存在由顶栏那行提示负责说明，不靠正文里的手势。
 */
export function selectInlineHunks(
    proposals: ChapterProposal[],
    proposalChapter: string | null
): InlineHunk[] {
    if (!proposalChapter) return []
    const out: InlineHunk[] = []
    for (const p of proposals) {
        if (p.conflict) continue
        for (const h of p.hunks) {
            out.push({
                ...h,
                key: `${p.id}:${h.index}`,
                proposalId: p.id,
                proposalSize: p.hunks.length,
            })
        }
    }
    // 提案 id 由后端按产生时间给出，这里保持同一顺序即可；
    // "下一处"的实际先后由编辑器按文档位置算（见 setCurrent 的注释）。
    return out
}

interface ProposalState {
    /** 当前正在审阅的章节（决定拉取哪一章的提案） */
    chapterId: string | null
    proposals: ChapterProposal[]
    reviewEnabled: boolean
    loading: boolean
    /** 正在处理的提案 id：让对应按钮转圈，避免连点两次发出两个请求 */
    busyId: string | null
    /** 当前聚焦的那一处改动（`proposalId:index`），用于正文里的高亮与跳转 */
    current: string | null

    /** 切换章节时调用：换缓存对象，并拉取新章的待审项 */
    focusChapter: (chapterId: string | null) => Promise<void>
    refresh: () => Promise<void>
    loadReviewMode: () => Promise<void>
    setReviewEnabled: (enabled: boolean) => Promise<void>
    /** hunkIndexes 省略 = 全部采纳这一份提案 */
    accept: (proposalId: string, hunkIndexes?: number[]) => Promise<void>
    /** 放弃这一处改动（正文不动，其余各处继续待审） */
    dropHunk: (proposalId: string, hunkIndex: number) => Promise<void>
    reject: (proposalId: string) => Promise<void>
    /** 一次性处理完这一章的所有待审改动 */
    acceptAll: () => Promise<void>
    rejectAll: () => Promise<void>
    /**
     * 聚焦到某一处改动（`proposalId:index`），null = 取消聚焦。
     *
     * "跳到下一处"的**顺序**不在这里算：顺序依据的是各处在文档里的实际位置，
     * 而那只有编辑器视图解析得出（本 store 只有提案数据，不知道它落在第几段）。
     * 所以 store 只存"当前是哪一处"，由持有 view 的一侧挑出下一处再写进来。
     */
    setCurrent: (key: string | null) => void
}

export const useProposalStore = create<ProposalState>()(
    devtools(
        (set, get) => ({
            chapterId: null,
            proposals: [],
            reviewEnabled: true,
            loading: false,
            busyId: null,
            current: null,

            focusChapter: async (chapterId) => {
                if (get().chapterId === chapterId) return
                // 换章时立刻清空：留着上一章的待审项渲染在新章里，
                // 用户会对着毫不相干的段落点"同意"。
                set({ chapterId, proposals: [], current: null })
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
                        res.proposals.some(
                            (p) => !p.conflict && p.hunks.some((h) => `${p.id}:${h.index}` === get().current)
                        )
                    // 聚焦的那一处被采纳掉/变成冲突之后，current 必须跟着落地成 null，
                    // 否则顶栏会显示"第 3 处 / 共 2 处"这种不存在的定位
                    set({ proposals: res.proposals, reviewEnabled: res.review_enabled, current: stillThere ? get().current : null })
                } catch (error) {
                    console.error('[proposal] 拉取待审提案失败:', error)
                } finally {
                    set({ loading: false })
                }
            },

            setCurrent: (key) => set({ current: key }),

            loadReviewMode: async () => {
                try {
                    const res = await projectApi.getReviewMode()
                    set({ reviewEnabled: res.enabled })
                } catch (error) {
                    console.error('[proposal] 读取审阅模式失败:', error)
                }
            },

            setReviewEnabled: async (enabled) => {
                // 先落盘再改本地：写入失败时界面不该显示一个和后端不一致的开关状态
                await projectApi.setReviewMode(enabled)
                set({ reviewEnabled: enabled })
            },

            accept: async (proposalId, hunkIndexes) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    // 先冲掉编辑器里未落盘的改动，冲突判定才是对着作者看到的那份正文做的
                    await syncChapterWithDisk(chapterId)
                    await projectApi.applyChapterProposal(chapterId, proposalId, hunkIndexes)
                    await syncChapterWithDisk(chapterId)
                    await get().refresh()
                } catch (error: any) {
                    if (error?.response?.status === 409) {
                        // 正文自提案后又变了：后端什么都没写。重拉一次，
                        // 冲突的那份提案会带着 conflict 回来。
                        await get().refresh()
                        return
                    }
                    console.error('[proposal] 采纳失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            dropHunk: async (proposalId, hunkIndex) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    await projectApi.dropChapterProposalHunk(chapterId, proposalId, hunkIndex)
                    await get().refresh()
                } catch (error) {
                    console.error('[proposal] 放弃单处改动失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            reject: async (proposalId) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    await projectApi.rejectChapterProposal(chapterId, proposalId)
                    await get().refresh()
                } catch (error) {
                    console.error('[proposal] 拒绝失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            acceptAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId) return
                // 只送没有冲突的：冲突的那份后端必然回 409，一批里混着发
                // 会让"全部采纳"变成部分成功，比直接失败更难解释。
                const ok = proposals.filter((p) => !p.conflict)
                if (ok.length === 0) return
                set({ busyId: ok[0].id })
                await syncChapterWithDisk(chapterId)
                let wrote = false
                for (const p of ok) {
                    try {
                        await projectApi.applyChapterProposal(chapterId, p.id)
                        wrote = true
                    } catch (error: any) {
                        if (error?.response?.status !== 409) throw error
                        break // 基线已变动，剩下的先别乱写，交回人工重审
                    }
                }
                if (wrote) await syncChapterWithDisk(chapterId)
                set({ busyId: null })
                await get().refresh()
            },

            rejectAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId) return
                for (const p of proposals) {
                    try {
                        await projectApi.rejectChapterProposal(chapterId, p.id)
                    } catch (error) {
                        console.error('[proposal] 批量拒绝失败:', p.id, error)
                    }
                }
                await get().refresh()
            },
        }),
        { name: 'ProposalStore' }
    )
)

/** 还有多少处改动待审（面板标题上的角标） */
export const countPendingHunks = (proposals: ChapterProposal[]): number =>
    proposals.reduce((sum, p) => sum + p.hunks.length, 0)
