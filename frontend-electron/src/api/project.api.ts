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
 * 一处**已经落盘、作者还没处置**的改动（后端段落级 diff 的一个 hunk）
 *
 * ⚠️ 方向：这一层的两个键按"作者眼前是什么"命名，不是按存储层命名。存储层那份 hunk
 * 是**退回方向**的（它的 `old` 就是这里的 `landed`、它的 `new` 就是这里的 `original`），
 * 后端 `proposal_view` 在出口处把方向对调过一次才外送 —— 谁要是照着存储层那两个名字
 * 在这里读回 `old`/`new`，画出来的就是"指着没变的字说这里变了"。
 *
 *   landed   AI 改成的文字，**此刻正文里就是它** ⇒ 就地高亮打在它身上、定位拿它比对
 *   original 改前的原文 ⇒ 点「退回」之后正文会变回它，只在 widget 里给作者看
 *
 * 两者都是**段落数组**而不是拼好的字符串，也不是 unified diff 文本：
 * 两个角色直接按数组渲染，前端不需要（也不许）实现第二套段落级 diff —— 两套算法
 * 迟早算出两种结果，而这里算错一次就意味着作者点头的不是他看到的东西。
 * （字级增量那一处例外：它只决定下划线落在哪几个字上，不产数据、不进接口，
 * 见 proposalDecorations.ts 的 `diffSpan`。）
 *
 * `kind` 按 **AI 干了什么** 命名（与存储层那个"按退回动作"命名的 kind 相反）：
 * insert = AI 新增了这段（original 为空，没有旧文可看）；delete = AI 删掉了那段
 * （landed 为空，正文里没有可标的字，只能靠 anchor 定位）；replace = 改写。
 * `added` / `removed` 按"原文 → 现文"算，所以 `+` 是作者新看到的字。
 *
 * 这里没有 conflict / locatable 一类的字段：能进列表的每一处都点得动，
 * 退不回去的（作者把现文本身改掉了）在后端返回前就被摘走了。
 */
export interface ProposalHunk {
    /**
     * 这一处改动的身份（后端由现文+原文+锚点算出）。
     *
     * 收下与退回都按它寻址，不按"第几处"：同一份账里另一处被摘掉之后序号会整体
     * 前移，按序号点就会处理到作者没点的那一处上去 —— 点头了一件事、稿子里动另一件事。
     */
    id: string
    kind: 'insert' | 'replace' | 'delete'
    landed: string[]
    original: string[]
    /** 改动发生在哪一段之后：AI 删掉的那一处正文里没有字可标，靠它定位；也说给作者"发生在哪儿" */
    anchor: string
    added: number
    removed: number
}

/** 一份未处置的改动账目：AI 已经把这些处改进正文并落了盘，作者还没逐处收下或退回 */
export interface ChapterProposal {
    id: string
    /** 产出它的工具：edit_file（局部改写）/ write_file（整章重写） */
    source_tool: string
    created_at: number
    hunks: ProposalHunk[]
}

/**
 * 一处改动 + 客户端补上的定位信息
 *
 * 摊平成"章节内一个扁平序列"是为了内联渲染：正文里每一处高亮都要能独立
 * 发出"收下这一处 / 退回这一处"，而那需要同时知道它属于哪份账、是第几处。
 */
export interface InlineHunk extends ProposalHunk {
    /** `${proposalId}:${hunkId}` —— 渲染与跳转用的稳定键 */
    key: string
    proposalId: string
    /** 这份账一共几处，用于「这份账还剩 N 处」 */
    proposalSize: number
}

/**
 * 全书改动总览里的一章：这章还有多少处未处置的 AI 改动、最近有没有动过
 *
 * ⚠️ 键名 `pending_*` 是后端契约、没跟着语义改名，它们的含义已经换成**未处置**：
 * 改动早就在正文里了，这里的数说的是"作者还没逐处收下或退回"。
 *
 * 也只数**还退得回去**的那些：作者把现文本身改掉了的那一处既退不回去、也不显示 ——
 * 摆一个作者清理不了的概念，不如不摆。
 *
 * 这里**没有**"最近那次改动是谁做的"这一档信息：`updated_at` 是章节文件的 mtime，
 * 作者的手改与 AI 的落盘在它身上同形，前端不另造判据（不许靠"有没有未处置项"倒推）。
 */
export interface ChapterChangeEntry {
    chapter_id: string
    order: number
    title: string
    pending_proposals: number
    pending_hunks: number
    /** 章节文件的最后修改时间（ISO）；不是版本快照的时间。作者手改与 AI 落盘都会推它，
     *  响应里没有"这一笔是谁做的"那一档 ⇒ 界面不许据此编出主语（见 ManuscriptChangesPanel） */
    updated_at: string
}

export interface ChapterChangesOverview {
    success: boolean
    /** 全书还有几处改动没处置（作者既没收下也没退回）：一眼要看的数。
     *  ⚠️ 只数**正文**那一支：`assets` 那些条数**不在**这个数里（也没有任何数加得进去）——
     *  这一格的意思现在是"等你逐处收下或退回的处数"，把不需要处置的东西并进来就成了谎话 */
    pending_hunks_total: number
    recent_days: number
    /** 只含"还有未处置项"或"最近 recent_days 天动过"的章，未处置多的在前 */
    chapters: ChapterChangeEntry[]
    /** 最近 `recent_days` 天内 AI 动过的**非正文物件**（大纲/角色/矛盾/伏笔/设定/手稿），
     *  按文件聚合、最后一次改动倒序。**只读**：没有待审、没有角标、没有撤回。
     *
     * 可选字段：旧后端不返回它 ⇒ 整块不显示，不许因此炸（也不许自己造一个空数组当"读过了"）。
     * 读不到时后端给的是空数组 = "最近 AI 没动过地基文件"，那是一句实话，不是错误态。 */
    assets?: RecentAssetChange[]
}

/**
 * 「最近动过的地基文件」的一行（后端 `world_bible/changes.py::RecentAssetChange` 是权威形状）。
 *
 * 与 `AssetChange`（那一轮任务的资产改动卡）刻意不是一份形状：那张卡按**轮**说话、
 * 带着"改前那一版"的坐标；这一栏按**时间窗**说话，跨了很多轮，"改前是哪一版"根本没有
 * 唯一答案 ⇒ 这里没有 baseline/net，界面也就别提"退回"这个念头。
 */
export interface RecentAssetChange {
    /** 作品内相对路径（原始事实，界面只当次要文字给出来；不许据此再判一次射程） */
    path: string
    /** 对作者说话的名字（产地：后端 `assets.py`）；手稿那一档就是它的文件名 */
    label: string
    /** 窗口内对它写了几处 */
    writes: number
    /** 窗口内最后一次写入的时刻（ISO，事件流原样给）；不是文件 mtime，也不区分是谁改的 */
    last_at: string
}

/**
 * 一次 AI 任务在某一章上留下的影响 + 撤回它要做的动作。
 * 权威形状在后端 `app/services/chapter/change_task.py:ChapterImpact`，改字段两边一起动。
 */
export interface TaskChapterImpact {
    chapter_no: number
    chapter_id: string
    title: string
    order: number
    word_count: number
    /** delete = 本轮新建的章（撤回 = 删掉它）；restore = 本轮改掉的章；
     *  pending_only = 只留下未处置的账、读不出属于本任务的落点（新语义下的异常形态，
     *  账目本身**不代表**磁盘未动 —— 落盘的改动才记账）；none = 查不出影响 */
    action: 'delete' | 'restore' | 'pending_only' | 'none'
    /** 撤回要把哪一版写回去。注意快照存的是"被覆盖掉的那一版"，不是写完那一版 */
    landing_version: number | null
    landing_source: string
    /** false = 落点快照文件已丢失，想退也退不了。必须报，不能猜一版顶上 */
    landing_readable: boolean
    task_versions: number[]
    /** 落点之后证不了归属的快照：多半是作者自己的手改 ⇒ 必须先给他看 diff */
    unowned_after_landing: number[]
    /** 落点之后属于另一个任务的快照 ⇒ 退早的那次会连带抹掉晚的那次 */
    foreign_after_landing: number[]
    /** 落点之后的定稿版：不阻塞撤回（那一版被钉住，退完照样读得回来） */
    pinned_after_landing: number[]
    pending_proposals: string[]
    foreign_pending_proposals: number
    unowned_pending_proposals: number
    /** 当前正文已经等于落点内容 ⇒ 这一章是空操作（连点两次靠它保持幂等） */
    already_at_landing: boolean
    needs_confirmation: boolean
}

export interface TaskChangeReport {
    success: boolean
    session_id: string | null
    turn_seqs: number[]
    generated_at: number
    summary: {
        touched: number
        to_delete: number
        to_restore: number
        pending_proposals: number
        needs_confirmation: boolean
        blocked: string[]
    }
    chapters: TaskChapterImpact[]
}

/**
 * 一章在这次任务里的净改动（§6.8 变更流视图）。
 *
 * kind 是唯一的分流处，三种事实互不冒充：
 *  modified 落点 vs 现在的 diff；new_chapter 整章新造（全文即改动，没有假基线）；
 *  pending 磁盘未动、内容在编辑器行内的提案里（这里只有处数）。
 * 词表叫 new_chapter 而不叫 created：后者是后端版本 source 的保留字（封条只许它
 * 住在注册表里），显示枚举撞名字会被封条当成抄写——那条封条防的就是"同一个词两处各说各话"。
 * reason 与 VersionDiffResult 同一族纪律：空 diff 必须带原因，不许冒充"没变化"。
 */
export interface ChapterChange {
    chapter_no: number
    chapter_id: string
    title: string
    order: number
    kind: 'modified' | 'new_chapter' | 'pending'
    diff: string
    stats: { added: number; removed: number }
    content: string
    base_version: number | null
    reason: '' | 'baseline_missing' | 'unchanged'
    /** 落点之后还有别的写入（手改或别的任务）——diff 里混有不是这次任务的改动 */
    overwritten_after: number[]
    pending_count: number
}

export interface ChangeFlowReport {
    success: boolean
    chapters: ChapterChange[]
}

export interface TaskRollbackResult {
    success: boolean
    session_id: string | null
    turn_seqs: number[]
    deleted: string[]
    restored: {
        chapter_id: string
        restored_version: number | null
        word_count: number
        saved_current_version: number | null
    }[]
    skipped_unchanged: string[]
    dropped_proposals: string[]
    /** 因为期间有无法归属的改动而**没退**的章（作者看完 diff 后要能再来一次） */
    unconfirmed: string[]
    /** 落点快照丢失、退不了的章 */
    blocked: string[]
    /** 正文退回后索引没跟上的章：账本暂时缺它们，read_story_state 会报缺口 */
    projection_refresh_failed: string[]
    /** 真的从 AI 上下文里作废了哪几轮。空数组 = 一轮都没作废（见 `void_conversation`） */
    voided_turns: number[]
    /** 建立在被退稿子之上的**更晚**轮次：界面只报不猜，作者要退那些就去那一轮的卡上点
     *  （它们不自动连带作废 —— 多删一轮是静默丢东西，与文件层同一条纪律） */
    later_turns: number[]
    /** 非空就是"没退干净"的清单，界面必须显示，不许把 success 当成全退了 */
    note: string
}

export interface AssetChange {
    /** 模块名（唯一产地：后端 `world_bible/assets.py::ASSET_MODULES`） */
    module: string
    /** 对作者说话的名字（同一产地 ASSET_LABELS）——界面说这个，不说 module */
    label: string
    /** 作品内相对路径（原始事实，前端不许据此再判一次射程） */
    path: string
    /** 这一轮对它写了几次（覆盖与局部改都算） */
    writes: number
    /** 本轮动手之前那一版的基线文件名；null = 拿不到改前的那一版 */
    baseline: string | null
    /**
     * 三种下落，后端 `changes.py` 是唯一产地（界面不许自己数 baseline 空不空）：
     * `modified` 有改前可比 / `no_before` 这一份是本轮新建的 / `unrecorded` 这几笔
     * 写入早于留档机制，系统说不出改前是哪一版。
     *
     * 后两种都不许画成一句"改了什么"，更**不许互相冒充**：把 `unrecorded` 说成
     * "本轮新建"，就是替 AI 在一份早就存在的大纲上宣称它是这次新写的
     * （v5.4 只读终验在真实作品上抓到过的那个形状）。
     *
     * `no_before` 刻意不叫 `created`：那个词在章侧已经有主
     * （版本来源注册表里的"本章是本任务新建的"，有封条守着它只许住在一处）。
     * 一个词服务两种判定 = 两处迟早各判各的。
     */
    net: 'modified' | 'no_before' | 'unrecorded'
}

export interface AssetChangeReport {
    success: boolean
    session_id: string
    turns: number[]
    generated_at: string
    changes: AssetChange[]
}

/**
 * 「某一版 ↔ 现在这一版」的逐行差异（后端现算，永不截断）。
 * `reason` 非空 = 这一格没有可展示的差异，而**几种"没有"是不同的事实**：
 * 这套留档机制里没有它的基线 / 那一版已被淘汰 / 本体不在盘上了 / 两版一字不差。
 * 把它们并成一句「没有改动」就是替 AI 向作者保证什么都没改。
 */
export interface AssetDiffResult {
    success: boolean
    module: string
    baseline?: string
    diff?: string
    stats?: { added: number; removed: number }
    reason?: '' | 'no_baselines' | 'baseline_missing' | 'current_missing' | 'unchanged'
}

/**
 * 「统一标点（整本书）」跑完一次的回执（后端 `project.py::normalize_punctuation`）。
 *
 * ⚠️ 键名逐字对后端那个字典（`punctuationNotice.test.ts` 拿后端源码文本对账）。
 * 这里的数**互不重叠**也别去相加求"总共几章"：`total` 是书里一共几章，而一章只落在
 * 一种下落里（改写 / 一字未动 / 有账跳过 / 失败），跳过与失败都不是"没做完"。
 *
 * 三个数组都是"接下来该做什么"的清单，不是统计装饰，而且它们是**两套不同的数**：
 * - `changed_chapters` 被改写过的那些章的**身份号**（`chapter_no`，不是显示序号）——
 *   它是拿来**寻址**的（比对当前打开的那一章，决定要不要从磁盘重读），所以不念给作者听；
 * - `uncertain_spots` 判不准、一个字没动的位置（后端原句，形如
 *   `第12章 ¶3（引号 3 个，不成对）`，那个"第12章"是**显示序号**）—— 界面必须把它念出来，
 *   不许只报"成功"；
 * - `blocked_by_pending` 因为有未处置改动而整章跳过的**显示序号**（`order`，侧栏上那个数）——
 *   那些章**盘上一个字节都没动**，作者清完账要能再来一次，所以这一串是念给人读的。
 *
 * ⚠️ `blocked_by_pending` / `errors` 交 order 而不是 chapter_no：删过章的书里两套号必然错开
 * （实测《第九条》身份号 12/13/14 = 作者的第 1/2/3 章），拿身份号拼「第N章」等于指一个
 * 这本里不存在的章号。判据：`src/lib/chapterRef.test.ts` 与 `tests/test_chapter_numbering.py`。
 */
export interface PunctuationReceipt {
    success: boolean
    /** 书里一共几章 */
    total: number
    /** 真的被改写的章数 */
    fixed: number
    /** 一字未动的章数（本来就统一） */
    skipped: number
    /** 被改写过的章**身份号**（chapter_no）：只用来寻址，不进任何句子 */
    changed_chapters: number[]
    /** 转掉的引号对数 */
    converted_pairs: number
    /** 判不准、没动的处数 */
    uncertain: number
    uncertain_spots: string[]
    /** 有账整章跳过的章位（显示序号 order）：念给作者读的那一串 */
    blocked_by_pending: number[]
    /** 处理失败的章位（显示序号 order） */
    errors: number[]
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
     *
     * @param baseHash 屏幕上这份**所依据的磁盘那一版**的指纹（来自 GET /chapter 的
     *   `content_hash`）。带着它，磁盘在中间被改过时后端会**拒绝覆盖**（409
     *   `reason=external_modification`），而不是让作者眼前那份旧稿静默盖掉 AI 的改动。
     *   传 null/undefined = 放弃这次校验（作者已经在横幅里明说"用我这份覆盖"）。
     */
    saveChapter: async (
        chapterId: string,
        content: string,
        forceVersion: boolean = false,
        baseHash: string | null = null
    ) => {
        const response = await apiClient.post('/api/project/chapters/save', {
            chapter_id: chapterId,
            content: content,
            force_version: forceVersion,
            base_hash: baseHash ?? undefined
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
     * 淘汰 / unchanged 两版一字不差；reason 为 null 才表示确有 diff 可看。
     * 空 diff 与"无变化"是两件事，UI 不得混用同一句文案。
     */
    getChapterVersionDiff: async (chapterId: string, version: number) => {
        const response = await apiClient.get('/api/project/chapter/version-diff', {
            params: { chapter_id: chapterId, version }
        })
        return response.data as VersionDiffResult
    },

    // ==================== 回撤与版本标注 ====================

    /**
     * 退回某一版 —— 作者的回撤出口。
     *
     * 后端先把当前正文存成一版（pre_rollback）再写回目标版，所以这一步不是不可逆
     * 动作：点错了立刻在版本列表里退回去就是。目标版也不会被删。
     * saved_current_version 为 null = 没产生保护版（这一章原本没有正文）。
     */
    rollbackChapter: async (chapterId: string, version: number) => {
        const response = await apiClient.post('/api/project/chapter/rollback', {
            chapter_id: chapterId,
            version
        })
        return response.data as {
            success: boolean
            chapter_id: string
            word_count: number
            restored_version: number
            saved_current_version: number | null
        }
    },

    /**
     * 给某一版写标记与说明（git 的 tag 与 commit message 那两件事），或钉住 / 解钉它
     *
     * 只传要改的字段：传 '' 是"清空这个字段"，不传是"这个字段不动" —— 两者必须
     * 分得开，否则改标记会顺手把作者写的说明抹掉。至少给一个，否则后端 400。
     *
     * pinned 是保护位，与 label 各存各的：解钉必须显式传 false，改名字不会解除保护。
     * 响应只回 label / note：钉没钉上、还剩几个名额要整张表才算得准，调用方重拉列表。
     */
    annotateChapterVersion: async (
        chapterId: string,
        version: number,
        patch: { label?: string; note?: string; pinned?: boolean }
    ) => {
        const response = await apiClient.put('/api/project/chapter/version-annotate', {
            chapter_id: chapterId,
            version,
            ...patch
        })
        return response.data as { success: boolean; version: number; label: string; note: string }
    },

    /**
     * 定稿：把**磁盘上现在这一份**钉成一版，从此不参与任何淘汰
     *
     * 后端钉的是读出来的那份正文，所以调用前必须先把编辑器里的脏稿落盘。
     * reused=true 表示最新一版与当前正文一字不差，只是把它钉上，没有新建快照。
     * 名额已满 → 409 reason=pinned_limit（后端不会替你丢一个旧的定稿）。
     */
    finalizeChapter: async (chapterId: string, label?: string) => {
        const response = await apiClient.post('/api/project/chapter/finalize', {
            chapter_id: chapterId,
            ...(label ? { label } : {})
        })
        return response.data as {
            success: boolean
            version: number
            reused: boolean
            pinned_count: number
        }
    },

    // ==================== 未处置改动（AI 已落盘的账目） ====================

    /**
     * 某一章还有哪些改动**没处置**
     *
     * 每次都是后端对着磁盘现算的视图：账产生之后作者可能自己又改过正文
     * （编辑器 3 秒防抖自动保存），拿缓存的差异去点退回就会退不到、或退掉作者刚写的字。
     */
    getChapterProposals: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter/proposals', {
            params: { chapter_id: chapterId }
        })
        return response.data as {
            success: boolean
            chapter_id: string
            proposals: ChapterProposal[]
        }
    },

    /**
     * 「退回」这份账里选中的那些处 —— 这一刻才真正写盘（把它们换回原文）
     *
     * 函数原名 `applyChapterProposal`，跟着那条 URL 一起说的是旧语义的"采纳"，
     * 而它现在干的是**退回**：名字与动作指反方向正是这一轮要消灭的东西。
     * URL 没改名（后端契约），所以只有这一层跟着动作走、路径照原样送。
     *
     * hunkIds 省略 = 整份退回；传两个 id 就只退回那两处，其余各处仍是未处置。
     * 按 id 而不是按第几处寻址：序号会在一旁某处被摘掉之后前移。
     * 409 有两种，都不写任何东西：reason=conflict（这一处的现文被作者改掉了）、
     * reason=gone（请求里的 id 已不在账上，客户端那份列表旧了）。两种都重拉一次。
     * `applied` 现在读作"退回了几处"（键名是旧契约）。
     */
    revertChapterProposal: async (chapterId: string, proposalId: string, hunkIds?: string[]) => {
        const response = await apiClient.post('/api/project/chapter/proposals/apply', {
            chapter_id: chapterId,
            proposal_id: proposalId,
            ...(hunkIds && hunkIds.length ? { hunk_ids: hunkIds } : {})
        })
        return response.data as {
            success: boolean
            word_count: number
            /** 退回了几处（键名沿用后端的 `applied`，语义已经是退回） */
            applied: number
            remaining: number
            message: string
        }
    },

    /**
     * 退回**一整份**账（这份记录里每一处都换回原文），并留下一笔被拒的痕迹
     *
     * 与逐处退回写的是同一个动作，只是射程是整份；这条路径的名字 `reject` 方向没指反
     * （reject ≈ 退回），故函数名保持不变，只把说明换成今天的事实。
     * 正文会因此变化 ⇒ 调用方之后必须重读那一章，否则屏幕上留着 AI 那一版。
     */
    rejectChapterProposal: async (chapterId: string, proposalId: string) => {
        const response = await apiClient.post('/api/project/chapter/proposals/reject', {
            chapter_id: chapterId,
            proposal_id: proposalId
        })
        return response.data as {
            success: boolean
            remaining: number
            /** 这次退回了几处（与后端台账同源，不是份数） */
            rejected: number
            message?: string
        }
    },

    /**
     * 「收下」账里的**一处**改动 —— 不写盘、不记被拒台账，只销账
     *
     * 函数原名 `dropChapterProposalHunk`：旧语义里那一下点的是"放弃这一处未生效的提案"，
     * 今天它是**收下**（正文此刻就是作者要留的那一版，所以没有任何东西要写）。
     * 路径 `/drop-hunk` 是后端契约没改，只有这一层跟着动作走。
     *
     * 正文里每处高亮自带一对「收下 / 退回」，「收下」走的就是这条。
     * hunkId 已不在账上 → 409 gone（那一处本来就已经没了），前端借这个码重拉界面。
     */
    settleChapterProposalHunk: async (chapterId: string, proposalId: string, hunkId: string) => {
        const response = await apiClient.post('/api/project/chapter/proposals/drop-hunk', {
            chapter_id: chapterId,
            proposal_id: proposalId,
            hunk_id: hunkId
        })
        return response.data as { success: boolean; remaining: number }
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

    // ==================== 全书改动总览 ====================

    /**
     * 全书视角：哪些章还有未处置的 AI 改动、哪些章最近动过
     *
     * 左侧栏「稿件改动」面板的数据源。它数的账与读侧注解、正文里那套内联审阅同源
     * （后端同一个函数），所以不会出现"侧栏说 3 处、正文里数出 2 块高亮"。
     * 响应里**没有**"最近那次是谁改的"：只有 mtime，作者手改与 AI 落盘同形。
     */
    getChapterChanges: async (): Promise<ChapterChangesOverview> => {
        const response = await apiClient.get('/api/project/chapters/changes')
        return response.data as ChapterChangesOverview
    },

    // ==================== 改动任务（跨章整体撤回） ====================

    /**
     * 这次 AI 任务触及了哪些章、每章压着几处待审、撤回各会退到哪一版
     *
     * 纯读投影，后端不落任何新存储。轮号只在会话内有意义，所以 session_id 必须给准：
     * 每条会话都有自己的第 3 轮，少给一位坐标就会退掉别人的稿子。
     */
    getChangesByTask: async (
        sessionId: string,
        turns: number[]
    ): Promise<TaskChangeReport> => {
        const response = await apiClient.get('/api/project/chapters/changes/by-task', {
            params: { session_id: sessionId, turns: turns.join(',') }
        })
        return response.data as TaskChangeReport
    },

    /**
     * 这次任务**改了什么**（逐章净改动 diff）——「查看改动」的数据源。
     *
     * 与 getChangesByTask 共用后端的落点（最早同标快照）：一边答"要退哪几版"，
     * 一边答"改了些什么"，是同一份稿子的两种说法。diff 后端现算，前端不许自己
     * 实现第二套 diff（两套算法迟早算出两种结果）。
     */
    getChangeFlow: async (sessionId: string, turns: number[]): Promise<ChangeFlowReport> => {
        const response = await apiClient.get('/api/project/chapters/changes/flow', {
            params: { session_id: sessionId, turns: turns.join(',') }
        })
        return response.data as ChangeFlowReport
    },

    /**
     * 这一轮 AI 改了哪几份**作者资产**（大纲/人物/矛盾/伏笔/设定）——L0-8 那一格。
     *
     * 章侧的卡答"要退哪几章"，这张卡今天只答"动了哪几份、从哪一版起算"：**没有撤回按钮**。
     * 回退一次作者资产覆盖本身是一次新的覆盖，它得连"回退到哪、算不算作者的本意"
     * 一起定形（刀 3）。宁可少画一个按钮，也不能画一个语义没定形的按钮。
     */
    getAssetChangesByTask: async (
        sessionId: string,
        turns: number[]
    ): Promise<AssetChangeReport> => {
        const response = await apiClient.get('/api/project/world-bible/changes/by-task', {
            params: { session_id: sessionId, turns: turns.join(',') }
        })
        return response.data as AssetChangeReport
    },

    /**
     * 某一版基线与现在这份的逐行差异（点开那一行才查；后端现算、永不截断）。
     * 前端不许自己实现第二套 diff —— 与章侧同一条规矩（`app/tools/diff.py` 是唯一算法）。
     */
    getAssetChangeDiff: async (module: string, baseline: string): Promise<AssetDiffResult> => {
        const response = await apiClient.get('/api/project/world-bible/changes/diff', {
            params: { module, baseline }
        })
        return response.data as AssetDiffResult
    },

    /**
     * 退回**整章**当前挂着的全部未处置改动（正文顶栏那颗「全部退回」）
     *
     * 这一下是真的写盘：每一处都换回原文。旧语义里它只是"清掉这一章的全部记录"
     * （记录本就压在盘外，删了就等于从未发生），今天只删记录的话作者按了按钮，
     * 稿子里仍然满是 AI 那一版 —— 而界面写着"已退回"。
     *
     * 一次请求而不是逐份循环：被拒记录与"作者拒绝了 N 处"这条回告都是**按章**发的，
     * 前端逐份调会把一句话说成 N 条几乎一样的通知，正好灌满模型下一轮的注入额度。
     *
     * ⚠️ 章级整批不是一个大事务：每一份账各自原子，某一份退不回去就一字不写、
     * 账也原样留着。`blocked` 就是这种份数 —— 界面必须把它说出来，不许只报"已退回"。
     */
    rejectAllChapterProposals: async (chapterId: string) => {
        const response = await apiClient.post('/api/project/chapter/proposals/reject-all', {
            chapter_id: chapterId
        })
        return response.data as {
            success: boolean
            /** 退回了几处（跨这一章的全部账合计；键名沿用后端的 `rejected`） */
            rejected: number
            /** 退干净了几份账 */
            proposals: number
            /** 几份退不回去（它们的账仍未处置，等作者重读这一章再处理） */
            blocked: number
            /** 该章剩余未处置的份数 */
            remaining: number
            message: string
        }
    },

    /**
     * 把这次任务已落盘的改动整体退回任务开始前
     *
     * 未处置的账由这一个调用一并处理（`rollbackTask` 内部会把本任务名下的每一份退回原文
     * 并留下被拒记录），所以这里**没有**单独的"只销账不退回"方法。前端的动作只有一个：
     * 整体退回；后端的 `POST /chapters/proposals/discard-task` 是给"只想销账、正文一个字
     * 不动"这个更窄的语义留的，界面目前没有这个入口 —— 加一个空壳方法只会多一处没人读的接口。
     *
     * confirmOverlap 只在作者已经看过 diff、同意连带退掉期间那些无法归属的改动时才给
     * true。默认 false：那些章一字不动，只回在 `unconfirmed` 里让界面继续问 ——
     * 静默抹掉作者自己的手改是撤回功能最容易造出的新事故。
     *
     * ⚠️ `note` 非空就是"没退干净"的清单，调用方必须显示，不许把 success 当成全退了。
     */
    rollbackTask: async (
        sessionId: string,
        turns: number[],
        confirmOverlap = false
    ): Promise<TaskRollbackResult> => {
        const response = await apiClient.post('/api/project/chapter/rollback-task', {
            session_id: sessionId,
            turns,
            confirm_overlap: confirmOverlap
        })
        return response.data as TaskRollbackResult
    },

    // ==================== 统一标点（编辑器侧的确定性动作） ====================

    /**
     * 把全书的引号形状统一一次（作者侧命令「统一标点（整本书）」）。
     *
     * 无请求体：射程天生是"当前打开的这一本书的全部章"，没有可以收窄的参数 ——
     * 半本半本地转，转完那一半就是另一套形状，而这一动作要解决的正是"两套形状并存"。
     *
     * 这是 `/api/project/normalize-punctuation` 在全仓唯一的构造点：命令面板只调这里，
     * 别处再拼一遍这个路径，就等于给同一件事开第二扇门（后端闸门拒写时点名的是
     * **这一枚命令**，不是某一个 URL）。
     *
     * ⚠️ 返回的是**回执**，不是"成功/失败"一个布尔：判不准的位置（`uncertain_spots`）
     * 与跳过的章（`blocked_by_pending`）都在里面，说话的一侧（`lib/punctuationNotice.ts`）
     * 必须把它们念出来。这里不预先判"有没有事发生" —— 一次什么都没转的跑也是一次成功的跑。
     * 失败由响应拦截器把后端原文 toast 出去，调用方只 console，不再叠一句。
     */
    normalizePunctuation: async (): Promise<PunctuationReceipt> => {
        const response = await apiClient.post('/api/project/normalize-punctuation')
        return response.data as PunctuationReceipt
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
