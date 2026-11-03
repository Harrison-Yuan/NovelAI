/**
 * 大纲画布页（主区视图，2026-11-03）
 *
 * 为什么是**主区**而不是那块驻留面板：面板实测只有 320–760px（`--panel-w` 那一档），
 * 一张要摆横道与链的画布塞进去，只会出现两种坏结果 —— 要么画布被压成一列，
 * 要么逼着本体改形状去迁就版面。作者那句「**不是用大纲适配可视化**」在这里是版面决定的依据。
 * 走的是本仓已有的先例：`OutlineDetail` 也是 `currentView` 的一档主区视图。
 *
 * ⚠️ 这一页**只**做三件事：读数（`GET /api/outline` 那份作者面投影）、注入两条写通路、给一句实话。
 * 状态全在画布自己的 Store 里（`components/outline/canvas/`），这一页不持有任何大纲数据 ——
 * 否则"大纲在界面上的形状"就有了两个家（一处 Store、一处 page state），
 * 那正是本仓那一族"两处各存一份、迟早有一份过期"的入口。
 */
import { useCallback, useEffect, useState } from 'react'

import { ArrowLeft, Loader2, RefreshCw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { outlineApi } from '@/api/world-bible.api'
import { bibleAdoptionApi } from '@/api/bible-adoption.api'
import { OutlineCanvas } from '@/components/outline/canvas/OutlineCanvas'
import type { OutlineEntryPatch, OutlineEntryReceipt, OutlineView } from '@/types/outline.types'
import { useNovelStore } from '@/stores/novel.store'

const EMPTY: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  missing_cells: [],
  events: [],
  volumes: [],
  unknown_keys: [],
  event_count: 0,
  volume_count: 0,
  pending_count: 0,
  cell_labels: { events: [], volumes: [] },
}

interface OutlineCanvasPageProps {
  projectPath: string
}

export function OutlineCanvasPage({ projectPath }: OutlineCanvasPageProps) {
  const { setCurrentView } = useNovelStore()
  const [view, setView] = useState<OutlineView>(EMPTY)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState('')

  const load = useCallback(async () => {
    if (!projectPath) {
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      setView(await outlineApi.getOutline(projectPath))
      setFailed('')
    } catch (error) {
      console.error('加载大纲失败:', error)
      // 与那块只读列表同一句立场：**读失败不等于这本书没有大纲**
      setFailed('这一次没读到大纲（后端没答上来）。这**不等于**这本书没有大纲 —— 画布上先不画，避免照着空态改出一本书。')
    } finally {
      setLoading(false)
    }
  }, [projectPath])

  useEffect(() => {
    void load()
  }, [load])

  const write = useCallback(
    async (patch: OutlineEntryPatch): Promise<OutlineEntryReceipt> =>
      outlineApi.patchEntry(projectPath, patch),
    [projectPath]
  )
  const writeAdoption = useCallback(
    async (entryId: string, to: 'approved' | 'pending') => {
      await bibleAdoptionApi.set('outline', entryId, to)
    },
    []
  )

  return (
    <div className="flex h-full flex-col bg-background">
      <div className="flex items-center gap-3 border-b bg-card px-4 py-2">
        <Button variant="ghost" size="sm" onClick={() => setCurrentView('editor')}>
          <ArrowLeft className="mr-1 h-4 w-4" />
          回编辑页
        </Button>
        <div>
          <h1 className="text-sm font-semibold">大纲画布</h1>
          <p className="text-[11px] text-muted-foreground">
            横着读是叙事顺序（一条事件接一条），一横道是一卷；一条事件可以落在几卷里。
            这里的改动**逐条落盘**，坐标与视角只留在这台机器上。
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="ml-auto"
          onClick={() => void load()}
          title="重新读取（后端说「先刷新」之后就按这枚）"
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          <span className="ml-1 text-[11px]">重新读取</span>
        </Button>
      </div>

      {failed && (
        <div className="border-b border-line-1 bg-warning/10 px-4 py-2 text-[11px] leading-relaxed text-warning">
          {failed}
        </div>
      )}

      <div className="min-h-0 flex-1">
        {loading ? (
          <div className="flex h-full items-center justify-center text-ink-tertiary">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            读取大纲…
          </div>
        ) : (
          <OutlineCanvas projectPath={projectPath} view={view} write={write} writeAdoption={writeAdoption} />
        )}
      </div>
    </div>
  )
}
