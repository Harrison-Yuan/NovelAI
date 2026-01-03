import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface IndexProgress {
    status: 'idle' | 'building' | 'completed' | 'failed' | 'error'
    progress?: {
        phase: string
        current: number
        total: number
    }
    error?: string
    lastUpdated?: number  // 时间戳
}

interface IndexProgressStore {
    // 状态
    progress: IndexProgress

    // 操作
    setProgress: (progress: IndexProgress) => void
    resetProgress: () => void
}

const initialProgress: IndexProgress = {
    status: 'idle',
    progress: undefined,
    error: undefined,
    lastUpdated: undefined
}

export const useIndexProgressStore = create<IndexProgressStore>()(
    persist(
        (set) => ({
            progress: initialProgress,

            setProgress: (progress) => set({
                progress: {
                    ...progress,
                    lastUpdated: Date.now()
                }
            }),

            resetProgress: () => set({ progress: initialProgress })
        }),
        {
            name: 'index-progress-storage',  // localStorage key
            partialize: (state) => ({ progress: state.progress })  // 只持久化 progress
        }
    )
)
