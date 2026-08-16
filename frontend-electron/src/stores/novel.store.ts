import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { OutlineTemplate } from '@/types/outline.types'
import { apiClient } from '@/api/client'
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

  // 当前视图：'dashboard' 表示首页，'editor' 表示编辑页，'outline-templates' 表示大纲模板页，'outline-detail' 表示大纲详情页
  currentView: 'dashboard' | 'editor' | 'outline-templates' | 'outline-detail'
  currentTemplateId: string | null  // 当前查看的模板 ID
  importedTemplates: OutlineTemplate[]  // 导入的模板列表
  deletedTemplateIds: string[]  // 已删除的模板 ID 列表（用于隐藏内置模板）

  // 编辑器状态
  isEditing: boolean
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
  refreshChapter: (chapterId: string) => Promise<void>
  refreshChapterList: () => Promise<void>
  setCurrentView: (view: 'dashboard' | 'editor' | 'outline-templates' | 'outline-detail', templateId?: string) => void
  closeNovel: (novelId: string) => void
  updateChapterContent: (chapterId: string, content: string) => void
  setIsEditing: (isEditing: boolean) => void
  setIsSaving: (isSaving: boolean) => void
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
        currentView: 'dashboard' as 'dashboard' | 'editor' | 'outline-templates' | 'outline-detail',
        currentTemplateId: null,
        importedTemplates: [],
        deletedTemplateIds: [],
        isEditing: false,
        isSaving: false,
        lastSaved: null,
        sidebarOpen: true,
        lastOpenedProjectPath: null,

        // Actions
        setLastOpenedProjectPath: (path) => set({ lastOpenedProjectPath: path }),

        setCurrentView: (view: 'dashboard' | 'editor' | 'outline-templates' | 'outline-detail', templateId?: string) => {
          set({ currentView: view, currentTemplateId: templateId || null })
        },

        setCurrentNovel: (novel) => {
          if (novel) {
            const { openedNovels, currentChapter } = get()
            if (!openedNovels.find(n => n.id === novel.id)) {
              set({ openedNovels: [...openedNovels, novel] })
            }
            // 🔥 切换项目时校验当前章节是否属于新项目；否则清空，避免跨项目恢复失效章节 id 触发 404
            const chapterStillValid =
              currentChapter && novel.chapters.some(ch => ch.id === currentChapter.id)
            set({
              currentNovel: novel,
              currentView: 'editor',
              currentChapter: chapterStillValid ? currentChapter : null,
            })
          } else {
            set({ currentNovel: null, currentChapter: null })
          }
        },

        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),

        refreshChapter: async (chapterId) => {
          const { currentNovel } = get()
          if (!currentNovel) return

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
              }
            }
          } catch (error) {
            console.error('加载章节失败:', error)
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
            set({ currentNovel: null, currentChapter: null, currentView: 'dashboard' })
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

        setIsEditing: (isEditing) => set({ isEditing }),
        setIsSaving: (isSaving) => set({ isSaving }),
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

          set((s) => {
            if (!s.currentNovel) return s
            return {
              currentNovel: {
                ...s.currentNovel,
                chapters: s.currentNovel.chapters.filter((c) => c.id !== chapterId),
              },
              currentChapter: s.currentChapter?.id === chapterId ? null : s.currentChapter,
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
          sidebarOpen: state.sidebarOpen,
          importedTemplates: state.importedTemplates,
          deletedTemplateIds: state.deletedTemplateIds,
          lastOpenedProjectPath: state.lastOpenedProjectPath,
        }),
      }
    )
  )
)
