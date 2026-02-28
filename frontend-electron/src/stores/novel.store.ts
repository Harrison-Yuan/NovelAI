import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { OutlineTemplate } from '@/types/outline.types'

// 章节接口
export interface Chapter {
  id: string  // 6位UUID
  title: string
  content: string
  order: number
  wordCount: number
  createdAt: string
  updatedAt: string
  volumeId?: string | null  // 6位UUID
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
  volumes?: Volume[]
  user_id?: number
  created_at?: string
  updated_at?: string
}

export interface Volume {
  id: string  // 6位UUID
  title: string
  order: number
  createdAt: string
  updatedAt: string
  pending?: boolean  // 是否待同步
}

// 状态接口
interface NovelState {
  // 已打开的作品列表
  openedNovels: Novel[]

  // 🔥 每个卷的当前页码（用于分页加载）
  volumeChapterPages: Record<string, number>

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
  addChapter: (chapter: Chapter) => void
  deleteChapter: (chapterId: string) => Promise<void>
  renameChapter: (chapterId: string, title: string) => Promise<void>
  reorderChapters: (chapters: Chapter[]) => void
  addVolume: (title: string) => Promise<Volume | null>
  renameVolume: (volumeId: string, title: string) => Promise<void>
  deleteVolume: (volumeId: string) => Promise<void>
  addChapterToVolume: (volumeId: string, title: string) => Promise<Chapter | null>
  loadVolumeChapters: (volumeId: string, page: number) => Promise<{ hasMore: boolean; totalChapters: number }>
  // 导入模板相关
  addImportedTemplate: (template: OutlineTemplate) => void
  removeImportedTemplate: (templateId: string) => void
  deleteTemplate: (templateId: string) => void
}

export const useNovelStore = create<NovelState>()(
  devtools(
    persist(
      (set, get) => ({
        // 初始状态
        openedNovels: [],
        volumeChapterPages: {},  // 🔥 每个卷的当前页码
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
            // 添加到已打开列表（如果不存在）
            const { openedNovels } = get()
            if (!openedNovels.find(n => n.id === novel.id)) {
              set({ openedNovels: [...openedNovels, novel] })
            }
            // 打开作品时设置为编辑器视图
            set({ currentNovel: novel, currentView: 'editor' })
          } else {
            // 关闭作品时只清除 novel，不改变 view
            set({ currentNovel: null })
          }
        },

        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),

        refreshChapter: async (chapterId) => {
          const { currentNovel } = get()
          if (!currentNovel) return

          try {
            // 🔥 调用 API 获取章节完整内容
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.getChapter(chapterId)

            if (response.success && response.chapter) {
              const chapter = currentNovel.chapters.find(ch => ch.id === chapterId)
              if (chapter) {
                // 更新章节内容和索引状态
                const updatedChapter = {
                  ...chapter,
                  content: response.chapter.content,
                  wordCount: response.chapter.word_count || 0,
                  indexStatus: response.chapter.index_status || 'unknown',  // L1 提取状态
                  vectorStatus: response.chapter.vector_status || 'unknown'  // 向量索引状态
                }

                // 更新状态
                set((state) => {
                  if (!state.currentNovel) return state

                  const updatedChapters = state.currentNovel.chapters.map(ch =>
                    ch.id === chapterId ? updatedChapter : ch
                  )

                  return {
                    currentNovel: {
                      ...state.currentNovel,
                      chapters: updatedChapters
                    },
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
          const { currentNovel } = get()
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
                volumeId: ch.volume_id || null,
                pending: false,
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
            }
          } catch (error) {
            console.error('刷新章节列表失败:', error)
          }
        },

        closeNovel: (novelId) => {
          const { openedNovels, currentNovel } = get()
          const newOpenedNovels = openedNovels.filter(n => n.id !== novelId)
          set({ openedNovels: newOpenedNovels })

          // 如果关闭的是当前作品，切换到首页
          if (currentNovel?.id === novelId) {
            set({ currentNovel: null, currentChapter: null, currentView: 'dashboard' })
          }
        },

        updateChapterContent: (chapterId, content) =>
          set((state) => {
            if (!state.currentNovel) return state

            // 注意：这里只更新 content，wordCount 由保存时单独更新
            const updatedChapters = state.currentNovel.chapters.map((ch) =>
              ch.id === chapterId
                ? {
                  ...ch,
                  content,
                  updatedAt: new Date().toISOString()
                }
                : ch
            )

            return {
              currentNovel: {
                ...state.currentNovel,
                chapters: updatedChapters,
              },
              currentChapter: state.currentChapter?.id === chapterId
                ? { ...state.currentChapter, content }
                : state.currentChapter,
            }
          }),

        setIsEditing: (isEditing) => set({ isEditing }),

        setIsSaving: (isSaving) => set({ isSaving }),

        setLastSaved: (date) => set({ lastSaved: date }),

        toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),

        addChapter: (chapter) =>
          set((state) => {
            if (!state.currentNovel) return state

            return {
              currentNovel: {
                ...state.currentNovel,
                chapters: [...state.currentNovel.chapters, chapter],
              },
            }
          }),

        deleteChapter: async (chapterId) => {
          const state = get()
          if (!state.currentNovel) return

          // 保存原始数据用于回滚
          const originalChapters = state.currentNovel.chapters
          const originalCurrentChapter = state.currentChapter

          // 1. 立即更新本地状态（乐观更新）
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

          // 2. 删除本地文件
          try {
            const { projectApi } = await import('@/api/project.api')
            await projectApi.deleteChapter(chapterId)
            console.log('📖 章节已删除', chapterId)
          } catch (error) {
            console.error('删除章节失败:', error)
            alert('删除章节失败，请重试')

            // 3. API 失败时回滚本地状态
            set((s) => {
              if (!s.currentNovel) return s
              return {
                currentNovel: {
                  ...s.currentNovel,
                  chapters: originalChapters,
                },
                currentChapter: originalCurrentChapter,
              }
            })
          }
        },

        renameChapter: async (chapterId, title) => {
          const state = get()
          if (!state.currentNovel) return

          try {
            // 先更新本地状态
            set((s) => {
              if (!s.currentNovel) return s
              return {
                currentNovel: {
                  ...s.currentNovel,
                  chapters: s.currentNovel.chapters.map((ch) =>
                    ch.id === chapterId ? { ...ch, title, updatedAt: new Date().toISOString() } : ch
                  ),
                },
                // 如果当前章节是被重命名的章节，也更新它
                currentChapter: s.currentChapter?.id === chapterId
                  ? { ...s.currentChapter, title, updatedAt: new Date().toISOString() }
                  : s.currentChapter,
              }
            })

            // 更新本地文件（会重命名文件）
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.renameChapter(chapterId, title)

            // 如果返回了新的章节 ID，需要更新 store
            if (response.new_chapter_id && response.new_chapter_id !== chapterId) {
              const newChapterId = response.new_chapter_id

              // 更新章节列表中的 ID
              set((s) => {
                if (!s.currentNovel) return s
                return {
                  currentNovel: {
                    ...s.currentNovel,
                    chapters: s.currentNovel.chapters.map((ch) =>
                      ch.id === chapterId ? { ...ch, id: newChapterId } : ch
                    ),
                  },
                  // 如果当前章节是被重命名的章节，也更新它的 ID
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
            // 失败时可以考虑回滚本地状态
          }
        },

        reorderChapters: (chapters) =>
          set((state) => {
            if (!state.currentNovel) return state

            return {
              currentNovel: {
                ...state.currentNovel,
                chapters,
              },
            }
          }),

        addVolume: async (title: string): Promise<Volume | null> => {
          const state = get()
          if (!state.currentNovel) return null

          try {
            const { projectApi } = await import('@/api/project.api')
            const response = await projectApi.createVolume(title)

            if (response.success && response.volume) {
              const volume: Volume = {
                id: response.volume.id,
                title: response.volume.title,
                order: response.volume.order,
                createdAt: response.volume.created_at || new Date().toISOString(),
                updatedAt: response.volume.updated_at || new Date().toISOString(),
              }

              // 更新本地状态
              set((s) => {
                if (!s.currentNovel) return s
                return {
                  currentNovel: {
                    ...s.currentNovel,
                    volumes: [...(s.currentNovel.volumes || []), volume],
                  },
                }
              })

              console.log('📖 卷已创建', volume.id)
              return volume
            }
          } catch (error) {
            console.error('创建卷失败:', error)
            alert('创建卷失败，请重试')
            return null
          }

          return null
        },

        renameVolume: async (volumeId, title) => {
          const state = get()
          if (!state.currentNovel) return

          try {
            // 更新本地文件
            const { projectApi } = await import('@/api/project.api')
            await projectApi.renameVolume(volumeId, title)

            // 更新本地状态
            set((s) => {
              if (!s.currentNovel || !s.currentNovel.volumes) return s
              return {
                currentNovel: {
                  ...s.currentNovel,
                  volumes: s.currentNovel.volumes.map((v) =>
                    v.id === volumeId ? { ...v, title, updatedAt: new Date().toISOString() } : v
                  ),
                },
              }
            })

            console.log('📖 卷已重命名', title)
          } catch (error) {
            console.error('重命名卷失败:', error)
            alert('重命名卷失败，请重试')
          }
        },

        deleteVolume: async (volumeId) => {
          const state = get()
          if (!state.currentNovel) return

          // 保存原始数据用���回滚
          const originalVolumes = state.currentNovel.volumes || []

          // 1. 立即更新本地状态（乐观更新）
          set((s) => {
            if (!s.currentNovel) return s
            const volumes = (s.currentNovel.volumes || []).filter((v) => v.id !== volumeId)
            return {
              currentNovel: {
                ...s.currentNovel,
                volumes,
              },
            }
          })

          // 2. 调用本地 API 删除
          try {
            const { projectApi } = await import('@/api/project.api')
            await projectApi.deleteVolume(volumeId)
            console.log('📖 卷已删除', volumeId)
          } catch (error: any) {
            console.error('删除卷失败:', error)
            const errorMessage = error.message || '删除卷失败，请重试'
            alert(errorMessage)

            // 3. API 失败时回滚本地状态
            set((s) => {
              if (!s.currentNovel) return s
              return {
                currentNovel: {
                  ...s.currentNovel,
                  volumes: originalVolumes,
                },
              }
            })
          }
        },

        addChapterToVolume: async (volumeId: string, title: string): Promise<Chapter | null> => {
          const state = get()
          if (!state.currentNovel) return null

          // 检查是否是本地项目
          const isLocalProject = state.currentNovel.id.length === 6

          if (isLocalProject) {
            // 本地项目：直接创建章节文件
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
                  volumeId: null,  // 本地项目暂不支持卷
                  pending: false,
                }

                // 更新本地状态（去重后添加）
                set((s) => {
                  if (!s.currentNovel) return s

                  // 🔥 去重：先移除可能存在的同 ID 章节，再添加新章节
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


                console.log('📖 本地项目：章节已创建', chapter.id)
                return chapter
              }
            } catch (error) {
              console.error('创建章节失败:', error)
              alert('创建章节失败，请重试')
              return null
            }
          }

          // 服务器项目：使用临时 ID 和异步同步
          let created: Chapter | null = null
          set((s) => {
            if (!s.currentNovel) return s
            const now = new Date().toISOString()
            // 使用 temp_ 前缀的字符串作为临时 ID
            const tempId = `temp_${Date.now()}_${Math.floor(Math.random() * 10000)}`
            const order = s.currentNovel.chapters.filter((c) => c.volumeId === volumeId).length + 1
            const chapter: Chapter = {
              id: tempId,
              title,
              content: '',
              order,
              wordCount: 0,
              createdAt: now,
              updatedAt: now,
              volumeId,
              pending: true  // 标记为待同步
            }
            const chapters = [...s.currentNovel.chapters, chapter]
            created = chapter
            return {
              currentNovel: {
                ...s.currentNovel,
                chapters,
                total_words: chapters.reduce((sum, c) => sum + c.wordCount, 0),
              },
              currentChapter: chapter,
            }
          })

          return created
        },

        // 加载卷的章节（本地项目兼容性方法，章节已在内存中）
        loadVolumeChapters: async (volumeId: string, _page: number = 1) => {
          const state = get()
          if (!state.currentNovel) return { hasMore: false, totalChapters: 0 }

          // 本地项目：所有章节已经在内存中，无需加载
          const chapters = state.currentNovel.chapters?.filter(ch => ch.volumeId === volumeId) || []
          console.log(`📖 本地项目：卷 ${volumeId} 的章节已在内存中，共 ${chapters.length} 个章节`)
          return { hasMore: false, totalChapters: chapters.length }
        },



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
            // 如果是导入的模板，直接从列表中移除
            const isImported = state.importedTemplates.some(t => t.id === templateId)
            if (isImported) {
              return {
                importedTemplates: state.importedTemplates.filter(t => t.id !== templateId)
              }
            }
            // 如果是内置模板，添加到已删除列表
            return {
              deletedTemplateIds: [...state.deletedTemplateIds, templateId]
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
          lastOpenedProjectPath: state.lastOpenedProjectPath,  // 持久化上次打开的项目路径
        }),
      }
    )
  )
)

