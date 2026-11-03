/**
 * 大纲画布的**容器**（弹窗形态，2026-11-03 作者改版面：「画布使用弹窗形式，这样方便用户操作」）
 *
 * 它只做三件事：读那份作者面投影、注入两条写通路、把画布装进一扇能盖住正文的大窗。
 * **这里不持有任何大纲数据** —— 状态全在画布自己的 Store 里（`components/outline/canvas/`），
 * 否则"大纲在界面上的形状"就有了两个家（一处 Store、一处容器 state）。
 *
 * 为什么从主区视图换成弹窗：主区那一版要把作者从正文里**整个搬走**（`currentView` 换一档），
 * 而改大纲的人八成正在写着那一章 —— 弹窗留着正文在底下，看一眼、改两条、收回来接着写。
 * ⇒ 于是 `currentView` 里那一档 `'outline-canvas'` **整条撤掉**，不留"两个入口指同一屏"：
 *   一处留着，另一处改了形状，早晚有一天两条路给出两张画布（本仓那条"一个动作一个家"）。
 *
 * ⚠️ 三条与"弹窗"这个容器本身有关的做法，各有理由：
 * · **Esc 归画布**：正在打字时它退编辑、没在打字时它收窗（见 `canvasShortcuts` 那两条分支与
 *   `OutlineCanvas` 里那句 `stopPropagation`）。容器一律 `onEscapeKeyDown` 不拦 ——
 *   焦点在画布外（比如刚点开窗、焦点还在窗本身）时，那次 Esc 由 Radix 自己收，两条路都关得掉。
 *   这条与 `hooks/useEscapeClose.ts` 早就定的"谁在最上面，谁收这次 Esc"是同一句话。
 * · **点遮罩不关**：这是一块能摆 2000 条节点的编辑面，误点一下就把正在写的窗收掉太贵；
 *   关它有右上角那枚 X 与 Esc 两条明确的动作。
 * · **撤销栈只活在这扇窗里**：窗一收，Store 随之卸载，⌘Z 撤不到"关窗之前"的动作。
 *   内容不会因此丢（每一次编辑都逐条落盘），坐标也不会（视图态在卸载那一下追写进 localStorage），
 *   但**撤销历史会清零** —— 这一条不藏，写在下面那句说明里让作者看见。
 *
 * 形态归属：它**不在** `lib/rightPanel.ts` 那张 docked / float / modal 表里 —— 那张表说的是
 * "右侧工具用哪种容器"，而画布不是一个右侧工具（入口在大纲面板的头上）。
 * 先例是「取名」那一枚：文件头写着"那个入口直接开一个轻弹窗，从不占用右侧面板"。
 */
import { useCallback, useEffect, useState } from 'react'

import { Loader2, RefreshCw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { outlineApi } from '@/api/world-bible.api'
import { bibleAdoptionApi } from '@/api/bible-adoption.api'
import { OutlineCanvas } from '@/components/outline/canvas/OutlineCanvas'
import type { OutlineEntryPatch, OutlineEntryReceipt, OutlineView } from '@/types/outline.types'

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

interface OutlineCanvasDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  projectPath: string
}

export function OutlineCanvasDialog(props: OutlineCanvasDialogProps) {
  const { open, onOpenChange, projectPath } = props
  const [view, setView] = useState<OutlineView>(EMPTY)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState('')

  // 每开一次读一次：作者可能刚让 agent 写过这本书，也可能在别处动过盘
  // （这与那块只读列表是同一句立场 —— 读失败**不等于**这本书没有大纲）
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
      setFailed('这一次没读到大纲（后端没答上来）。这**不等于**这本书没有大纲 —— 画布上先不画，避免照着空态改出一本书。')
    } finally {
      setLoading(false)
    }
  }, [projectPath])

  useEffect(() => {
    if (open) void load()
  }, [open, load])

  const write = useCallback(
    async (patch: OutlineEntryPatch): Promise<OutlineEntryReceipt> =>
      outlineApi.patchEntry(projectPath, patch),
    [projectPath]
  )
  const writeAdoption = useCallback(async (entryId: string, to: 'approved' | 'pending') => {
    await bibleAdoptionApi.set('outline', entryId, to)
  }, [])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="flex h-[min(920px,92vh)] w-[min(1500px,94vw)] max-w-none flex-col gap-0 overflow-hidden p-0"
        onInteractOutside={(event) => event.preventDefault()}
      >
        <div className="flex items-start gap-3 border-b border-line-1 px-4 py-2.5">
          <div>
            <DialogTitle>大纲画布</DialogTitle>
            <DialogDescription className="mt-0.5 text-[11px] leading-relaxed">
              横着读是叙事顺序（一条事件接一条），一横道是一卷；一条事件可以落在几卷里。
              改动**逐条落盘**，坐标与视角只留在这台机器上；
              <span className="text-ink-tertiary">收起这扇窗之后，⌘Z 撤不到关窗之前的动作（内容不受影响，都已落盘）。</span>
            </DialogDescription>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="ml-auto shrink-0"
            onClick={() => void load()}
            title="重新读取（后端说「先刷新」之后就按这枚）"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            <span className="ml-1 text-[11px]">重新读取</span>
          </Button>
          <Button variant="ghost" size="sm" className="shrink-0" onClick={() => onOpenChange(false)} title="收起画布（Esc）">
            <span className="text-[11px]">收起</span>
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
            <OutlineCanvas
              projectPath={projectPath}
              view={view}
              write={write}
              writeAdoption={writeAdoption}
              onRequestClose={() => onOpenChange(false)}
            />
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
