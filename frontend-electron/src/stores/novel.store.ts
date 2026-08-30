import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { OutlineTemplate } from '@/types/outline.types'
import { apiClient } from '@/api/client'
import { isEmptyContent } from '@/utils/wordCount'
import { toast } from '@/stores/toast.store'

// 章节接口
export interface Chapter {
  id: string  // 6位UUID
  title: string
  content: string
  order: number
  wordCount: number
  createdAt: string
  updatedAt: string
  pending?: boolean  // 是否待同步
  mentionedCharacters?: Array<{ id: string; name: string }>  // 提及的角色列表
  indexStatus?: 'indexed' | 'not_indexed' | 'failed' | 'unknown'  // L1数据提取状态
  vectorStatus?: 'indexed' | 'not_indexed' | 'failed' | 'unknown'  // L1向量索引状态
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

  // 当前视图：'editor' 表示编辑页，'empty' 表示空编辑器（无作品引导），'outline-detail' 表示大纲详情页
  currentView: 'editor' | 'outline-detail' | 'empty'
  currentTemplateId: string | null  // 当前查看的模板 ID
  importedTemplates: OutlineTemplate[]  // 导入的模板列表
  deletedTemplateIds: string[]  // 已删除的模板 ID 列表（用于隐藏内置模板）

  // 编辑器状态
  // 🔥 未保存修改按章节记账（键存在即为脏）。此前是单个全局 isEditing + 3 秒计时器，
  // 计时器未到时切走，脏信息就永久丢失：内容只活在内存，再没有谁去落盘。
  // 现在脏与计时器解耦，切章/切 tab/关 tab/切作品前都能无条件 flush 那一章。
  dirtyChapterIds: Record<string, true>
  isSaving: boolean
  lastSaved: Date | null

  // 侧边栏状态
  sidebarOpen: boolean

  // 上次打开的项目路径（用于自动恢复）
  lastOpenedProjectPath: string | null

  // Actions
  setLastOpenedProjectPath: (path: string | null) => void
  setCurrentNovel: (novel: Novel | null) => void
  setCurrentChapter: (chapter: Chapter | null) => void
  // 🔥 打开章节的唯一入口（已打开则只切换，不重复开 tab）
  openChapter: (chapterId: string) => Promise<void>
  closeChapterTab: (chapterId: string) => Promise<void>
  // 返回是否成功取到正文——openChapter 据此决定要不要留这个 tab
  refreshChapter: (chapterId: string) => Promise<boolean>
  refreshChapterList: () => Promise<void>
  setCurrentView: (view: 'editor' | 'outline-detail' | 'empty', templateId?: string) => void
  closeNovel: (novelId: string) => void
  updateChapterContent: (chapterId: string, content: string) => void
  // 🔥 未保存记账：只在真实用户输出处标脏，从后端拉回的内容不标
  markChapterDirty: (chapterId: string, dirty?: boolean) => void
  // 落盘指定章节；该章不脏则直接返回 false（不发无谓请求）。返回是否真的保存成功。
  saveChapterNow: (chapterId: string) => Promise<boolean>
  setLastSaved: (date: Date) => void
  toggleSidebar: () => void
  addChapter: (title: string) => Promise<Chapter | null>
  deleteChapter: (chapterId: string) => Promise<void>
  renameChapter: (chapterId: string, title: string) => Promise<void>
  reorderChapters: (chapters: Chapter[]) => void
  // L1 状态
  setChaptersL1Status: (l1Status: Record<string, boolean>) => void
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

// 🔥 异步查询 L1 状态，更新章节的 indexStatus
async function fetchL1Status(projectPath: string | null) {
  if (!projectPath) return
  try {
    const statusRes = await apiClient.get('/api/global-index/stats', {
      params: { project_path: projectPath }
    })
    const stats = statusRes.data

    if (!stats || !stats.l1_status) return

    useNovelStore.getState().setChaptersL1Status(stats.l1_status)
  } catch (e) {
    console.debug('L1 状态查询失败（非关键）:', e)
  }
}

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
        isSaving: false,
        lastSaved: null,
        sidebarOpen: true,
        lastOpenedProjectPath: null,

        // Actions
        setLastOpenedProjectPath: (path) => set({ lastOpenedProjectPath: path }),

        setCurrentView: (view: 'editor' | 'outline-detail' | 'empty', templateId?: string) => {
          set({ currentView: view, currentTemplateId: templateId || null })
        },

        setCurrentNovel: (novel) => {
          if (novel) {
            const { openedNovels, openedChapterIds } = get()
            if (!openedNovels.find(n => n.id === novel.id)) {
              set({ openedNovels: [...openedNovels, novel] })
            }
            // 🔥 切换项目时校验当前章节与已打开 tab 是否属于新项目；
            // 否则清空/剔除，避免跨项目恢复失效章节 id 触发 404 或留下空白 tab
            const owns = (id: string) => novel.chapters.some((ch) => ch.id === id)
            const currentChapter = get().currentChapter
            // 脏账目同样只保留属于新作品的章节，否则旧作品的未保存标记会串到新作品上
            const dirtyChapterIds = Object.fromEntries(
              Object.entries(get().dirtyChapterIds).filter(([id]) => owns(id))
            )
            set({
              currentNovel: novel,
              currentView: 'editor',
              currentChapter:
                currentChapter && owns(currentChapter.id) ? currentChapter : null,
              openedChapterIds: openedChapterIds.filter(owns),
              dirtyChapterIds,
            })
          } else {
            set({
              currentNovel: null,
              currentChapter: null,
              openedChapterIds: [],
              dirtyChapterIds: {},
            })
          }
        },

        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),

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
                  indexStatus: response.chapter.index_status || 'unknown',
                  vectorStatus: response.chapter.vector_status || 'unknown'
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
          const { currentNovel, lastOpenedProjectPath } = get()
          if (!currentNovel) return

          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.getChapters()

            if (response.success && response.chapters) {
              const chapters: Chapter[] = response.chapters.map((ch: any) => ({
                id: ch.id,
                title: ch.title,
                content: ch.content || '',
                order: ch.order,
                wordCount: ch.word_count || 0,
                createdAt: ch.created_at || new Date().toISOString(),
                updatedAt: ch.updated_at || new Date().toISOString(),
                pending: false,
                indexStatus: ch.index_status || 'unknown',
                vectorStatus: ch.vector_status || 'unknown',
              }))

              set((state) => {
                if (!state.currentNovel) return state
                return {
                  currentNovel: {
                    ...state.currentNovel,
                    chapters,
                    total_words: chapters.reduce((sum, c) => sum + c.wordCount, 0),
                  }
                }
              })

              console.log('📖 章节列表已刷新:', chapters.length, '个章节')

              // 🔥 异步拉取 L1 状态，更新章节的 indexStatus
              fetchL1Status(lastOpenedProjectPath)
            }
          } catch (error) {
            console.error('刷新章节列表失败:', error)
          }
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
          const { currentNovel, dirtyChapterIds } = get()
          if (!currentNovel || !dirtyChapterIds[chapterId]) return false

          const chapter = currentNovel.chapters.find((ch) => ch.id === chapterId)
          if (!chapter) {
            get().markChapterDirty(chapterId, false)
            return false
          }

          let content = chapter.content
          if (isEmptyContent(content)) {
            content = ''
            get().updateChapterContent(chapterId, content)
          }

          set({ isSaving: true })
          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.saveChapter(chapterId, content)

            // 以后端字数为准回写（不碰 content，避免打断正在输入的光标）
            const backendWordCount = response.word_count || 0
            set((s) => {
              if (!s.currentNovel) return s
              const chapters = s.currentNovel.chapters.map((ch) =>
                ch.id === chapterId ? { ...ch, wordCount: backendWordCount } : ch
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
            }
            set({ isSaving: false, lastSaved: new Date() })
            console.log('📖 章节已保存', chapterId, backendWordCount, '字')
            return true
          } catch (error) {
            console.error('自动保存失败:', error)
            set({ isSaving: false })
            return false
          }
        },

        setLastSaved: (date) => set({ lastSaved: date }),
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
                content: response.chapter.content || '',
                order: response.chapter.order,
                wordCount: response.chapter.word_count || 0,
                createdAt: response.chapter.created_at || new Date().toISOString(),
                updatedAt: response.chapter.updated_at || new Date().toISOString(),
                pending: false,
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
                    ch.id === chapterId ? { ...ch, title, updatedAt: new Date().toISOString() } : ch
                  ),
                },
                currentChapter: s.currentChapter?.id === chapterId
                  ? { ...s.currentChapter, title, updatedAt: new Date().toISOString() }
                  : s.currentChapter,
              }
            })

            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.renameChapter(chapterId, title)

            if (response.new_chapter_id && response.new_chapter_id !== chapterId) {
              const newChapterId = response.new_chapter_id
              set((s) => {
                if (!s.currentNovel) return s
                return {
                  currentNovel: {
                    ...s.currentNovel,
                    chapters: s.currentNovel.chapters.map((ch) =>
                      ch.id === chapterId ? { ...ch, id: newChapterId } : ch
                    ),
                  },
                  currentChapter: s.currentChapter?.id === chapterId
                    ? { ...s.currentChapter, id: newChapterId }
                    : s.currentChapter,
                  // 🔥 章节 id 变了（改标题即改文件名），tab 与脏账目的 key 必须同步替换，
                  // 否则 tab 指向不存在的章节、未保存标记也再也清不掉
                  openedChapterIds: s.openedChapterIds.map((id) =>
                    id === chapterId ? newChapterId : id
                  ),
                  dirtyChapterIds: Object.fromEntries(
                    Object.entries(s.dirtyChapterIds).map(([id, v]) => [
                      id === chapterId ? newChapterId : id,
                      v,
                    ])
                  ),
                }
              })
              console.log('📖 章节已重命名', chapterId, '->', newChapterId, title)
            } else {
              console.log('📖 章节已重命名', title)
            }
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

        // 🔥 批量更新章节 L1 状态
        setChaptersL1Status: (l1Status: Record<string, boolean>) => {
          set((state) => {
            if (!state.currentNovel) return state
            return {
              currentNovel: {
                ...state.currentNovel,
                chapters: state.currentNovel.chapters.map((ch) => ({
                  ...ch,
                  indexStatus: l1Status[ch.id] ? 'indexed' : 'not_indexed',
                })),
              }
            }
          })
        },
      }),
      {
        name: 'novel-storage',
        partialize: (state) => ({
          currentNovel: state.currentNovel,
          currentChapter: state.currentChapter,
          // 🔥 openedChapterIds 故意不持久化：App 启动第一步就 setCurrentNovel(null)
          // 清空上次的作品残留，持久化它必然被抹掉，写进去只会留下一个永不生效的字段。
          sidebarOpen: state.sidebarOpen,
          importedTemplates: state.importedTemplates,
          deletedTemplateIds: state.deletedTemplateIds,
          lastOpenedProjectPath: state.lastOpenedProjectPath,
        }),
      }
    )
  )
)
