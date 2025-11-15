import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { novelApi } from '@/api/novel.api'

// 章节接口
export interface Chapter {
  id: number
  title: string
  content: string
  order: number
  wordCount: number
  createdAt: string
  updatedAt: string
  volumeId?: number | null
  pending?: boolean  // 是否待同步
}

// 作品接口
export interface Novel {
  id: string  // 后端使用 6 位字符串 ID
  title: string
  description: string
  genre: string
  writing_style?: string
  status: 'draft' | 'published' | 'completed'
  coverImage?: string
  totalWords: number
  chapters: Chapter[]
  volumes?: Volume[]
}

export interface Volume {
  id: number
  title: string
  order: number
  createdAt: string
  updatedAt: string
  pending?: boolean  // 是否待同步
}

// ID 映射表：本地临时 ID -> 服务器真实 ID
interface IdMapping {
  [tempId: number]: number
}

// 状态接口
interface NovelState {
  // 已打开的作品列表
  openedNovels: Novel[]
  
  // 当前激活的作品
  currentNovel: Novel | null
  currentChapter: Chapter | null
  
  // 当前视图：'list' 表示列表页，'editor' 表示编辑页
  currentView: 'list' | 'editor'
  
  // 编辑器状态
  isEditing: boolean
  isSaving: boolean
  lastSaved: Date | null
  
  // 侧边栏状态
  sidebarOpen: boolean
  
  // ID 映射表（本地临时 ID -> 服务器真实 ID）
  volumeIdMapping: IdMapping
  chapterIdMapping: IdMapping
  
  // Actions
  setCurrentNovel: (novel: Novel | null) => void
  setCurrentChapter: (chapter: Chapter | null) => void
  setCurrentView: (view: 'list' | 'editor') => void
  closeNovel: (novelId: string) => void
  updateChapterContent: (chapterId: number, content: string) => void
  setIsEditing: (isEditing: boolean) => void
  setIsSaving: (isSaving: boolean) => void
  setLastSaved: (date: Date) => void
  toggleSidebar: () => void
  addChapter: (chapter: Chapter) => void
  deleteChapter: (chapterId: number) => void
  reorderChapters: (chapters: Chapter[]) => void
  addVolume: (title: string) => Promise<Volume | null>
  renameVolume: (volumeId: number, title: string) => void
  deleteVolume: (volumeId: number) => void
  addChapterToVolume: (volumeId: number, title: string) => Chapter | null
  // 异步同步相关
  syncVolumeToServer: (tempVolumeId: number) => Promise<void>
  syncChapterToServer: (tempChapterId: number) => Promise<void>
  loadVolumesAndChapters: (workId: string) => Promise<void>
}

export const useNovelStore = create<NovelState>()(
  devtools(
    persist(
      (set, get) => ({
        // 初始状态
        openedNovels: [],
        currentNovel: null,
        currentChapter: null,
        currentView: 'list' as 'list' | 'editor',
        isEditing: false,
        isSaving: false,
        lastSaved: null,
        sidebarOpen: true,
        volumeIdMapping: {},
        chapterIdMapping: {},

        // Actions
        setCurrentNovel: (novel) => {
          if (novel) {
            // 添加到已打开列表（如果不存在）
            const { openedNovels } = get()
            if (!openedNovels.find(n => n.id === novel.id)) {
              set({ openedNovels: [...openedNovels, novel] })
            }
          }
          set({ currentNovel: novel, currentView: novel ? 'editor' : 'list' })
        },
        
        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),
        
        setCurrentView: (view) => set({ currentView: view }),
        
        closeNovel: (novelId) => {
          const { openedNovels, currentNovel } = get()
          const newOpenedNovels = openedNovels.filter(n => n.id !== novelId)
          set({ openedNovels: newOpenedNovels })
          
          // 如果关闭的是当前作品，切换到列表页
          if (currentNovel?.id === novelId) {
            set({ currentNovel: null, currentChapter: null, currentView: 'list' })
          }
        },
        
        updateChapterContent: (chapterId, content) =>
          set((state) => {
            if (!state.currentNovel) return state
            
            const updatedChapters = state.currentNovel.chapters.map((ch) =>
              ch.id === chapterId
                ? { 
                    ...ch, 
                    content, 
                    wordCount: content.length,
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
                ? { ...state.currentChapter, content, wordCount: content.length }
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
        
        deleteChapter: (chapterId) =>
          set((state) => {
            if (!state.currentNovel) return state
            
            return {
              currentNovel: {
                ...state.currentNovel,
                chapters: state.currentNovel.chapters.filter((ch) => ch.id !== chapterId),
              },
              currentChapter: state.currentChapter?.id === chapterId ? null : state.currentChapter,
            }
          }),
        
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
            // 直接调用 API 创建卷（同步）
            const response = await novelApi.createVolume(
              String(state.currentNovel.id),
              title
            )
            
            if (response && response.id) {
              const now = new Date().toISOString()
              const volume: Volume = {
                id: response.id,
                title: response.title,
                order: response.order,
                createdAt: response.created_at || now,
                updatedAt: response.updated_at || now,
                pending: false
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
              
              return volume
            }
            
            return null
          } catch (error) {
            console.error('创建卷失败:', error)
            return null
          }
        },

        renameVolume: (volumeId, title) =>
          set((state) => {
            if (!state.currentNovel || !state.currentNovel.volumes) return state
            return {
              currentNovel: {
                ...state.currentNovel,
                volumes: state.currentNovel.volumes.map((v) =>
                  v.id === volumeId ? { ...v, title, updatedAt: new Date().toISOString() } : v
                ),
              },
            }
          }),

        deleteVolume: (volumeId) =>
          set((state) => {
            if (!state.currentNovel) return state
            const volumes = (state.currentNovel.volumes || []).filter((v) => v.id !== volumeId)
            const chapters = state.currentNovel.chapters.filter((ch) => ch.volumeId !== volumeId)
            const currentChapter = state.currentChapter?.volumeId === volumeId ? null : state.currentChapter
            return {
              currentNovel: {
                ...state.currentNovel,
                volumes,
                chapters,
              },
              currentChapter,
            }
          }),

        addChapterToVolume: (volumeId: number, title: string): Chapter | null => {
          let created: Chapter | null = null
          set((state) => {
            if (!state.currentNovel) return state
            const now = new Date().toISOString()
            // 使用负数作为临时 ID（确保是整数）
            const tempId = -Math.floor(Date.now() % 100000 + Math.random() * 10000)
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
        syncVolumeToServer: async (tempVolumeId: number) => {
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
        syncChapterToServer: async (tempChapterId: number) => {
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

        // 从服务器加载卷和章节
        loadVolumesAndChapters: async (workId: string) => {
          try {
            const volumes = await novelApi.getVolumes(workId)
            
            set((state) => {
              if (!state.currentNovel) return state
              
              // 构建卷和章节的映射
              const allChapters: Chapter[] = []
              const volumeMap = volumes.map((vol: any) => {
                const chapters = (vol.chapters || []).map((ch: any) => ({
                  id: ch.id,
                  title: ch.title,
                  content: ch.content || '',
                  order: ch.order,
                  wordCount: ch.word_count || 0,
                  createdAt: ch.created_at,
                  updatedAt: ch.updated_at,
                  volumeId: ch.volume_id,
                  pending: false,
                }))
                allChapters.push(...chapters)
                return {
                  id: vol.id,
                  title: vol.title,
                  order: vol.order,
                  createdAt: vol.created_at,
                  updatedAt: vol.updated_at,
                  pending: false,
                }
              })
              
              // 处理未分卷的章节：自动分配到最新卷的尾部
              const unGroupedChapters = allChapters.filter(ch => !ch.volumeId)
              if (unGroupedChapters.length > 0 && volumeMap.length > 0) {
                // 找到最新的卷（order 最大的）
                const latestVolume = volumeMap.reduce((latest, vol) => 
                  vol.order > latest.order ? vol : latest
                )
                
                // 获取该卷下现有章节的最大 order
                const volumeChapters = allChapters.filter(ch => ch.volumeId === latestVolume.id)
                const maxOrder = volumeChapters.length > 0 
                  ? Math.max(...volumeChapters.map(ch => ch.order))
                  : 0
                
                // 将未分卷章节分配到最新卷，并更新 order
                unGroupedChapters.forEach((ch, index) => {
                  ch.volumeId = latestVolume.id
                  ch.order = maxOrder + index + 1
                  
                  // 异步更新到服务器
                  novelApi.updateChapterWithVolume(workId, ch.id, {
                    title: ch.title,
                    content: ch.content,
                    volume_id: latestVolume.id,
                    order: ch.order,
                  }).catch(err => {
                    console.error('更新未分卷章节失败:', err)
                  })
                })
              }
              
              return {
                currentNovel: {
                  ...state.currentNovel,
                  volumes: volumeMap,
                  chapters: allChapters,
                  totalWords: allChapters.reduce((sum, c) => sum + c.wordCount, 0),
                },
              }
            })
          } catch (error) {
            console.error('Failed to load volumes and chapters:', error)
          }
        },
      }),
      {
        name: 'novel-storage',
        partialize: (state) => ({ 
          currentNovel: state.currentNovel,
          currentChapter: state.currentChapter,
          sidebarOpen: state.sidebarOpen,
        }),
      }
    )
  )
)

