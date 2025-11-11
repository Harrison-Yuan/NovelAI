import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'

// 章节接口
export interface Chapter {
  id: number
  title: string
  content: string
  order: number
  wordCount: number
  createdAt: string
  updatedAt: string
}

// 作品接口
export interface Novel {
  id: number
  title: string
  description: string
  genre: string
  status: 'draft' | 'published' | 'completed'
  coverImage?: string
  totalWords: number
  chapters: Chapter[]
}

// 状态接口
interface NovelState {
  // 当前作品
  currentNovel: Novel | null
  currentChapter: Chapter | null
  
  // 编辑器状态
  isEditing: boolean
  isSaving: boolean
  lastSaved: Date | null
  
  // 侧边栏状态
  sidebarOpen: boolean
  
  // Actions
  setCurrentNovel: (novel: Novel | null) => void
  setCurrentChapter: (chapter: Chapter | null) => void
  updateChapterContent: (chapterId: number, content: string) => void
  setIsEditing: (isEditing: boolean) => void
  setIsSaving: (isSaving: boolean) => void
  setLastSaved: (date: Date) => void
  toggleSidebar: () => void
  addChapter: (chapter: Chapter) => void
  deleteChapter: (chapterId: number) => void
  reorderChapters: (chapters: Chapter[]) => void
}

export const useNovelStore = create<NovelState>()(
  devtools(
    persist(
      (set) => ({
        // 初始状态
        currentNovel: null,
        currentChapter: null,
        isEditing: false,
        isSaving: false,
        lastSaved: null,
        sidebarOpen: true,

        // Actions
        setCurrentNovel: (novel) => set({ currentNovel: novel }),
        
        setCurrentChapter: (chapter) => set({ currentChapter: chapter }),
        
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

