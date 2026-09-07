/**
 * 章节改动提案 store —— 审阅模式的客户端一侧
 *
 * 这里存的是"AI 想改但还没改"的东西。四条纪律：
 *
 * 1. **状态的唯一真相在后端磁盘上**，本 store 只是 `/chapter/proposals` 的一份缓存。
 *    所以任何一次决策（保留/撤回）之后都必须重新拉取，而不是本地乐观地改数组 ——
 *    保留会改写正文，其余提案里被波及的那一处可能就落不了地了，本地算不出来。
 *
 * 2. **只缓存当前打开的那一章**。提案是"章"级的、且随时可能因作者自己改稿而失效，
 *    攒着一本作品的全部提案既没意义又会全是过期数据。
 *
 * 3. 409 不当错误弹提示：那是"这一处的原话已被作者改掉"这一种正常状态。后端一个字都
 *    没写，重新拉一次列表即可 —— 被改掉的那一处会被摘走，同一份提案里其余各处照旧留着。
 *
 * 4. 保留之前先把编辑器里没落盘的改动冲出去。后端的定位判定比的是**磁盘**，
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

/**
 * 批量操作占用的 busyId。
 *
 * 顶栏只关心"有没有在忙"（转圈 + 禁用按钮），批量动作不对应任何一份真实提案，
 * 所以给一个不可能与提案 id 相同的哨兵值。
 */
const BATCH = '*'

/** 把编辑器里未落盘的改动推平到磁盘，再把最新正文拉回 store */
async function syncChapterWithDisk(chapterId: string) {
    const { useNovelStore } = await import('@/stores/novel.store')
    const store = useNovelStore.getState()
    // 不脏时 saveChapterNow 直接返回 false，不会发无谓请求
    await store.saveChapterNow(chapterId)
    await store.refreshChapter(chapterId)
}

/**
 * 把"提案 → 若干处改动"摊平成章节内一个扁平序列，供内联渲染。
 *
 * 之所以要摊平：正文里每一处红绿都得能独立发出"保留这一处 / 撤回这一处"，
 * 而那需要同时知道它属于哪份提案、是第几处。
 *
 * 后端返回的每一处都点得动：作者把哪一处的原话改掉了，那一处就在拉取时被摘走，
 * 其余各处照旧留着（判据落在「处」上，不是「份」上）。所以这里没有"跳过冲突项"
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
    /** 当前聚焦的那一处改动（`proposalId:hunkId`），用于正文里的高亮与跳转 */
    current: string | null
    /**
     * 本次会话在本章已经保留了多少处改动。
     *
     * 只用于顶栏那句"已保留 N 处"——它划出的是**"全撤回"打不到的那一段**。
     * 后端不存"已保留"的记录（保留即写正文、提案文件随即删除），所以这个数只能由
     * 本地累计。它跟着章节走：切章归零，也不声称是全书或历史总量。
     */
    acceptedHere: number

    /** 切换章节时调用：换缓存对象，并拉取新章的待审项 */
    focusChapter: (chapterId: string | null) => Promise<void>
    refresh: () => Promise<void>
    loadReviewMode: () => Promise<void>
    setReviewEnabled: (enabled: boolean) => Promise<void>
    /** hunkIds 省略 = 全部保留这一份提案；传 id 就只保留那几处（按 id 不按第几处） */
    accept: (proposalId: string, hunkIds?: string[]) => Promise<void>
    /** 撤回这一处改动（正文不动，其余各处继续待审） */
    dropHunk: (proposalId: string, hunkId: string) => Promise<void>
    reject: (proposalId: string) => Promise<void>
    /**
     * 一次性处理完这一章的所有**待审**改动。
     *
     * 两者都只作用于 pending 集合：`acceptAll` 把待审的写进正文，`rejectAll` 把待审的
     * 丢弃。**已经保留过的不会被 `rejectAll` 回退** —— 那是另一套状态（见 acceptedHere）。
     */
    acceptAll: () => Promise<void>
    rejectAll: () => Promise<void>
    /**
     * 聚焦到某一处改动（`proposalId:hunkId`），null = 取消聚焦。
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
            acceptedHere: 0,

            focusChapter: async (chapterId) => {
                if (get().chapterId === chapterId) return
                // 换章时立刻清空：留着上一章的待审项渲染在新章里，
                // 用户会对着毫不相干的段落点"保留"。"已保留"那格计数同理 ——
                // 它是**本章**的量，跨章留着会在第一章显示第二章的数。
                set({ chapterId, proposals: [], current: null, acceptedHere: 0 })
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
                    // 聚焦的那一处被保留掉、或因为作者改掉了它的原话而被摘走之后，
                    // current 必须跟着落地成 null，否则顶栏会显示"第 3 处 / 共 2 处"
                    // 这种不存在的定位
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

            accept: async (proposalId, hunkIds) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    // 先冲掉编辑器里未落盘的改动，定位判定才是对着作者看到的那份正文做的
                    await syncChapterWithDisk(chapterId)
                    const res = await projectApi.applyChapterProposal(chapterId, proposalId, hunkIds)
                    // 计数取后端回的实际写入处数，不取"请求里传了几处"：
                    // 传 3 处不等于写 3 处，报高了会少算"全撤回打不到的范围"
                    set({ acceptedHere: get().acceptedHere + res.applied })
                    await syncChapterWithDisk(chapterId)
                    await get().refresh()
                } catch (error: any) {
                    if (error?.response?.status === 409) {
                        // 两种都一样处理：conflict = 这一处的原文被作者改掉了；
                        // gone = 这个 id 已不在提案上（客户端那份列表旧了）。
                        // 后端都一个字没写。重拉一次界面就回到事实：那一处消失了，
                        // 同一份提案里其余各处还在原位等他点头。
                        await get().refresh()
                        return
                    }
                    console.error('[proposal] 保留失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            dropHunk: async (proposalId, hunkId) => {
                const { chapterId } = get()
                if (!chapterId) return
                set({ busyId: proposalId })
                try {
                    await projectApi.dropChapterProposalHunk(chapterId, proposalId, hunkId)
                } catch (error: any) {
                    if (error?.response?.status !== 409) {
                        console.error('[proposal] 撤回单处改动失败:', error)
                        throw error
                    }
                    // 409 gone：那一处已经不在提案上了（被作者改掉、或在别处撤过）。
                    // 作者要的"不要这处改动"其实已经成立，不该弹错误吓他 —— 重拉界面
                    // 就会把那块绿字收掉。
                } finally {
                    // 成功、409、别的失败，三种都要重拉；busyId 的复位也不能留在 try 末尾 ——
                    // 那样非 409 抛错时它永久留着，这一章的按钮就再也点不动了。
                    await get().refresh()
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
                    console.error('[proposal] 撤回提案失败:', error)
                    throw error
                } finally {
                    set({ busyId: null })
                }
            },

            acceptAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId || proposals.length === 0) return
                // 列表里的每一份都可以直送：落不了地的那些在拉取时就被后端摘走了，
                // 不存在"先挑一遍避开冲突项"这种事。
                set({ busyId: BATCH })
                let wrote = false
                try {
                    await syncChapterWithDisk(chapterId)
                    for (const p of proposals) {
                        try {
                            const res = await projectApi.applyChapterProposal(chapterId, p.id)
                            // 写成功一份就立刻累加，不等整批跑完：中途抛错时这个数
                            // 划的是"全撤回打不到的范围"，少算比多算危险 ——
                            // 用户会以为某处还能撤回，而它其实已经进了正文。
                            set({ acceptedHere: get().acceptedHere + res.applied })
                            wrote = true
                        } catch (error: any) {
                            if (error?.response?.status !== 409) throw error
                            break // 这一处已被作者改掉原话，剩下的先别乱写，交回人工重审
                        }
                    }
                    if (wrote) await syncChapterWithDisk(chapterId)
                } finally {
                    // 非 409 的失败会一路抛出（调用方弹 toast）。复位不放在 try 末尾：
                    // 那样 busyId 会永久留着 —— 顶栏一直转圈、两个批量按钮永远禁用，
                    // 这一章的审阅就再也点不动了，只能重开窗口。
                    set({ busyId: null })
                    // 成功、409 收手、半路抛错，三种都要重拉：已经写进正文的那几处
                    // 若还留在列表里，界面就摆着一堆"待审"的既成事实。
                    await get().refresh()
                }
            },

            /**
             * 撤回所有**待审**改动。已保留的不在射程内 —— 它们早就写进正文、
             * 提案记录也随之消失，这里既看不见也没有凭据去逆。
             *
             * 这不是偷懒，是必须的形状：把"取消我还没点头的"和"抹掉已经落进稿子的"
             * 合成一个按钮，等于让一个词同时承担可逆与不可逆两件事。真要回退已保留的，
             * 走版本历史（保留那一步是 force_version 落的快照），那里能看到
             * "改动前的整版"，也不会顺手抹掉作者在保留之后又敲的字。
             */
            rejectAll: async () => {
                const { chapterId, proposals } = get()
                if (!chapterId || proposals.length === 0) return
                set({ busyId: BATCH })
                try {
                    // 逐份走服务端，不在本地把数组一清了事：待审列表的真相只在磁盘上
                    // （纪律 1），而单份请求可能 404（这一份已被别处处理掉），
                    // 本地根本无从判断该留哪几份 —— 只能以刷新后的返回为准。
                    for (const p of proposals) {
                        try {
                            await projectApi.rejectChapterProposal(chapterId, p.id)
                        } catch (error) {
                            // 单份失败不停手：剩下的多半是已被别处处理掉的（404），
                            // 继续清完，最后一次 refresh 会把真实状态摆回来
                            console.error('[proposal] 批量撤回失败:', p.id, error)
                        }
                    }
                } finally {
                    set({ busyId: null })
                }
                await get().refresh()
            },
        }),
        { name: 'ProposalStore' }
    )
)
