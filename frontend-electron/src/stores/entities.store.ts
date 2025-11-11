import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'

export type SceneStatus = 'draft' | 'review' | 'final'

export interface Character {
  id: string
  name: string
  aliases?: string[]
  faction?: string
  avatarUrl?: string
  appearanceCountByChapter?: Record<number, number>
}

export interface SettingItem {
  id: string
  type: 'location' | 'faction' | 'object'
  name: string
  summary?: string
  firstSeenChapterId?: number
  references?: number
}

export interface PlotLine {
  id: string
  name: string
  color?: string
  coveredChapters: number[]
}

export interface TimelineEvent {
  id: string
  title: string
  chapterId?: number
  dateLabel?: string
}

export interface Note {
  id: string
  title: string
  pinned?: boolean
  source?: string
}

interface EntitiesState {
  characters: Character[]
  settings: SettingItem[]
  plotLines: PlotLine[]
  timeline: TimelineEvent[]
  notes: Note[]

  seedDemo: () => void
}

export const useEntitiesStore = create<EntitiesState>()(
  devtools(
    persist(
      (set) => ({
        characters: [],
        settings: [],
        plotLines: [],
        timeline: [],
        notes: [],

        seedDemo: () =>
          set(() => ({
            characters: [
              { id: 'c1', name: '林舟', aliases: ['舟子'], faction: '无门', appearanceCountByChapter: { 1: 3, 2: 2 } },
              { id: 'c2', name: '苏璃', aliases: ['璃儿'], faction: '青霜阁', appearanceCountByChapter: { 1: 1, 2: 3 } },
              { id: 'c3', name: '唐墨', faction: '无门' },
            ],
            settings: [
              { id: 's1', type: 'location', name: '望川城', summary: '沿江古城，商贸繁盛', firstSeenChapterId: 1, references: 12 },
              { id: 's2', type: 'faction', name: '青霜阁', summary: '江南名门，擅用薄刃', firstSeenChapterId: 2, references: 8 },
              { id: 's3', type: 'object', name: '霜魄刀', summary: '青霜阁传世名刀', firstSeenChapterId: 2, references: 5 },
            ],
            plotLines: [
              { id: 'p1', name: '主线：寻父之旅', color: '#2563eb', coveredChapters: [1, 2] },
              { id: 'p2', name: '支线：江湖恩怨', color: '#f59e0b', coveredChapters: [2] },
            ],
            timeline: [
              { id: 't1', title: '启程：离开故里', chapterId: 1, dateLabel: '春初' },
              { id: 't2', title: '初遇青霜阁', chapterId: 2, dateLabel: '春中' },
            ],
            notes: [
              { id: 'n1', title: '气氛要克制，避免堆砌形容', pinned: true, source: '自评' },
              { id: 'n2', title: '第2章增加林舟的犹豫', source: '编辑建议' },
            ],
          })),
      }),
      {
        name: 'entities-store',
      }
    )
  )
)