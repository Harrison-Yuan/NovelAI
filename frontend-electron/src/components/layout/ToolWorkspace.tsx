/**
 * 工具工作台 —— 标题栏「工具」图标点开后，顶掉编辑区的那一屏。
 *
 * 版面：`纵向 tab（图标 + 名称）｜当前详情页`。成员与去处由 `lib/toolPanel.ts` 单点给出，
 * 这里只负责画。原先最右侧那条 64px 工具条撤掉后，工具栏的每一项都在这条纵向 tab 上。
 *
 * 两个必须守住的行为：
 * 1. **切 tab 不卸载**：详情页里有搜索词、选中条目、滚动位置（分钟级编辑），
 *    条件渲染 = 卸载 = 全丢。第一次进过哪页，那页就留在树上，切走只是隐藏。
 * 2. **关系 / 取名仍是弹窗**：它们不是"一屏一件事的详情页"，塞进 tab 会让 tab 语义分裂
 *    （有的切换页面、有的弹窗），所以点这两个入口只开原来的弹窗，不动当前 tab。
 */
import { useEffect, useState } from 'react'
import {
  BookOpen,
  GitBranch,
  Layers,
  LayoutTemplate,
  MessagesSquare,
  Network,
  Sparkles,
  Users,
  Zap,
} from 'lucide-react'

import { CharacterPanel } from '@/components/character/CharacterPanel'
import { CommunityPanel } from '@/components/community/CommunityPanel'
import { ConflictPanel } from '@/components/conflict/ConflictPanel'
import { ForeshadowingPanel } from '@/components/foreshadowing/ForeshadowingPanel'
import { OutlinePanel } from '@/components/outline/OutlinePanel'
import { QuickNameDialog } from '@/components/dialogs/QuickNameDialog'
import { RelationshipGraphDialog } from '@/components/relationship/RelationshipGraphDialog'
import { SettingPanel } from '@/components/setting/SettingPanel'
import { OutlineTemplates } from '@/pages/OutlineTemplates'
import { openOutlineCanvasForWork } from '@/lib/outlineCanvasWindow'
import { DEFAULT_WORKSPACE_TOOL, isWorkspaceTool } from '@/lib/toolPanel'
import { useEditorStore } from '@/stores/editor.store'
import { useNovelStore } from '@/stores/novel.store'
import { useToolPanelStore } from '@/stores/toolPanel.store'
import { cn } from '@/lib/utils'

interface WorkspaceEntry {
  id: string
  label: string
  icon: React.ReactNode
}

/**
 * 纵向 tab 的清单。`toolPanel.test.ts` 的封条直接读这里的 id ——
 * 新增一项必须同时在 `lib/toolPanel.ts` 里给它定去处。
 */
const ENTRIES: WorkspaceEntry[] = [
  { id: 'outline', label: '大纲', icon: <BookOpen className="w-5 h-5" /> },
  { id: 'characters', label: '角色', icon: <Users className="w-5 h-5" /> },
  { id: 'conflicts', label: '矛盾', icon: <Zap className="w-5 h-5" /> },
  { id: 'foreshadowing', label: '伏笔', icon: <GitBranch className="w-5 h-5" /> },
  { id: 'worldbuilding', label: '设定', icon: <Layers className="w-5 h-5" /> },
  { id: 'templates', label: '模版', icon: <LayoutTemplate className="w-5 h-5" /> },
  { id: 'community', label: '圈子', icon: <MessagesSquare className="w-5 h-5" /> },
  { id: 'relationship', label: '关系', icon: <Network className="w-5 h-5" /> },
  { id: 'quick-name', label: '取名', icon: <Sparkles className="w-5 h-5" /> },
]

type Overlay = 'relationship' | 'quick-name' | null

export function ToolWorkspace() {
  const currentNovel = useNovelStore((s) => s.currentNovel)
  const projectPath = useNovelStore((s) => s.lastOpenedProjectPath) || ''
  const workspaceTool = useToolPanelStore((s) => s.workspaceTool)
  const setWorkspaceTool = useToolPanelStore((s) => s.setWorkspaceTool)
  const workspaceOpen = useToolPanelStore((s) => s.workspaceOpen)
  const closeWorkspace = useToolPanelStore((s) => s.closeWorkspace)

  const [overlay, setOverlay] = useState<Overlay>(null)

  // 收起工作台时把弹窗一起收掉：这块组件收起后仍留在树上（保状态），
  // 不重置的话，下次展开会连上一次没关的弹窗一起弹回来
  useEffect(() => {
    if (!workspaceOpen) setOverlay(null)
  }, [workspaceOpen])

  // 存下来的 tab 可能是历史版本里已经删掉的一页 —— 回落到默认页，而不是画一片空白
  const active = isWorkspaceTool(workspaceTool) ? workspaceTool : DEFAULT_WORKSPACE_TOOL
  const [opened, setOpened] = useState<readonly string[]>([active])
  useEffect(() => {
    setOpened((prev) => (prev.includes(active) ? prev : [...prev, active]))
  }, [active])

  // 取名/关系是一次性动作：不动当前 tab，只在上面盖一个弹窗
  const handleEntryClick = (id: string) => {
    if (id === 'quick-name' || id === 'relationship') {
      setOverlay(id)
      return
    }
    setWorkspaceTool(id)
  }

  // 名称要落进正文：插完就退回编辑器，否则插入的是被工作台挡住的另一屏。
  // 工作台在收起前是 `display:none`，对着隐藏的编辑器 `focus()` 不生效 ——
  // 所以先收起，等这一帧渲染完（编辑区重新可见）再把光标落回去。
  const handleSelectName = (name: string) => {
    const editor = useEditorStore.getState().editor
    setOverlay(null)
    closeWorkspace()
    if (!editor) return
    requestAnimationFrame(() => {
      editor.chain().focus().insertContent(name).run()
    })
  }

  const renderEntry = (id: string) => {
    switch (id) {
      case 'outline':
        return (
          <OutlinePanel
            projectPath={projectPath}
            onOpenCanvas={() =>
              void openOutlineCanvasForWork(currentNovel?.id ?? null, currentNovel?.work_name || '')
            }
          />
        )
      case 'characters':
        return currentNovel ? <CharacterPanel workId={currentNovel.id} /> : null
      case 'conflicts':
        return currentNovel ? <ConflictPanel workId={currentNovel.id} /> : null
      case 'foreshadowing':
        return <ForeshadowingPanel projectPath={projectPath} />
      case 'worldbuilding':
        return currentNovel ? <SettingPanel workId={currentNovel.id} /> : null
      case 'templates':
        return <OutlineTemplates />
      case 'community':
        return <CommunityPanel onClose={closeWorkspace} />
      default:
        // 只有"分到工作台一档、但这里没登记组件"才会走到 —— 新增入口时两处要一起加
        console.error(`[toolPanel] 没有为工作台入口 ${id} 登记组件`)
        return null
    }
  }

  return (
    <div className="flex-1 min-h-0 flex overflow-hidden bg-paper-card">
      {/* 纵向 tab：每一项都是"一页详情"的入口 */}
      <nav className="w-[72px] shrink-0 flex flex-col items-center gap-1 py-3 border-r border-line-1 bg-paper-card">
        {ENTRIES.map((entry) => (
          <button
            key={entry.id}
            onClick={() => handleEntryClick(entry.id)}
            className={cn(
              'flex flex-col items-center justify-center gap-1 w-14 h-14 rounded-lg transition-colors',
              entry.id === active
                ? 'bg-brand-300/20 text-brand-500'
                : 'text-ink-secondary hover:bg-surface-2'
            )}
            title={entry.label}
          >
            {entry.icon}
            <span className="text-xs">{entry.label}</span>
          </button>
        ))}
      </nav>

      {/* 详情页：进过的页留在树上，切走只隐藏（搜索词/选中项/滚动位置不重置） */}
      <section className="flex-1 min-w-0 overflow-hidden">
        {opened.map((id) => (
          <div key={id} className={cn('h-full w-full', id !== active && 'hidden')}>
            {renderEntry(id)}
          </div>
        ))}
      </section>

      {/* 关系图谱：需要独占空间的独立任务 */}
      {overlay === 'relationship' && currentNovel && (
        <RelationshipGraphDialog workId={currentNovel.id} onClose={() => setOverlay(null)} />
      )}

      {/* 快速取名：选中即落进正文 */}
      <QuickNameDialog
        open={overlay === 'quick-name'}
        onOpenChange={(open) => setOverlay(open ? 'quick-name' : null)}
        onSelectName={handleSelectName}
      />
    </div>
  )
}
