import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'

type ViewMode = 'plan' | 'draft' | 'revise'

interface UIState {
  mode: ViewMode
  search: string
  collapsed: Record<string, boolean>

  setMode: (mode: ViewMode) => void
  setSearch: (q: string) => void
  toggleSection: (key: string) => void
  expandAll: () => void
  collapseAll: () => void
}

export const useUIStore = create<UIState>()(
  devtools(
    persist(
      (set, get) => ({
        mode: 'draft',
        search: '',
        collapsed: {
          outline: false,
          chapters: false,
          characters: false,
          worldbuilding: true,
          plotlines: true,
          timeline: true,
          terms: true,
          notes: true,
          goals: false,
        },

        setMode: (mode) => set({ mode }),
        setSearch: (q) => set({ search: q }),
        toggleSection: (key) =>
          set((state) => ({
            collapsed: { ...state.collapsed, [key]: !state.collapsed[key] },
          })),
        expandAll: () =>
          set((state) => ({
            collapsed: Object.fromEntries(
              Object.keys(state.collapsed).map((k) => [k, false])
            ),
          })),
        collapseAll: () =>
          set((state) => ({
            collapsed: Object.fromEntries(
              Object.keys(state.collapsed).map((k) => [k, true])
            ),
          })),
      }),
      {
        name: 'ui-store',
        partialize: (s) => ({ mode: s.mode, collapsed: s.collapsed }),
      }
    )
  )
)