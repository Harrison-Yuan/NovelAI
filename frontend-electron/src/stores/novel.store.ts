import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { novelApi } from '@/api/novel.api'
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
}

// 作品接口（完全使用后端字段名，不做任何兼容）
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
  cover_image?: string  // 封面图片URL（后端字段名）
  total_words?: number  // 总字数（后端计算）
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

// ID 映射表：本地临时 ID -> 服务器真实 ID
interface IdMapping {
  [tempId: string]: string
}

// 状态接口
interface NovelState {
  // 已打开的作品列表
  openedNovels: Novel[]

  // 当前激活的作品
  currentNovel: Novel | null
  currentChapter: Chapter | null

  // 当前视图：'dashboard' 表示首页，'list' 表示列表页，'editor' 表示编辑页，'outline-templates' 表示大纲模板页，'outline-detail' 表示大纲详情页
  currentView: 'dashboard' | 'list' | 'editor' | 'outline-templates' | 'outline-detail'
  currentTemplateId: string | null  // 当前查看的模板 ID
  importedTemplates: OutlineTemplate[]  // 导入的模板列表
  deletedTemplateIds: string[]  // 已删除的模板 ID 列表（用于隐藏内置模板）

  // 编辑器状态
  isEditing: boolean
  isSaving: boolean
  lastSaved: Date | null

  // 侧边栏状态
  sidebarOpen: boolean

  // 加载状态
  isLoadingChapters: boolean

  // ID 映射表（本地临时 ID -> 服务器真实 ID）
  volumeIdMapping: IdMapping
  chapterIdMapping: IdMapping

  // Actions
  setCurrentNovel: (novel: Novel | null) => void
  setCurrentChapter: (chapter: Chapter | null) => void
  refreshChapter: (chapterId: string) => Promise<void>
  setCurrentView: (view: 'dashboard' | 'list' | 'editor' | 'outline-templates' | 'outline-detail', templateId?: string) => void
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
  addChapterToVolume: (volumeId: string, title: string) => Chapter | null
  // 异步同步相关
  syncVolumeToServer: (tempVolumeId: string) => Promise<void>
  syncChapterToServer: (tempChapterId: string) => Promise<void>
  loadVolumesAndChapters: (workId: string) => Promise<void>
  loadVolumeChapters: (volumeId: string, page?: number) => Promise<{ hasMore: boolean; totalChapters: number }>
  volumeChapterPages: Record<string, number> // 记录每个卷已加载到第几页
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
        currentNovel: null,
        currentChapter: null,
        currentView: 'dashboard' as 'dashboard' | 'list' | 'editor' | 'outline-templates' | 'outline-detail',
        volumeChapterPages: {}, // 记录每个卷已加载到第几页
        currentTemplateId: null,
        importedTemplates: [],
        deletedTemplateIds: [],
        isEditing: false,
        isSaving: false,
        lastSaved: null,
        sidebarOpen: true,
        isLoadingChapters: false,
        volumeIdMapping: {},
        chapterIdMapping: {},

        // Actions
        setCurrentView: (view: 'dashboard' | 'list' | 'editor' | 'outline-templates' | 'outline-detail', templateId?: string) => {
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
            // 检查是否是本地项目（没有卷或卷为空数组）
            const isLocalProject = !currentNovel.volumes || currentNovel.volumes.length === 0

            if (isLocalProject) {
              // 本地项目模式：直接从内存中获取章节
              const chapter = currentNovel.chapters.find(ch => ch.id === chapterId)
              if (chapter) {
                console.log('📖 本地项目：从内存加载章节', chapter.title)
                set({ currentChapter: chapter })
              }
              return
            }

            // 服务器模式：只获取单个章节的最新内容
            const rawChapter = await novelApi.getChapter(currentNovel.id, chapterId)

            console.log('refreshChapter - rawChapter:', rawChapter)
            console.log('refreshChapter - word_count:', (rawChapter as any).word_count)
            console.log('refreshChapter - wordCount:', rawChapter.wordCount)

            // 转换字段名：后端蛇形 -> 前端驼峰
            const refreshedChapter = {
              id: rawChapter.id,
              title: rawChapter.title,
              content: rawChapter.content,
              order: rawChapter.order,
              wordCount: (rawChapter as any).word_count || rawChapter.wordCount || 0,
              createdAt: (rawChapter as any).created_at || rawChapter.createdAt,
              updatedAt: (rawChapter as any).updated_at || rawChapter.updatedAt,
              volumeId: (rawChapter as any).volume_id || rawChapter.volumeId || null,
              mentionedCharacters: (rawChapter as any).mentioned_characters || rawChapter.mentionedCharacters || []
            }

            console.log('refreshChapter - refreshedChapter.wordCount:', refreshedChapter.wordCount)

            // 更新章节列表中的这一个章节
            const updatedChapters = currentNovel.chapters.map(ch =>
              ch.id === chapterId ? refreshedChapter : ch
            )

            // 更新状态
            set({
              currentNovel: {
                ...currentNovel,
                chapters: updatedChapters
              },
              currentChapter: refreshedChapter
            })
          } catch (error) {
            console.error('刷新章节失败:', error)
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

          // 2. 异步调用 API 删除数据
          try {
            // 检查是否是本地项目
            const isLocalProject = !state.currentNovel.volumes || state.currentNovel.volumes.length === 0

            if (isLocalProject) {
              // 本地项目：删除本地文件
              const { projectApi } = await import('@/api/project.api')
              await projectApi.deleteChapter(chapterId)
              console.log('📖 本地项目：章节已删除', chapterId)
            } else {
              // 服务器项目：调用服务器 API
              await novelApi.deleteChapter(String(state.currentNovel.id), chapterId)
            }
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

            // 调用API更新数据
            const isLocalProject = !state.currentNovel.volumes || state.currentNovel.volumes.length === 0

            if (isLocalProject) {
              // 本地项目：更新本地文件（会重命名文件）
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

                console.log('📖 本地项目：章节已重命名', chapterId, '->', newChapterId, title)
              } else {
                console.log('📖 本地项目：章节已重命名', title)
              }
            } else {
              // 服务器项目：调用服务器 API
              const chapter = state.currentNovel.chapters.find(ch => ch.id === chapterId)
              if (chapter) {
                await novelApi.updateChapterWithVolume(
                  String(state.currentNovel.id),
                  chapterId,
                  { title }
                )
              }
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

          const now = new Date().toISOString()
          // 使用 temp_ 前缀的字符串作为临时 ID
          const tempId = `temp_${Date.now()}_${Math.floor(Math.random() * 10000)}`
          const order = (state.currentNovel.volumes || []).length + 1

          // 1. 立即创建本地临时卷（乐观更新）
          const volume: Volume = {
            id: tempId,
            title,
            order,
            createdAt: now,
            updatedAt: now,
            pending: true  // 标记为待同步
          }

          set((s) => {
            if (!s.currentNovel) return s
            return {
              currentNovel: {
                ...s.currentNovel,
                volumes: [...(s.currentNovel.volumes || []), volume],
              },
            }
          })

          // 2. 异步同步到服务器
          try {
            const response = await novelApi.createVolume(
              String(state.currentNovel.id),
              title
            )

            if (response && response.id) {
              // 3. 更新 ID 映射，将临时 ID 替换为真实 ID
              const newMapping = { ...get().volumeIdMapping, [tempId]: response.id }

              set((s) => {
                if (!s.currentNovel) return s
                return {
                  volumeIdMapping: newMapping,
                  currentNovel: {
                    ...s.currentNovel,
                    volumes: s.currentNovel.volumes?.map(v =>
                      v.id === tempId
                        ? {
                          id: response.id,
                          title: response.title,
                          order: response.order,
                          createdAt: response.created_at || now,
                          updatedAt: response.updated_at || now,
                          pending: false
                        }
                        : v
                    ),
                  },
                }
              })

              return { ...volume, id: response.id, pending: false }
            }

            return volume
          } catch (error) {
            console.error('创建卷失败:', error)
            // 失败时保持 pending 状态，可以考虑添加重试逻辑
            return volume
          }
        },

        renameVolume: async (volumeId, title) => {
          const state = get()
          if (!state.currentNovel) return

          try {
            // 先更新本地状态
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

            // 调用API更新服务器
            await novelApi.updateVolume(String(state.currentNovel.id), volumeId, { title })
          } catch (error) {
            console.error('重命名卷失败:', error)
            // 失败时可以考虑回滚本地状态
          }
        },

        deleteVolume: async (volumeId) => {
          const state = get()
          if (!state.currentNovel) return

          // 保存原始数据用于回滚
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

          // 2. 异步调用 API 删除服务器数据（后端会验证卷是否为空）
          try {
            await novelApi.deleteVolume(String(state.currentNovel.id), volumeId)
          } catch (error: any) {
            console.error('删除卷失败:', error)
            // 显示后端返回的错误信息
            const errorMessage = error.response?.data?.detail || '删除卷失败，请重试'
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

        addChapterToVolume: (volumeId: string, title: string): Chapter | null => {
          let created: Chapter | null = null
          set((state) => {
            if (!state.currentNovel) return state
            const now = new Date().toISOString()
            // 使用 temp_ 前缀的字符串作为临时 ID
            const tempId = `temp_${Date.now()}_${Math.floor(Math.random() * 10000)}`
            const order = state.currentNovel.chapters.filter((c) => c.volumeId === volumeId).length + 1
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
            const chapters = [...state.currentNovel.chapters, chapter]
            created = chapter
            return {
              currentNovel: {
                ...state.currentNovel,
                chapters,
                totalWords: chapters.reduce((sum, c) => sum + c.wordCount, 0),
              },
              currentChapter: chapter,
            }
          })

          // 后台异步同步到服务器
          if (created !== null && get().currentNovel) {
            get().syncChapterToServer((created as Chapter).id)
          }

          return created
        },

        // 异步同步卷到服务器
        syncVolumeToServer: async (tempVolumeId: string) => {
          try {
            const state = get()
            if (!state.currentNovel) return

            const volume = state.currentNovel.volumes?.find(v => v.id === tempVolumeId)
            if (!volume) return

            // 调用 API 创建卷
            const response = await novelApi.createVolume(String(state.currentNovel.id), volume.title)

            if (response && response.id) {
              // 更新 ID 映射
              const newMapping = { ...state.volumeIdMapping, [tempVolumeId]: response.id }

              // 更新本地状态，将临时 ID 替换为真实 ID
              set((s) => {
                if (!s.currentNovel) return s
                return {
                  volumeIdMapping: newMapping,
                  currentNovel: {
                    ...s.currentNovel,
                    volumes: s.currentNovel.volumes?.map(v =>
                      v.id === tempVolumeId
                        ? { ...v, id: response.id, pending: false }
                        : v
                    ),
                  },
                }
              })
            }
          } catch (error) {
            console.error('Failed to sync volume to server:', error)
            // 错误处理：可以在这里添加重试逻辑或用户提示
          }
        },

        // 异步同步章节到服务器
        syncChapterToServer: async (tempChapterId: string) => {
          try {
            const state = get()
            if (!state.currentNovel) return

            const chapter = state.currentNovel.chapters.find(c => c.id === tempChapterId)
            if (!chapter) return

            // 现在卷都是同步创建的，volumeId 都是真实ID，不需要映射
            // 调用 API 创建章节
            const response = await novelApi.createChapterWithVolume(
              String(state.currentNovel.id),
              chapter.title,
              chapter.volumeId || undefined
            )

            if (response && response.id) {
              // 更新 ID 映射
              const newMapping = { ...state.chapterIdMapping, [tempChapterId]: response.id }

              // 更新本地状态，将临时 ID 替换为真实 ID
              set((s) => {
                if (!s.currentNovel) return s
                return {
                  chapterIdMapping: newMapping,
                  currentNovel: {
                    ...s.currentNovel,
                    chapters: s.currentNovel.chapters.map(c =>
                      c.id === tempChapterId
                        ? { ...c, id: response.id, pending: false }
                        : c
                    ),
                  },
                  currentChapter: s.currentChapter?.id === tempChapterId
                    ? { ...s.currentChapter, id: response.id, pending: false }
                    : s.currentChapter,
                }
              })
            }
          } catch (error) {
            console.error('Failed to sync chapter to server:', error)
            // 错误处理：可以在这里添加重试逻辑或用户提示
          }
        },

        // 从服务器加载卷和章节（懒加载模式：只加载卷信息）
        loadVolumesAndChapters: async (workId: string) => {
          // 设置加载状态
          set({ isLoadingChapters: true })

          try {
            // 只加载卷信息，不加载章节（懒加载优化）
            const response = await novelApi.getVolumes(workId, {
              page: 1,
              page_size: 100, // 一次加载最多100个卷
              include_chapters: false, // 不加载章节，展开时再加载
            })

            const volumes = response.volumes

            // 调试日志：查看后端返回的原始数据
            console.log('=== 懒加载模式：只加载卷信息 ===')
            console.log('分页信息:', response.pagination)
            volumes.forEach((vol: any) => {
              console.log(`卷 ${vol.id} (${vol.title}): 总章节数 ${vol.total_chapters}`)
            })

            set((state) => {
              if (!state.currentNovel) return state

              // 懒加载模式：只构建卷列表，章节为空
              const volumeMap = volumes.map((vol: any) => ({
                id: vol.id,
                title: vol.title,
                order: vol.order,
                createdAt: vol.created_at,
                updatedAt: vol.updated_at,
                pending: false,
              }))

              console.log(`✅ 加载了 ${volumeMap.length} 个卷，章节将在展开时按需加载`)

              return {
                currentNovel: {
                  ...state.currentNovel,
                  volumes: volumeMap,
                  chapters: [], // 初始章节为空，展开卷时再加载
                  totalWords: 0,
                },
              }
            })

            // 🆕 自动展开并加载第一个卷的章节
            if (volumes.length > 0) {
              const firstVolume = volumes[0]
              console.log(`📖 自动加载第一个卷的章节: ${firstVolume.title}`)

              try {
                const result = await get().loadVolumeChapters(firstVolume.id, 1)
                console.log(`✅ 第一个卷加载完成: ${result.totalChapters} 个章节`)

                // 保存展开状态到 localStorage
                const volumeState = { [firstVolume.id]: true }
                localStorage.setItem(`volume_state_${workId}`, JSON.stringify(volumeState))
              } catch (error) {
                console.error('自动加载第一个卷失败:', error)
              }
            }
          } catch (error) {
            console.error('Failed to load volumes and chapters:', error)
          } finally {
            // 清除加载状态
            set({ isLoadingChapters: false })
          }
        },

        // 按需加载单个卷的章节（支持分页）
        loadVolumeChapters: async (volumeId: string, page: number = 1) => {
          const state = get()
          if (!state.currentNovel) return { hasMore: false, totalChapters: 0 }

          try {
            const result = await novelApi.getVolumeChapters(
              state.currentNovel.id,
              volumeId,
              {
                page,
                page_size: 50 // 每页50章，避免一次性加载过多
              }
            )

            // 验证返回数据
            if (!result || !result.chapters || !result.pagination) {
              console.error(`❌ 卷 ${volumeId} 返回数据格式错误:`, result)
              return { hasMore: false, totalChapters: 0 }
            }

            console.log(`📖 加载卷 ${volumeId} 第 ${page} 页: ${result.chapters.length} 章 (总共 ${result.pagination.total_chapters} 章)`)

            set((state) => {
              if (!state.currentNovel) return state

              // 确保chapters数组存在
              const currentChapters = state.currentNovel.chapters || []

              // 将新加载的章节添加到 chapters 数组中
              const existingChapterIds = new Set(currentChapters.map(ch => ch.id))
              const newChapters = (result.chapters || [])
                .filter(ch => !existingChapterIds.has(ch.id))
                .map(ch => ({
                  id: ch.id,
                  title: ch.title,
                  content: ch.content || '',
                  order: ch.order,
                  wordCount: ch.word_count || 0,
                  createdAt: ch.created_at,
                  updatedAt: ch.updated_at,
                  volumeId: ch.volume_id || volumeId,
                  mentionedCharacters: ch.mentioned_characters || [],
                  pending: false,
                }))

              return {
                currentNovel: {
                  ...state.currentNovel,
                  chapters: [...currentChapters, ...newChapters],
                },
                volumeChapterPages: {
                  ...state.volumeChapterPages,
                  [volumeId]: page
                }
              }
            })

            return {
              hasMore: result.pagination?.has_next || false,
              totalChapters: result.pagination?.total_chapters || 0
            }
          } catch (error) {
            console.error(`❌ 加载卷 ${volumeId} 失败:`, error)
            return { hasMore: false, totalChapters: 0 }
          }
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
        }),
      }
    )
  )
)

