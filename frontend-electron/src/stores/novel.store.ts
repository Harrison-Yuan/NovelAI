import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { OutlineTemplate } from '@/types/outline.types'
import { isEmptyContent } from '@/utils/wordCount'
import { saveRejectionText, isExternalModification } from '@/lib/saveRejection'
import { toast } from '@/stores/toast.store'
import {
  loadTabsForWork,
  saveTabsForWork,
  shouldWriteTabs,
  type MirroredTabs,
} from '@/lib/sessionTabs'

// 章节接口
export interface Chapter {
  // 规范章节标识（chapter_00035）。前端只当不透明键用：改标题、挪顺序都不会变，
  // 展示一律用 order + title，绝不从 id 里解析任何信息
  id: string
  title: string
  // 正文按需加载：/chapters 列表只有元数据，正文要 /chapter 单章取。
  // 所以这里区分"没加载"（undefined）和"加载过且为空"（''）——
  // 一律塞 '' 会让"刷新列表"看起来像"这一章被清空了"。
  content?: string
  order: number
  wordCount: number
  // 最后修改时间：已加载章节取后端派生的文件 mtime，本地未保存的编辑取标脏那一刻
  updatedAt?: string
  // 屏幕上这份**所依据的磁盘那一版**的指纹（GET /chapter 的 content_hash）。
  // ⚠️ 它不是"屏幕这份正文的哈希"：作者改了多少都不该让它变，只有从磁盘重读
  // 或保存成功之后才推进它。唯一用途是保存时带回去做基线校验 ——
  // 少了它，AI 当场落盘的改动会被作者一按保存静默盖掉（实测事故：一轮 108 秒
  // 改写同一章 12 次，屏幕一直停在第 0 版）。没加载过正文的章节没有这一格，
  // 那一次保存就退化成"不做校验"，绝不能拿猜出来的值冒充基线。
  contentHash?: string
}

// 作品接口（本地项目）
export interface Novel {
  id: string  // 6 位字符串 ID
  work_name: string  // 作品名称
  novel_genre: string  // 小说类型
  writing_style?: string  // 写作风格
  core_selling_point?: string  // 核心卖点
  target_audience?: string  // 目标读者
  protagonist_archetype?: string  // 主角原型
  core_theme?: string  // 核心主题
  status?: 'draft' | 'published' | 'completed'
  cover_image?: string  // 封面图片URL
  total_words?: number  // 总字数
  chapters: Chapter[]  // 章节列表（必需，默认为空数组）
  volumes?: Array<{
    id: string
    title: string
    order: number
    createdAt?: string
    updatedAt?: string
  }>
  user_id?: number
  created_at?: string
  updated_at?: string
}

// 状态接口
interface NovelState {
  // 已打开的作品列表
  openedNovels: Novel[]

  // 当前激活的作品
  currentNovel: Novel | null
  currentChapter: Chapter | null

  // 🔥 编辑器顶部已打开的章节 tab：数组顺序即展示顺序，同一章节只会出现一次。
  // 激活项不在此重复记录——currentChapter 是唯一真源。
  openedChapterIds: string[]

  // 当前视图：'editor' 表示编辑页，'empty' 表示空编辑器（无作品引导），'outline-detail' 表示大纲详情页。
  // ⚠️ 这里曾经有过第四档 'outline-canvas'（大纲画布占主区）—— 2026-11-03 同一天作者把画布要成了
  // 弹窗（「画布使用弹窗形式，这样方便用户操作」），那一档**整条撤掉**：弹窗盖在正文上，
  // 主区不必知道有这一屏。留着一档没人走的视图 = 下一句"画布在哪"就有了两个答案。
  currentView: 'editor' | 'outline-detail' | 'empty'
  currentTemplateId: string | null  // 当前查看的模板 ID
  importedTemplates: OutlineTemplate[]  // 导入的模板列表
  deletedTemplateIds: string[]  // 已删除的模板 ID 列表（用于隐藏内置模板）

  // 编辑器状态
  // 🔥 未保存修改按章节记账（键存在即为脏）。此前是单个全局 isEditing + 3 秒计时器，
  // 计时器未到时切走，脏信息就永久丢失：内容只活在内存，再没有谁去落盘。
  // 现在脏与计时器解耦，切章/切 tab/关 tab/切作品前都能无条件 flush 那一章。
  dirtyChapterIds: Record<string, true>
  /**
   * 🔥 磁盘被 AI 改过、而屏幕上还是作者自己那份的章（键存在 = 编辑器顶部该拦一条横幅）。
   *
   * 为什么需要这一格：`chapter_saved` 过去只刷章节列表，而列表那一路明写"正文一律保留
   * 本地那一份"。于是实测过的事故：AI 一轮内改写同一章 12 次，作者屏幕上一直是第 0 版，
   * 他一按保存就把 AI 那一版整章盖回去，全过程零提示。屏幕与磁盘的不一致必须**有形状**，
   * 而它的形状只能是"拦下来问作者"，不能是一个他自己看不到的布尔。
   *
   * 值里的 `baselineVersion` 是**分叉基线**：记下这条横幅拉起来那一刻的最新版本号。
   * AI 每次改写都先把"它要覆盖掉的那一版"落成快照，所以那一刻的最新一版就是
   * 作者屏幕上这份最后落盘的样子 —— 「看差异」拿它和磁盘现在那份比，比的才是
   * "AI 这一轮到底改了什么"。晚一步再取就取到 AI 倒数第二次改之前的那一版，
   * 差异只剩最后一次，等于少报。null = 那一章还没有任何版本可比（横幅上就不给「看差异」）。
   */
  externalChapterSaves: Record<string, { baselineVersion: number | null }>
  /**
   * 这一章的保存被**基线校验**拦下过（409 `external_modification`）⇒ 暂停自动重试。
   *
   * 为什么必须暂停而不是照旧每 3 秒再撞一次：那一种失败**不会因为再试而变成成功**，
   * 它要的是作者做一次选择。让防抖一直撞墙，得到的只是刷屏的提示，
   * 而刷屏的下场是作者把提示当噪声关掉 —— 那时这条拦截才真的等于没有
   * （同 `noteSaveOutcome` 为了不去重复报而设计的理由）。
   * 解锁只有三条路：横幅里「用 AI 的版本」（追平磁盘）、「用我这份覆盖」（作者明说一次），
   * 或换作品/关章时整片清掉。
   */
  saveBlocked: Record<string, boolean>
  /**
   * 一次性放行标记：作者已经在横幅里明说"用我手上这份覆盖磁盘上那一版"。
   *
   * 只允许**一次**保存不带基线，用完立刻抹掉 —— 留着它等于给这一章永久关掉拦截，
   * 而那正是本条要堵的那类静默覆盖。AI 那一版不会因此消失：`save_content` 在覆盖前
   * 先把盘上那份落成版本快照，作者退得回来。
   */
  overwriteFromLocal: Record<string, boolean>
  /**
   * 最近一次"这一章被写到了磁盘"的信号（章 id + 递增号）。
   *
   * 版本历史栏的 `refreshKey` 过去只在 ⌘S 成功后自增，所以 AI 落盘产出的新版本
   * 在列表里看不见 —— 作者要退到"AI 改之前那一版"时，那里根本没有那一版。
   */
  diskSaveSignal: { chapterId: string; seq: number } | null
  isSaving: boolean
  lastSaved: Date | null
  // 最近一次保存没成时那句话（null = 目前保存得顺）。
  // 存在的理由只有一个：防抖每 3 秒就会重试一次，那句提示得靠它判断"是不是第一次坏"，
  // 既不能静默也不能刷屏（⌘S 那一侧不受这个限制，见 noteSaveOutcome 的 announce）。
  // 它是"这一刻这台机器写不进去"，不是上次会话的状态，所以不进 partialize
  // （重启后第一次保存会重新判一次，那时再报也来得及）。
  saveRejection: string | null

  // 侧边栏状态
  sidebarOpen: boolean

  // 本窗口当前作品的路径。故意不落盘（见文件末尾 partialize 的说明）：
  // 它是"这个窗口正在编辑哪部书"，不是"上次会话打开过哪部书"
  lastOpenedProjectPath: string | null

  // Actions
  setLastOpenedProjectPath: (path: string | null) => void
  setCurrentNovel: (novel: Novel | null) => void
  // 作品改名后同步展示名（work_id 不变，所以只改名字这一个字段）
  renameCurrentNovel: (workName: string) => void
  setCurrentChapter: (chapter: Chapter | null) => void
  // 🔥 打开章节的唯一入口（已打开则只切换，不重复开 tab）
  openChapter: (chapterId: string) => Promise<void>
  // 🔥 恢复这本书上次会话结束时的 tab（应用重启 / 重新打开作品）。
  // 快照自己按 currentNovel.id 读，调用方不必先捞一遍章节列表。
  restoreTabs: () => Promise<void>
  closeChapterTab: (chapterId: string) => Promise<void>
  // 返回是否成功取到正文——openChapter 据此决定要不要留这个 tab
  refreshChapter: (chapterId: string) => Promise<boolean>
  refreshChapterList: () => Promise<void>
  /**
   * AI 把某一章写到了磁盘 —— 屏幕要么**追平**，要么**拦下**，绝不静默落后。
   *
   * 判据就是 `dirtyChapterIds`：不脏 ⇒ 屏幕上那份已经等于磁盘上此前那份，直接重读；
   * 脏 ⇒ 作者手上有没保存的字，这一章**绝对不许覆盖屏幕**（那才是丢稿），
   * 改为记下"磁盘已被 AI 改过而你没看到"，由编辑器顶部那条横幅去问作者。
   */
  noteExternalChapterSave: (chapterId: string) => Promise<void>
  /**
   * 作者选了「用 AI 的版本」：丢掉本地未保存的那份，从磁盘重读。
   *
   * 先清脏再重读，顺序不能反：防抖计时器随时可能抢在重读之后落一次盘，
   * 带着脏标记的那一次会把作者手上那份（AI 之前的样子）写回磁盘，
   * 于是"用 AI 的版本"这一句刚刚说出口就被自己盖掉。
   * 重读失败时把脏标记原样还回去 —— 作者的字既没落盘也没被丢，横幅也还在。
   */
  discardLocalAndReload: (chapterId: string) => Promise<boolean>
  /** 这一章的屏幕与磁盘已经对齐（追平、作者选了本地、或本地已落盘）：横幅撤下 */
  clearExternalChapterSave: (chapterId: string) => void
  setCurrentView: (view: 'editor' | 'outline-detail' | 'empty', templateId?: string) => void
  closeNovel: (novelId: string) => void
  updateChapterContent: (chapterId: string, content: string) => void
  // 🔥 未保存记账：只在真实用户输出处标脏，从后端拉回的内容不标
  markChapterDirty: (chapterId: string, dirty?: boolean) => void
  // 落盘指定章节；该章不脏则直接返回 false（不发无谓请求）。返回是否真的保存成功。
  saveChapterNow: (chapterId: string) => Promise<boolean>
  /**
   * 解掉某一章的"暂停保存"（409 external_modification 之后挂上的那把锁）。
   * 追平磁盘、作者选了覆盖、或换作品时调用；不脏的章没有它也会是空操作。
   */
  unblockChapterSave: (chapterId: string) => void
  /**
   * 作者明说"用我手上这份覆盖磁盘那一版"：放行**一次**不带基线的保存并撤下横幅。
   * 整条链上唯一能绕过基线校验的入口，返回值即那一次保存的结果。
   */
  overwriteWithLocal: (chapterId: string) => Promise<boolean>
  setLastSaved: (date: Date) => void
  // 记一笔保存的结果：null = 这次真的写进磁盘了。没写进去时报一次即可（⌘S 与防抖自动
  // 保存共用这一处，见 saveRejection）；`announce` 给 ⌘S 用 —— 作者主动按的那一次
  // 无论此前是否已经报过，都必须当场有回音。
  noteSaveOutcome: (rejection: string | null, announce?: boolean) => void
  toggleSidebar: () => void
  addChapter: (title: string) => Promise<Chapter | null>
  deleteChapter: (chapterId: string) => Promise<void>
  renameChapter: (chapterId: string, title: string) => Promise<void>
  reorderChapters: (chapters: Chapter[]) => void
  // 导入模板相关
  addImportedTemplate: (template: OutlineTemplate) => void
  removeImportedTemplate: (templateId: string) => void
  deleteTemplate: (templateId: string) => void
}

// 🔥 关闭 tab 后挑相邻 tab：优先右侧（同索引），越界则取新的末尾；全空返回 null。
// removedIndex < 0 表示目标本来不在 tab 列表里（如当前章节由别处直接置入），此时取末尾。
function pickNeighborTab(openedIds: string[], removedIndex: number): string | null {
  const remaining = openedIds.filter((_, i) => i !== removedIndex)
  if (remaining.length === 0) return null
  const at = removedIndex < 0 ? remaining.length - 1 : Math.min(removedIndex, remaining.length - 1)
  return remaining[at] ?? null
}

// 🔥 tab 快照的唯一写入点：文件末尾那个订阅。这里只放它的双闩状态
// （上一次镜像了哪本书的哪份 tab）——判据本身是纯函数 shouldWriteTabs，在 lib/sessionTabs 里有测试。
let mirror: MirroredTabs | null = null

// 🔥 索引覆盖度不再逐章维护在章节对象上：
// 它不是"某一章的属性"，而是作品级事实，判定口径唯一在
// GET /api/global-index/coverage（侧栏徽标）与 index_status 工具（agent）两处消费。

export const useNovelStore = create<NovelState>()(
  devtools(
    persist(
      (set, get) => ({
        // 初始状态
        openedNovels: [],
        currentNovel: null,
        currentChapter: null,
        openedChapterIds: [],
        currentView: 'empty' as 'editor' | 'outline-detail' | 'empty',
        currentTemplateId: null,
        importedTemplates: [],
        deletedTemplateIds: [],
        dirtyChapterIds: {} as Record<string, true>,
        externalChapterSaves: {} as Record<string, { baselineVersion: number | null }>,
        saveBlocked: {} as Record<string, boolean>,
        overwriteFromLocal: {} as Record<string, boolean>,
        diskSaveSignal: null as { chapterId: string; seq: number } | null,
        isSaving: false,
        lastSaved: null,
        saveRejection: null,
        sidebarOpen: true,
        lastOpenedProjectPath: null,

        // Actions
        setLastOpenedProjectPath: (path) => set({ lastOpenedProjectPath: path }),

        setCurrentView: (view: 'editor' | 'outline-detail' | 'empty', templateId?: string) => {
          set({ currentView: view, currentTemplateId: templateId || null })
        },

        setCurrentNovel: (novel) => {
          if (novel) {
            const { openedNovels, openedChapterIds, currentChapter, currentNovel } = get()
            if (!openedNovels.find(n => n.id === novel.id)) {
              set({ openedNovels: [...openedNovels, novel] })
            }
            // 🔥 换书与"同一本书刷新"是两回事，判据只能是 work_id。
            // 原来这里靠"章节 id 是否属于新书"过滤 tab / 当前章节 / 脏账目，但章节 id 形如
            // chapter_00001，每本书都有它 —— 过滤等于没过滤：旧书的 tab 会留在新书的 tab 条上，
            // 旧书某一章的正文和未保存标记还会挂到新书的同名章上，一次自动保存就写进别的书。
            const switched = currentNovel?.id !== novel.id
            if (switched) {
              set({
                currentNovel: novel,
                currentView: 'editor',
                currentChapter: null,
                openedChapterIds: [],
                dirtyChapterIds: {},
                // 章 id 是"第几章"那种号，跨作品会撞：留着旧作品的"磁盘被 AI 改过"标记
                // 会在新书的同名章上拉起一条毫不相干的横幅；同理，旧书某章的"暂停保存"
                // 与"放行覆盖"挂到新书上，会既拦住一次正常保存、又放开一次该拦的覆盖
                externalChapterSaves: {},
                saveBlocked: {},
                overwriteFromLocal: {},
              })
              return
            }
            const owns = (id: string) => novel.chapters.some((ch) => ch.id === id)
            // 脏账目同样只保留属于这个作品的章节
            const dirtyChapterIds = Object.fromEntries(
              Object.entries(get().dirtyChapterIds).filter(([id]) => owns(id))
            )
            const externalChapterSaves = Object.fromEntries(
              Object.entries(get().externalChapterSaves).filter(([id]) => owns(id))
            )
            const saveBlocked = Object.fromEntries(
              Object.entries(get().saveBlocked).filter(([id]) => owns(id))
            )
            const overwriteFromLocal = Object.fromEntries(
              Object.entries(get().overwriteFromLocal).filter(([id]) => owns(id))
            )
            set({
              currentNovel: novel,
              currentView: 'editor',
              currentChapter:
                currentChapter && owns(currentChapter.id) ? currentChapter : null,
              openedChapterIds: openedChapterIds.filter(owns),
              dirtyChapterIds,
              externalChapterSaves,
              saveBlocked,
              overwriteFromLocal,
            })
          } else {
            set({
              currentNovel: null,
              currentChapter: null,
              openedChapterIds: [],
              dirtyChapterIds: {},
              externalChapterSaves: {},
            })
          }
        },

        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),

        // 作品改名：id（= work_id）是身份，绝不变；这里只换作者看到的名字。
        // openedNovels 里也存着一份作品对象，不同步的话切回这个 tab 会看到旧名。
        renameCurrentNovel: (workName) => {
          const { currentNovel } = get()
          if (!currentNovel) return
          set({
            currentNovel: { ...currentNovel, work_name: workName },
            openedNovels: get().openedNovels.map((n) =>
              n.id === currentNovel.id ? { ...n, work_name: workName } : n
            ),
          })
        },

        // 🔥 打开章节的唯一入口：同一章节永不重复出现在 tab 条上。
        // 已打开时只切回 store 里的内容——绝不重新拉取，否则会覆盖尚未落盘的本地编辑。
        openChapter: async (chapterId) => {
          const { currentNovel, currentChapter } = get()
          if (!currentNovel) return

          const chapter = currentNovel.chapters.find((ch) => ch.id === chapterId)
          if (!chapter) return

          // 🔥 先冲刷要离开的章节：3 秒防抖未到期就切走时，这次编辑必须落盘，
          // 否则它只活在内存里，重载即丢。saveChapterNow 内部判脏，干净则是空操作。
          if (currentChapter && currentChapter.id !== chapterId) {
            await get().saveChapterNow(currentChapter.id)
          }

          // flush 之后重新取状态，不在 await 前的旧快照上做判断
          const { openedChapterIds, currentNovel: novel } = get()
          const latest = novel?.chapters.find((ch) => ch.id === chapterId)
          if (!latest) return

          if (openedChapterIds.includes(chapterId)) {
            set({ currentChapter: latest })
            // 🔥 恢复出来的 tab 只有格子没有正文（快照记的是 id，正文从不入盘）：
            // 点开这一格必须补拉，否则编辑器停在空文档上，看着像整章被清空了。
            // 拉失败不动这一格——它是作者上一会话亲手留下的，不该因一次网络抖动消失；
            // 没有正文的章节 saveChapterNow 会跳过，不存在覆盖风险。
            if (latest.content === undefined) await get().refreshChapter(chapterId)
            return
          }

          // 🔥 先入列再拉取（避免激活态与 tab 列表出现一帧不一致）；
          // 拉取失败则回收——留下一个「点了不再拉取、永远停在空文档」的 tab 比没有 tab 更糟
          set((s) => ({
            openedChapterIds: s.openedChapterIds.includes(chapterId)
              ? s.openedChapterIds
              : [...s.openedChapterIds, chapterId],
          }))
          if (!(await get().refreshChapter(chapterId))) {
            set((s) => ({
              openedChapterIds: s.openedChapterIds.filter((id) => id !== chapterId),
            }))
          }
        },

        // 🔥 恢复上次会话的 tab：只恢复"有哪几格、哪格是激活的"，
        // 非激活的格子故意不拉正文（一本书可能开着十几章，开应用不该十几次请求），
        // 等点到那一格时由 openChapter 现拉。激活那格走 openChapter 补正文，
        // 它是打开章节的唯一入口，恢复也不该另立一套流程。
        restoreTabs: async () => {
          const { currentNovel } = get()
          if (!currentNovel) return
          const tabs = loadTabsForWork(
            currentNovel.id,
            currentNovel.chapters.map((ch) => ch.id)
          )
          if (tabs.ids.length === 0) return
          set({ openedChapterIds: tabs.ids })
          if (tabs.activeId) await get().openChapter(tabs.activeId)
        },

        // 🔥 关闭 tab：仅移除入口，章节本体与已存内容不受影响。
        // 关掉的是当前 tab 时激活相邻 tab（其内容已在 store 中，无需再拉取）。
        closeChapterTab: async (chapterId) => {
          const { openedChapterIds, currentChapter } = get()
          if (!openedChapterIds.includes(chapterId)) return

          // 🔥 关掉正在编辑的 tab 同样要先冲刷，理由同 openChapter
          if (currentChapter?.id === chapterId) {
            await get().saveChapterNow(chapterId)
          }

          // 🔥 下面整体基于 flush **之后**的最新状态计算：
          // await 期间列表可能已被其它动作改过，用 await 前的旧快照覆盖会丢变更。
          set((s) => {
            if (!s.currentNovel) return s
            const index = s.openedChapterIds.indexOf(chapterId)
            if (index === -1) return s

            const nextIds = s.openedChapterIds.filter((id) => id !== chapterId)
            if (s.currentChapter?.id !== chapterId) {
              return { openedChapterIds: nextIds }
            }

            const neighborId = pickNeighborTab(s.openedChapterIds, index)
            return {
              openedChapterIds: nextIds,
              currentChapter: neighborId
                ? s.currentNovel.chapters.find((ch) => ch.id === neighborId) ?? null
                : null,
            }
          })
        },

        refreshChapter: async (chapterId) => {
          const { currentNovel } = get()
          if (!currentNovel) return false

          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.getChapter(chapterId)

            if (response.success && response.chapter) {
              const chapter = currentNovel.chapters.find(ch => ch.id === chapterId)
              if (chapter) {
                const updatedChapter = {
                  ...chapter,
                  content: response.chapter.content,
                  wordCount: response.chapter.word_count || 0,
                  // 从磁盘重读 = 基线推进到磁盘这一版（这是唯一该刷新它的两个时机之一）
                  contentHash: response.chapter.content_hash
                }

                set((state) => {
                  if (!state.currentNovel) return state
                  const updatedChapters = state.currentNovel.chapters.map(ch =>
                    ch.id === chapterId ? updatedChapter : ch
                  )
                  return {
                    currentNovel: { ...state.currentNovel, chapters: updatedChapters },
                    currentChapter: updatedChapter
                  }
                })
                return true
              }
            }
            return false
          } catch (error) {
            console.error('加载章节失败:', error)
            return false
          }
        },

        refreshChapterList: async () => {
          const { currentNovel } = get()
          if (!currentNovel) return

          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.getChapters()

            if (response.success && response.chapters) {
              set((state) => {
                if (!state.currentNovel) return state
                // 列表接口只返回元数据，不带正文。以前这里给每章塞一个 content:''，
                // 于是"agent 存了一章 → 前端刷新列表"就把所有已加载章节的正文抹平；
                // 若那一章正脏着，下一次自动保存就把整章写成空文档。刷新只许改元数据。
                const loaded = new Map(state.currentNovel.chapters.map((ch) => [ch.id, ch]))
                const chapters: Chapter[] = response.chapters.map((ch: any) => {
                  const known = loaded.get(ch.id)
                  return {
                    id: ch.id,
                    title: ch.title,
                    content: known?.content,
                    // 基线必须跟着正文走：漏了这一格，"刷新一次章节列表"就把
                    // 已加载章节的基线抹成空，之后的保存全都不再校验 ——
                    // 而这正是 AI 覆盖作者、或作者覆盖 AI 的那条静默通道。
                    contentHash: known?.contentHash,
                    order: ch.order,
                    wordCount: ch.word_count || 0,
                    updatedAt: ch.updated_at,
                  }
                })
                const active = state.currentChapter
                const activeFresh = active
                  ? chapters.find((ch) => ch.id === active.id)
                  : undefined

                return {
                  currentNovel: {
                    ...state.currentNovel,
                    chapters,
                    total_words: chapters.reduce((sum, c) => sum + c.wordCount, 0),
                  },
                  // 激活章节同步元数据（标题/顺序/字数在 agent 那边可能已经变了）。
                  // 正文这里一律不动 —— 这一条只管清单，"让屏幕追平磁盘"是
                  // noteExternalChapterSave 的活，因为只有它知道那一章脏不脏
                  // （脏的时候覆盖屏幕就是丢稿，见那里）。
                  // ⚠️ 从前这句的理由写的是"编辑器显示的就是它，换掉等于丢掉未保存的输入"：
                  // 那个理由在 AI 会改写磁盘之后就作废了 —— 它把"作者没动过"的那种情形
                  // 也一并留在旧版上，于是屏幕永远落后于磁盘，而下一次保存会把落后那一份
                  // 整章写回去。保留本地只适用于**脏**的那一章。
                  currentChapter:
                    active && activeFresh
                      ? { ...activeFresh, content: active.content, title: active.title }
                      : state.currentChapter,
                }
              })

              console.log('📖 章节列表已刷新:', response.chapters.length, '个章节')
            }
          } catch (error) {
            console.error('刷新章节列表失败:', error)
          }
        },

        /**
         * AI 把某一章写到了磁盘：干净就追平，脏就拦下。
         *
         * 两条都会走到这里 —— `chapter_saved`（正文已落盘）与 `proposal_pending`
         * （新增一条未处置账目）是同一笔改动的两面，正文那一面由这个函数负责。
         */
        noteExternalChapterSave: async (chapterId) => {
          // 落盘一次 = 版本列表多一版（AI 改写前那一版已先落成快照）。
          // 不把这个信号送出去，作者在这一章的"版本历史"里根本找不到 AI 改之前那一版，
          // 而「全部收下」的 tooltip 与横幅都在指他去那里反悔。
          set((state) => {
            const prev = state.diskSaveSignal
            const seq = prev && prev.chapterId === chapterId ? prev.seq + 1 : 1
            return { diskSaveSignal: { chapterId, seq } }
          })

          const { currentNovel, dirtyChapterIds, externalChapterSaves } = get()
          // 这一章的正文从没加载过（作者没打开过它）：清单那一路会带回元数据，
          // 这里没有"屏幕上那份"要对齐，也没有东西会被覆盖 —— 什么都不用做
          const known = currentNovel?.chapters.find((ch) => ch.id === chapterId)
          if (!known || known.content === undefined) return

          if (dirtyChapterIds[chapterId]) {
            // 作者手上有没保存的字 ⇒ 绝对不许覆盖屏幕。
            // 只记一次：AI 一轮内改写同一章三五次是常态，重复覆盖基线会把差异缩成最后一次
            if (externalChapterSaves[chapterId]) return
            const { projectApi } = await import('@/api/project.api')
            let baselineVersion: number | null = null
            try {
              const res = await projectApi.getChapterVersions(chapterId)
              const list = res.versions || []
              baselineVersion = list.length ? list[list.length - 1].version : null
            } catch (error) {
              // 拿不到基线就不给「看差异」，但横幅必须照拉：
              // 少一个入口是小事，作者看不见"磁盘已经不是他那份"是丢稿
              console.warn('[novel] 取分叉基线版本失败:', error)
            }
            set((state) => ({
              externalChapterSaves: {
                ...state.externalChapterSaves,
                [chapterId]: { baselineVersion },
              },
            }))
            return
          }

          // 干净 ⇒ 屏幕上那份没有任何东西会丢，直接从磁盘重读（编辑器自然重渲染）
          if (await get().refreshChapter(chapterId)) {
            get().clearExternalChapterSave(chapterId)
          }
        },

        clearExternalChapterSave: (chapterId) => {
          if (!get().externalChapterSaves[chapterId]) return
          set((state) => {
            const next = { ...state.externalChapterSaves }
            delete next[chapterId]
            return { externalChapterSaves: next }
          })
        },

        discardLocalAndReload: async (chapterId) => {
          get().markChapterDirty(chapterId, false)
          const ok = await get().refreshChapter(chapterId)
          if (!ok) {
            // 重读没成：把脏标记还回去，作者的字仍然只在内存里 —— 横幅也留在原地。
            // 这一步不能省：清脏而没换回正文，等于把"我还没保存"这个事实也一起丢了
            get().markChapterDirty(chapterId, true)
            return false
          }
          get().clearExternalChapterSave(chapterId)
          return true
        },

        closeNovel: (novelId) => {
          const { openedNovels, currentNovel } = get()
          const newOpenedNovels = openedNovels.filter(n => n.id !== novelId)
          set({ openedNovels: newOpenedNovels })

          if (currentNovel?.id === novelId) {
            set({
              currentNovel: null,
              currentChapter: null,
              currentView: 'empty',
              openedChapterIds: [],
              dirtyChapterIds: {},
              externalChapterSaves: {},
            })
          }
        },

        updateChapterContent: (chapterId, content) =>
          set((state) => {
            if (!state.currentNovel) return state
            const updatedChapters = state.currentNovel.chapters.map((ch) =>
              ch.id === chapterId
                ? { ...ch, content, updatedAt: new Date().toISOString() }
                : ch
            )
            return {
              currentNovel: { ...state.currentNovel, chapters: updatedChapters },
              currentChapter: state.currentChapter?.id === chapterId
                ? { ...state.currentChapter, content }
                : state.currentChapter,
            }
          }),

        // 🔥 标脏/清脏。只在真实用户输入处调用；从后端拉回的内容不标（那不是待保存的修改）。
        markChapterDirty: (chapterId, dirty = true) =>
          set((state) => {
            if (!dirty) {
              if (!(chapterId in state.dirtyChapterIds)) return state
              const next = { ...state.dirtyChapterIds }
              delete next[chapterId]
              return { dirtyChapterIds: next }
            }
            if (state.dirtyChapterIds[chapterId]) return state
            return { dirtyChapterIds: { ...state.dirtyChapterIds, [chapterId]: true } }
          }),

        // 🔥 落盘指定章节：不脏直接返回 false，避免切章时刷一堆无谓写盘请求。
        // 保存失败**保留脏标记**——下一章切换时会再试一次，不会静默丢掉编辑。
        saveChapterNow: async (chapterId) => {
          const { currentNovel, dirtyChapterIds, saveBlocked } = get()
          if (!currentNovel || !dirtyChapterIds[chapterId]) return false
          // 被基线拦下过的章不再自动重试（理由见 state 里 `saveBlocked` 那段）：
          // 脏标记照旧留着，作者的字一个都不会丢，丢的只是"再撞一次墙"这件事
          if (saveBlocked[chapterId]) return false

          const chapter = currentNovel.chapters.find((ch) => ch.id === chapterId)
          if (!chapter) {
            get().markChapterDirty(chapterId, false)
            return false
          }

          // 正文没加载过就不许保存：/chapters 列表只带元数据，此时 content 是 undefined，
          // 按空串写下去就是把整章清空。脏标记只可能来自编辑器，正常流程到不了这里，
          // 真到了说明状态不一致，宁可跳过这轮也不要覆盖用户内容。
          if (chapter.content === undefined) {
            console.warn('⚠️ 章节正文未加载，跳过保存:', chapterId)
            return false
          }

          let content = chapter.content
          if (isEmptyContent(content)) {
            content = ''
            get().updateChapterContent(chapterId, content)
          }

          // 作者已经在横幅里明说过"用我这份覆盖" ⇒ 这一次不带基线（一次性，用完就抹）。
          // 没有 `contentHash` 时也发不出去校验：宁可不拦，也不能拿猜出来的值当基线
          // 让每一次正常保存都被误拒 —— 那是把作者支去做错的事（同 `_backup_refusal` 那条理由）。
          const force = !!get().overwriteFromLocal[chapterId]
          if (force) {
            set((s) => {
              const next = { ...s.overwriteFromLocal }
              delete next[chapterId]
              return { overwriteFromLocal: next }
            })
          }
          const baseHash = force ? null : chapter.contentHash ?? null

          set({ isSaving: true })
          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.saveChapter(chapterId, content, false, baseHash)

            // 以后端字数为准回写（不碰 content，避免打断正在输入的光标）
            const backendWordCount = response.word_count || 0
            // 基线跟着推进到"刚写下去的这一版"（后端读回磁盘算的，不是我们猜的）：
            // 不推进它，下一次保存会拿旧指纹去比，自己刚写的那版反倒成了"被别人改过"
            const backendHash = response.content_hash || null
            set((s) => {
              if (!s.currentNovel) return s
              const chapters = s.currentNovel.chapters.map((ch) =>
                ch.id === chapterId
                  ? { ...ch, wordCount: backendWordCount, contentHash: backendHash ?? ch.contentHash }
                  : ch
              )
              return {
                currentNovel: { ...s.currentNovel, chapters },
                currentChapter:
                  s.currentChapter?.id === chapterId
                    ? { ...s.currentChapter, wordCount: backendWordCount }
                    : s.currentChapter,
              }
            })
            // 🔥 只有磁盘内容确实等于本次保存的内容时才清脏：
            // 保存期间用户可能又敲了字（或被并发请求覆盖），此时必须保持脏标记，
            // 否则后一次编辑会被判为已保存而丢失。
            const latest = get().currentNovel?.chapters.find((ch) => ch.id === chapterId)
            if (latest?.content === content) {
              get().markChapterDirty(chapterId, false)
              // 写盘成功 ⇒ 屏幕与磁盘已经是同一份：那条"AI 改过而你没看到"的横幅
              // 说的不再是事实，留着它就是在指一个已经不存在的不一致
              get().clearExternalChapterSave(chapterId)
              // 写盘成了 ⇒ 那条"暂停重试"也跟着解掉，否则下一次真冲突时它已经不成立了
              get().unblockChapterSave(chapterId)
            }
            set({ isSaving: false, lastSaved: new Date() })
            get().noteSaveOutcome(null)
            console.log('📖 章节已保存', chapterId, backendWordCount, '字')
            return true
          } catch (error) {
            console.error('自动保存失败:', error)
            if (isExternalModification(error)) {
              // 磁盘已经不是屏幕上这份所依据的那一版 ⇒ 这次保存被拒是**故意的**。
              // 三件事必须同时成立，少一件就回到老问题：
              // ① 脏标记留着（作者的字只在内存里，清掉它才是真丢稿）；
              // ② 横幅拉起来，把"屏幕 ≠ 磁盘"说到他眼前并给三个出口
              //    （`noteExternalChapterSave` 认的正是"这一章脏"这一条，直接复用，
              //     不另写一份拉起逻辑——两处各拉一套迟早各说一套）；
              // ③ 暂停自动重试，让那句话有时间被读，而不是每 3 秒再撞一次同一堵墙。
              get().noteExternalChapterSave(chapterId)
              set((s) => ({
                isSaving: false,
                saveBlocked: { ...s.saveBlocked, [chapterId]: true },
              }))
              get().noteSaveOutcome(
                saveRejectionText(
                  error,
                  '这一章在磁盘上已经被改过了，这次保存被拒绝：你写的字还在编辑器里。' +
                    '请在顶部那条提示里选一次，别继续按保存。'
                )
              )
              return false
            }
            // 🔥 失败不许只活在 console 里。后端现在会**主动拒绝覆盖**（旧版存不进
            // 版本库时 409 reason=version_backup_failed），磁盘上的正文一字未动 ——
            // 这是有意为之的一次"没存成"，作者必须知道自己没存成，否则它与静默丢稿
            // 只隔一层窗户纸。标题栏那个"未保存"是事实，但没说清"我写的字还在不在、
            // 该怎么办"，而那正是作者这一刻唯一关心的问题。
            get().noteSaveOutcome(
              saveRejectionText(
                error,
                '这次没能保存到磁盘：你写的字还在编辑器里，稍后会自己重试'
              )
            )
            set({ isSaving: false })
            return false
          }
        },

        unblockChapterSave: (chapterId) => {
          if (!get().saveBlocked[chapterId]) return
          set((s) => {
            const next = { ...s.saveBlocked }
            delete next[chapterId]
            return { saveBlocked: next }
          })
        },

        /**
         * 作者明说"用我手上这一份覆盖磁盘那一版"——横幅里的第三个出口。
         *
         * 这是整条链上**唯一**允许绕过基线校验的地方，而且只放行一次保存
         * （`saveChapterNow` 取用后立即抹掉标记）。它不是"关掉拦截"：
         * 拦截要防的是"谁都没注意的一次覆盖"，而这里作者刚刚亲口选了覆盖。
         * AI 那一版也不会消失——`save_content` 在覆盖前先把盘上那份落成版本快照。
         */
        overwriteWithLocal: async (chapterId) => {
          set((s) => ({
            overwriteFromLocal: { ...s.overwriteFromLocal, [chapterId]: true },
          }))
          get().clearExternalChapterSave(chapterId)
          get().unblockChapterSave(chapterId)
          return get().saveChapterNow(chapterId)
        },

        setLastSaved: (date) => set({ lastSaved: date }),

        noteSaveOutcome: (rejection, announce = false) => {
          // 已经在报过一次的前提下不重复报：防抖每 3 秒重试一次，每次都 toast 就是刷屏，
          // 而刷屏的下场是作者把这条提示当成噪声关掉 —— 那时它才真的等于没有。
          // ⌘S 是作者主动按的，那一侧给 announce=true：按了就得有回音。
          if (rejection && (announce || !get().saveRejection)) toast.error(rejection, 8000)
          set({ saveRejection: rejection })
        },
        toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

        addChapter: async (title: string): Promise<Chapter | null> => {
          const state = get()
          if (!state.currentNovel) return null

          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.createChapter(title)

            if (response.success && response.chapter) {
              const chapter: Chapter = {
                id: response.chapter.id,
                title: response.chapter.title,
                // 新建章节确实是空文档（后端明写 content:""），这里的空是事实不是占位
                content: response.chapter.content ?? '',
                order: response.chapter.order,
                wordCount: response.chapter.word_count || 0,
                updatedAt: response.chapter.updated_at,
              }

              set((s) => {
                if (!s.currentNovel) return s
                const existingChapters = s.currentNovel.chapters.filter(ch => ch.id !== chapter.id)
                const chapters = [...existingChapters, chapter].sort((a, b) => a.order - b.order)
                return {
                  currentNovel: {
                    ...s.currentNovel,
                    chapters,
                    total_words: chapters.reduce((sum, c) => sum + c.wordCount, 0),
                  },
                  currentChapter: chapter,
                  // 🔥 新建即打开：新章节自动出现在 tab 条末尾
                  openedChapterIds: [
                    ...s.openedChapterIds.filter((id) => id !== chapter.id),
                    chapter.id,
                  ],
                }
              })

              console.log('📖 章节已创建', chapter.id)
              return chapter
            }
          } catch (error) {
            console.error('创建章节失败:', error)
            toast.error('创建章节失败，请重试')
            return null
          }

          return null
        },

        deleteChapter: async (chapterId) => {
          const state = get()
          if (!state.currentNovel) return

          const originalChapters = state.currentNovel.chapters
          const originalCurrentChapter = state.currentChapter
          const originalOpenedIds = state.openedChapterIds
          const originalDirty = state.dirtyChapterIds
          const removedIndex = originalOpenedIds.indexOf(chapterId)
          // 删除即放弃该章的未保存修改（不 flush——用户要的就是这篇消失）
          const nextDirty = Object.fromEntries(
            Object.entries(originalDirty).filter(([id]) => id !== chapterId)
          )

          set((s) => {
            if (!s.currentNovel) return s
            // 🔥 删的是当前 tab → 激活相邻 tab（相邻项必然未被删除）
            const isCurrent = s.currentChapter?.id === chapterId
            const neighborId = isCurrent ? pickNeighborTab(originalOpenedIds, removedIndex) : null
            return {
              currentNovel: {
                ...s.currentNovel,
                chapters: s.currentNovel.chapters.filter((c) => c.id !== chapterId),
              },
              currentChapter: !isCurrent
                ? s.currentChapter
                : (originalChapters.find((c) => c.id === neighborId) ?? null),
              openedChapterIds: originalOpenedIds.filter((id) => id !== chapterId),
              dirtyChapterIds: nextDirty,
            }
          })

          try {
            const { projectApi } = await import('@/api/project.api')
            await projectApi.deleteChapter(chapterId)
            console.log('📖 章节已删除', chapterId)
          } catch (error) {
            console.error('删除章节失败:', error)
            toast.error('删除章节失败，请重试')
            set((s) => {
              if (!s.currentNovel) return s
              return {
                currentNovel: { ...s.currentNovel, chapters: originalChapters },
                currentChapter: originalCurrentChapter,
                openedChapterIds: originalOpenedIds,
                dirtyChapterIds: originalDirty,
              }
            })
          }
        },

        renameChapter: async (chapterId, title) => {
          const state = get()
          if (!state.currentNovel) return

          try {
            set((s) => {
              if (!s.currentNovel) return s
              return {
                currentNovel: {
                  ...s.currentNovel,
                  chapters: s.currentNovel.chapters.map((ch) =>
                    ch.id === chapterId ? { ...ch, title } : ch
                  ),
                },
                currentChapter: s.currentChapter?.id === chapterId
                  ? { ...s.currentChapter, title }
                  : s.currentChapter,
              }
            })

            const { projectApi } = await import('@/api/project.api')
            await projectApi.renameChapter(chapterId, title)
            // 身份不随标题改变：不需要替换 tab / 脏账目 / chapters 里的 id。
            // 旧实现在这里换 new_chapter_id 并连带改文件名，一次改名会让
            // L1 索引与版本历史全部指向旧名，已提取的摘要被判成"从未提取"。
            console.log('📖 章节已重命名', chapterId, title)
          } catch (error) {
            console.error('重命名章节失败:', error)
          }
        },

        reorderChapters: (chapters) =>
          set((state) => {
            if (!state.currentNovel) return state
            return { currentNovel: { ...state.currentNovel, chapters } }
          }),

        // 添加导入的模板
        addImportedTemplate: (template: OutlineTemplate) => {
          set((state) => ({
            importedTemplates: [...state.importedTemplates, template]
          }))
        },

        // 删除导入的模板
        removeImportedTemplate: (templateId: string) => {
          set((state) => ({
            importedTemplates: state.importedTemplates.filter(t => t.id !== templateId)
          }))
        },

        // 删除模板（通用方法）
        deleteTemplate: (templateId: string) => {
          set((state) => {
            const isImported = state.importedTemplates.some(t => t.id === templateId)
            if (isImported) {
              return {
                importedTemplates: state.importedTemplates.filter(t => t.id !== templateId)
              }
            }
            return {
              deletedTemplateIds: [...state.deletedTemplateIds, templateId]
            }
          })
        },
      }),
      {
        name: 'novel-storage',
        // 🔥 lastOpenedProjectPath 故意不落盘：localStorage 在同一应用的所有窗口间共享，
        // 持久化它等于让 A 窗口的"上次打开"覆盖 B 窗口的，聚焦同步就会替别的窗口
        // 去 open 一个它并不想要的作品。它同时还是启动回退用的路径——作品一旦被
        // 移走或删除，那份持久化就变成一条必然失败的 /open，用户看到的是"作品打不开"。
        // "当前作品在哪"是本窗口的瞬时状态：活在本窗口内存里就够了。
        version: 1,
        // partialize 只管"往后写什么"，读回来时是把整份旧快照合并进 state：
        // 老版本已经把这个键写进了用户的 localStorage，不在这里抹掉，它会一路活下来，
        // 于是"停止持久化"只对全新安装成立，对恰好是最需要修的那台机器无效。
        migrate: (persisted: unknown, from: number) => {
          if (!persisted || typeof persisted !== 'object' || from >= 1) return persisted
          const { lastOpenedProjectPath, ...rest } = persisted as Record<string, unknown>
          if (lastOpenedProjectPath) {
            console.warn('🧹 丢弃持久化的 lastOpenedProjectPath：作品位置只认服务端', lastOpenedProjectPath)
          }
          return rest
        },
        partialize: (state) => ({
          currentNovel: state.currentNovel,
          currentChapter: state.currentChapter,
          // 🔥 openedChapterIds 故意不持久化：App 启动第一步就 setCurrentNovel(null)
          // 清空上次的作品残留，持久化它必然被抹掉，写进去只会留下一个永不生效的字段。
          // "上次开着哪几章"另有去处：文件末尾那份按作品分开的快照（lib/sessionTabs）。
          sidebarOpen: state.sidebarOpen,
          importedTemplates: state.importedTemplates,
          deletedTemplateIds: state.deletedTemplateIds,
        }),
      }
    )
  )
)

// 🔥 tab 快照的唯一写入点：把"此刻开着哪几章"镜像到 localStorage，重启后还是这几格。
// 挂在订阅上而不是散进各个 action——动 tab 的动作有六处，漏一处就是一处永久漂移。
// 写不写由 shouldWriteTabs 判（换书那一帧、与上次等价的那些帧都不许写），
// 这里只多挡一种：连作品都没有。App 启动第一步就是 setCurrentNovel(null)，
// 那时 tab 列表必然空着，照写就把上次会话的快照抹了 —— 功能会在每次重启后静默失效。
useNovelStore.subscribe((state) => {
  const { currentNovel, openedChapterIds, currentChapter } = state
  if (!currentNovel) {
    mirror = null
    return
  }
  const next: MirroredTabs = {
    workId: currentNovel.id,
    tabs: { ids: [...openedChapterIds], activeId: currentChapter?.id ?? null },
  }
  const write = shouldWriteTabs(mirror, next)
  mirror = next
  if (write) saveTabsForWork(next.workId, next.tabs)
})
