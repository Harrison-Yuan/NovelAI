/**
 * 项目相关 API
 */

import { apiClient, API_BASE_URL } from './client'
import { useAuthStore } from '@/stores/auth.store'

/** L1 索引缺口条目 */
export interface IndexGap {
    chapter_id: string
    order: number
    title: string
    /** missing = 从未提取；stale = 正文已改写，索引过时 */
    reason: 'missing' | 'stale'
}

/** L1 索引覆盖度（作品级） */
export interface IndexCoverage {
    total: number
    indexed: number
    /** 其中过时的数量（已计入 pending） */
    stale: number
    pending: IndexGap[]
}

/**
 * 章节版本差异（后端 read_diff / diff_against 的返回，字段一一对应）
 *
 * reason 为 null 才代表"确有差异可看"；空 diff 一律带着原因回来，
 * 免得前端把"上一版已被淘汰"显示成"这一版什么都没改"。
 */
export interface VersionDiffResult {
    success: boolean
    chapter_id: string
    diff: string
    version: number
    from_version: number | null
    reason: 'initial' | 'baseline_missing' | 'unchanged' | 'same_as_version' | null
    stats: { added: number; removed: number }
    /** 仅 diff-vs-content 返回：差异的另一边是"手上这份正文"而非某个版本 */
    against?: 'content'
}

/**
 * 一处独立可保留的改动（后端段落级 diff 的一个 hunk）
 *
 * old / new 是**段落数组**而不是拼好的字符串，也不是 unified diff 文本：
 * 红绿两色直接按数组渲染，前端不需要（也不许）实现第二套 diff —— 两套算法
 * 迟早算出两种结果，而这里算错一次就意味着用户在同意的不是他看到的东西。
 */
export interface ProposalHunk {
    index: number
    kind: 'insert' | 'replace' | 'delete'
    old: string[]
    new: string[]
    /** 改动发生在哪一段之后：冲突时告诉用户"本来在这一段后面" */
    anchor: string
    /** false = 章节正文已被改动，这一处对不上号，只能重新审阅 */
    locatable: boolean
    added: number
    removed: number
}

/** 一份待审提案：AI 想改的东西，磁盘上还没有 */
export interface ChapterProposal {
    id: string
    /** 产出它的工具：edit_file（局部改写）/ write_file（整章重写） */
    source_tool: string
    created_at: number
    /** 非空 = 基线已变动，整份提案不可保留。stale 表示"作者后来又改过" */
    conflict: { index: number; anchor: string; stale: boolean } | null
    hunks: ProposalHunk[]
}

/**
 * 一处改动 + 客户端补上的定位信息
 *
 * 摊平成"章节内一个扁平序列"是为了内联渲染：正文里每一处红绿都要能独立
 * 发出"保留这一处 / 撤回这一处"，而那需要同时知道它属于哪份提案、是第几处。
 */
export interface InlineHunk extends ProposalHunk {
    /** `${proposalId}:${index}` —— 渲染与跳转用的稳定键 */
    key: string
    proposalId: string
    /** 这份提案一共几处，用于「本提案还剩 N 处」 */
    proposalSize: number
}

export const projectApi = {
    /**
     * 列出当前账号绑定的本地项目
     */
    listProjects: async () => {
        const response = await apiClient.get('/api/project/list')
        return response.data
    },

    /**
     * 作品库根目录（唯一）。目录选择框用它当起点，保证"框里看到的"和"列表里的"是同一批。
     */
    getProjectsRoot: async (): Promise<{ success: boolean; path: string }> => {
        const response = await apiClient.get('/api/project/root')
        return response.data
    },

    /**
     * 把一个库外的作品目录收进作品库（移动，目录名换成 work_id）。
     * 只搬不开：拿到新路径后照常走 loadWorkByPath，绑定与打开仍归 /open 一家管。
     */
    ingestProject: async (projectPath: string): Promise<{
        success: boolean
        path: string
        moved: boolean
        work_name: string
    }> => {
        const response = await apiClient.post('/api/project/ingest', { project_path: projectPath })
        return response.data
    },

    /**
     * 获取当前项目的章节列表（从本地文件系统读取）
     */
    getChapters: async () => {
        const response = await apiClient.get('/api/project/chapters')
        return response.data
    },

    /**
     * 获取单个章节的完整内容
     */
    getChapter: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter', {
            params: { chapter_id: chapterId }
        })
        return response.data
    },

    /**
     * 保存章节内容到本地文件
     */
    saveChapter: async (chapterId: string, content: string, forceVersion: boolean = false) => {
        const response = await apiClient.post('/api/project/chapters/save', {
            chapter_id: chapterId,
            content: content,
            force_version: forceVersion
        })
        return response.data
    },

    /**
     * 删除章节文件
     */
    deleteChapter: async (chapterId: string) => {
        const response = await apiClient.delete(`/api/project/chapters/${chapterId}`)
        return response.data
    },

    /**
     * 重命名章节
     */
    renameChapter: async (chapterId: string, title: string) => {
        const response = await apiClient.put('/api/project/chapters/rename', {
            chapter_id: chapterId,
            title: title
        })
        return response.data
    },

    /**
     * 创建新章节
     */
    createChapter: async (title: string) => {
        const response = await apiClient.post('/api/project/chapters/create', {
            title: title
        })
        return response.data
    },

    /**
     * 新建空白作品（含一个空第一章）
     *
     * 只建作品、不写正文；导入已有 TXT 走 importTxtViaSSE。
     * 同名作品后端返回 409（不覆盖）。
     */
    createProject: async (workName: string) => {
        const response = await apiClient.post('/api/project/create', { work_name: workName })
        return response.data
    },

    /**
     * 重命名当前作品
     *
     * 只改展示名：作品目录名是不可变的 work_id，改名不搬目录，
     * 因此已打开的编辑器、账号绑定、索引都不受影响。同名作品返回 409。
     */
    renameWork: async (workName: string) => {
        const response = await apiClient.put('/api/project/work', { work_name: workName })
        return response.data
    },

    /**
     * 获取当前打开的项目信息
     */
    getCurrentProject: async () => {
        const response = await apiClient.get('/api/project/current')
        return response.data
    },

    /**
     * 关闭当前项目
     */
    closeProject: async () => {
        const response = await apiClient.post('/api/project/close')
        return response.data
    },

    /**
     * 创建新卷（已废弃，不再维护卷概念）
     * @deprecated
     */
    createVolume: async (_title: string) => {
        return { success: false, error: '卷概念已废弃' }
    },

    /**
     * 删除卷（已废弃）
     * @deprecated
     */
    deleteVolume: async (_volumeId: string) => {
        return { success: false, error: '卷概念已废弃' }
    },

    /**
     * 重命名卷（已废弃）
     * @deprecated
     */
    renameVolume: async (_volumeId: string, _title: string) => {
        return { success: false, error: '卷概念已废弃' }
    },

    // ==================== 章节版本历史 ====================

    /**
     * 获取章节的版本历史列表
     */
    getChapterVersions: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter/versions', {
            params: { chapter_id: chapterId }
        })
        return response.data
    },

    /**
     * 获取章节某个版本的完整内容
     */
    getChapterVersionContent: async (chapterId: string, version: number) => {
        const response = await apiClient.get('/api/project/chapter/version-content', {
            params: { chapter_id: chapterId, version }
        })
        return response.data
    },

    /**
     * 章节版本差异（unified diff）
     *
     * reason 说清"为什么没有差异"：initial 首版无上一版 / baseline_missing 上一版已被
     * FIFO 清理 / unchanged 两版一字不差；reason 为 null 才表示确有 diff 可看。
     * 空 diff 与"无变化"是两件事，UI 不得混用同一句文案。
     */
    getChapterVersionDiff: async (chapterId: string, version: number) => {
        const response = await apiClient.get('/api/project/chapter/version-diff', {
            params: { chapter_id: chapterId, version }
        })
        return response.data as VersionDiffResult
    },

    // ==================== 章节改动提案（审阅模式） ====================

    /**
     * 某章当前有哪些待审改动
     *
     * 每次都是后端对着磁盘现算的视图：提案产生之后作者可能自己又改过正文
     * （编辑器 3 秒防抖自动保存），拿缓存的差异去点同意就会盖掉自己的改动。
     */
    getChapterProposals: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter/proposals', {
            params: { chapter_id: chapterId }
        })
        return response.data as {
            success: boolean
            chapter_id: string
            review_enabled: boolean
            proposals: ChapterProposal[]
        }
    },

    /**
     * 保留提案（后端叫 apply）—— 这一刻才真正写盘
     *
     * hunkIndexes 省略 = 全部保留；传 [1,3] 就只落这两处，其余保持待审。
     * 409 表示正文自提案后又变了：不写任何东西，需重新拉取列表再审。
     */
    applyChapterProposal: async (chapterId: string, proposalId: string, hunkIndexes?: number[]) => {
        const response = await apiClient.post('/api/project/chapter/proposals/apply', {
            chapter_id: chapterId,
            proposal_id: proposalId,
            ...(hunkIndexes && hunkIndexes.length ? { hunk_indexes: hunkIndexes } : {})
        })
        return response.data as {
            success: boolean
            word_count: number
            applied: number
            remaining: number
            message: string
        }
    },

    /**
     * 撤回整份提案 —— 删掉这条待审记录
     *
     * 章节从来没有任何时刻被改动过，所以这里没有"恢复"要做什么。
     */
    rejectChapterProposal: async (chapterId: string, proposalId: string) => {
        const response = await apiClient.post('/api/project/chapter/proposals/reject', {
            chapter_id: chapterId,
            proposal_id: proposalId
        })
        return response.data as { success: boolean; remaining: number }
    },

    /**
     * 撤回提案里的**一处**改动（其余各处继续待审）
     *
     * 与"部分保留"是两件事：保留会把选中的写进正文，这里只把这一处从提案上摘掉，
     * 正文一个字都不动。正文里每处绿块自带一对 ✓/✕，✕ 走的就是这条。
     */
    dropChapterProposalHunk: async (chapterId: string, proposalId: string, hunkIndex: number) => {
        const response = await apiClient.post('/api/project/chapter/proposals/drop-hunk', {
            chapter_id: chapterId,
            proposal_id: proposalId,
            hunk_index: hunkIndex
        })
        return response.data as { success: boolean; remaining: number }
    },

    /** 本书是否处于审阅模式（AI 改已有章节先出提案，由作者逐处决定） */
    getReviewMode: async () => {
        const response = await apiClient.get('/api/project/review-mode')
        return response.data as { success: boolean; enabled: boolean }
    },

    /**
     * 切换审阅模式。关闭不会清掉已有提案。
     *
     * 这个开关刻意放在项目配置里而不是每次 AI 调用时传：审不审是作者的偏好，
     * 交给模型决定就等于它随时可能"忘了传"而绕过审阅。
     */
    setReviewMode: async (enabled: boolean) => {
        const response = await apiClient.post('/api/project/review-mode', { enabled })
        return response.data as { success: boolean; enabled: boolean }
    },

    /**
     * 某一版快照 vs 手上这份正文（编辑器里尚未成版的改动）
     *
     * diff 算法只在后端一处：前端不自己实现第二套逐行比较。
     */
    diffChapterVersionAgainstContent: async (
        chapterId: string,
        version: number,
        content: string
    ) => {
        const response = await apiClient.post('/api/project/chapter/diff-vs-content', {
            chapter_id: chapterId,
            version,
            content
        })
        return response.data as VersionDiffResult
    },

    // ==================== 全局索引 ====================

    /**
     * L1 索引覆盖度（作品级事实：还缺几章 + 缺口清单）
     *
     * 判定口径唯一在后端 l1_coverage（text_hash 对账），前端不再逐章存状态。
     */
    getIndexCoverage: async (projectPath: string): Promise<IndexCoverage> => {
        const response = await apiClient.get('/api/global-index/coverage', {
            params: { project_path: projectPath }
        })
        return response.data
    },

    /**
     * 订阅全局索引进度流（SSE），返回取消函数
     * 统一 API 层封装：组件不直接 new EventSource
     */
    subscribeIndexProgress: (
        projectPath: string,
        onMessage: (data: any) => void,
        onError?: () => void
    ): (() => void) => {
        const url = `${API_BASE_URL}/api/global-index/progress-stream?project_path=${encodeURIComponent(projectPath)}`
        const eventSource = new EventSource(url)
        eventSource.onmessage = (event) => {
            try {
                onMessage(JSON.parse(event.data))
            } catch (e) {
                console.error('解析索引进度数据失败:', e)
            }
        }
        if (onError) eventSource.onerror = onError
        return () => eventSource.close()
    },

    // ==================== TXT 导入（SSE 流式） ====================

    /**
     * TXT 文件导入小说（SSE 流式进度）
     *
     * 统一 API 层封装：组件不直接 fetch。
     * - 未登录也可导入（后端可选认证），已登录附带 token 以便将作品绑定到账号
     * - 通过 onEvent 回调逐条推送后端 SSE 事件（progress / complete / error）
     */
    importTxtViaSSE: async (
        file: File,
        workName: string,
        chapters: any[],
        handlers: {
            onEvent: (data: any) => void
            onError?: (error: Error) => void
            onDone?: () => void
        }
    ): Promise<void> => {
        const formData = new FormData()
        formData.append('file', file)
        formData.append('work_name', workName)
        formData.append('author', '')
        formData.append('chapters', JSON.stringify(chapters))

        // 已登录附带 token（未登录不阻塞导入）
        const token = useAuthStore.getState().token || localStorage.getItem('authToken') || ''

        try {
            const response = await fetch(`${API_BASE_URL}/api/project/import-txt`, {
                method: 'POST',
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: formData,
            })

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`)
            }
            if (!response.body) {
                throw new Error('响应没有 body 流')
            }

            // 读取 SSE 流（按 \n\n 分块，data: 前缀解析）
            const reader = response.body.getReader()
            const decoder = new TextDecoder()
            let buffer = ''

            while (true) {
                const { done, value } = await reader.read()
                if (done) break

                buffer += decoder.decode(value, { stream: true })
                const blocks = buffer.split('\n\n')
                buffer = blocks.pop() || ''

                for (const block of blocks) {
                    const trimmed = block.trim()
                    if (!trimmed || !trimmed.startsWith('data: ')) continue
                    try {
                        handlers.onEvent(JSON.parse(trimmed.slice(6)))
                    } catch (e) {
                        console.error('解析导入 SSE 事件失败:', e)
                    }
                }
            }

            handlers.onDone?.()
        } catch (error) {
            handlers.onError?.(error as Error)
        }
    }
}
