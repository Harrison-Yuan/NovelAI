import { useEffect, useRef, useState } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { Sidebar } from './components/layout/Sidebar'
import { EditorTabs } from './components/layout/EditorTabs'
import { ToolWorkspace } from './components/layout/ToolWorkspace'
import { Resizer } from './components/layout/Resizer'
import { CommandPalette } from './components/layout/CommandPalette'
import { NovelEditor } from './components/editor/NovelEditor'
import { EmptyEditor } from './components/editor/EmptyEditor'
import { EditorSkeleton } from './components/editor/EditorSkeleton'
import { ChatPanel } from './components/chat/ChatPanel'
import { OutlineDetail } from './pages/OutlineDetail'
import { useToolPanelStore } from './stores/toolPanel.store'
import { useEscapeClose } from './hooks/useEscapeClose'
import { cn } from './lib/utils'
import { ImportNovelDialog } from './components/dialogs/ImportNovelDialog'
import { CreateWorkDialog } from './components/dialogs/CreateWorkDialog'
import { ModelKeyDialog } from './components/dialogs/ModelKeyDialog'
import { KeyboardShortcutsDialog } from './components/dialogs/KeyboardShortcutsDialog'
import { useShortcut } from './shortcuts/useShortcut'
import { ToastContainer } from './components/ui/toast'
import { FeedbackHost } from './components/ui/feedback'
import { FileText } from 'lucide-react'
import {
  ingestAndOpenWork,
  listServerWorks,
  loadWorkById,
  loadWorkByPath,
  openWorkWindow,
  syncBackendProject,
  type WorkMeta,
} from './utils/workLoader'

// 🔥 面板宽度的边界与默认值：只声明一次。
// state 初始化、Resizer 钳位、双击复位全部读这一份，
// 不再出现"拖动中算一遍、松手再算一遍"的重复表达式。
interface WidthCfg {
  storageKey: string
  min: number
  max: number
  def: number
}
const SIDEBAR: WidthCfg = { storageKey: 'novel.sidebarWidth', min: 56, max: 480, def: 256 }
// 右侧只剩案头侧栏这一块（工具都在工作台里），宽度记忆沿用原来的 key
const RIGHT_PANEL: WidthCfg = { storageKey: 'novel.rightPanelWidth', min: 320, max: 760, def: 400 }

/** 读取持久化宽度；越界或被手改过的值一律回落到默认值 */
function readStoredWidth(cfg: WidthCfg): number {
  const v = Number(localStorage.getItem(cfg.storageKey))
  return Number.isFinite(v) && v >= cfg.min && v <= cfg.max ? v : cfg.def
}

function App() {
  const {
    currentNovel,
    currentChapter,
    currentView,
    setCurrentNovel,
    setCurrentChapter,
    setCurrentView,
  } = useNovelStore()
  const { token } = useAuthStore()

  // 启动加载中（骨架屏）
  const [booting, setBooting] = useState(true)
  // 命令面板
  const [paletteOpen, setPaletteOpen] = useState(false)
  // 导入作品弹窗
  const [importOpen, setImportOpen] = useState(false)
  // 新建作品弹窗
  const [createOpen, setCreateOpen] = useState(false)

  // 🔥 启动时静默恢复会话：走 tokenRefreshManager（single-flight），
  //    避免与 401 拦截器并发刷新触发后端 reuse detection；仅在令牌明确失效时清除凭证
  useEffect(() => {
    const restoreSession = async () => {
      try {
        const { tokenRefreshManager } = await import('@/utils/tokenRefreshManager')
        await tokenRefreshManager.restoreSession()
      } catch (error) {
        console.error('❌ 会话恢复异常:', error)
      }
    }
    restoreSession()
  }, [])

  // 🔥 启动直达编辑器（三步全部只问服务端，不读任何本地持久化的作品路径）：
  // 1) 窗口参数 ?work=xxx —— 多窗口场景，明确指定本窗口展示的作品
  // 2) 后端当前项目 /current；为空再退到 /list 里最近打开的一部
  // 3) 都没有 → 空编辑器引导，让用户自己从下拉里挑
  useEffect(() => {
    const boot = async () => {
      // 先清空持久化残留，避免闪旧的 currentNovel
      setCurrentNovel(null)
      setCurrentChapter(null)
      setCurrentView('empty')

      let targetWorkId: string | null = null
      const hash = window.location.hash
      if (hash.startsWith('#/')) {
        const params = new URLSearchParams(hash.slice(2))
        targetWorkId = params.get('work')
      }

      try {
        if (targetWorkId) {
          // 🔥 指定了作品的窗口不许再替作者另选一本。往后走读的是 /current 或 /list[0]，
          // 而那很可能是**另一个窗口正在写的那本书** —— "两个窗口开同一本书"就是这么来的：
          // 带 ?work=B 的窗口只要 B 没打开成功（已删 / 未登录 / 后端重启），它就悄悄落到 A 上。
          // 失败原因 loadWorkById 已经 toast 过，这里只负责停住：本窗口留在无作品引导页。
          await loadWorkById(targetWorkId)
          return
        }

        // 无指定作品：优先后端最近打开的项目（project_context 自动恢复）
        const { apiClient } = await import('@/api/client')
        const currentResponse = await apiClient.get('/api/project/current')
        if (currentResponse.data?.project) {
          const loaded = await loadWorkByPath(currentResponse.data.project.path)
          if (loaded) return
        }

        // 回退：服务端「最近打开的一部」（/list 按 last_opened_at 倒序，且已过滤盘上不在的）。
        // 覆盖后端 current 为空的两类场景：未登录（账号隔离返回 null）、后端重启丢失内存状态。
        // 只问服务端、不碰本地快照：拿一份不知道多久以前的路径去自动 /open，
        // 失败就是用户眼里的"作品打不开"。这里原本读的正是不落盘的旧值 lastOpenedProjectPath。
        const works = await listServerWorks()
        if (works?.[0]) {
          const loaded = await loadWorkByPath(works[0].path)
          if (loaded) return
        }

        // 都没有 → 空编辑器引导
        setCurrentView('empty')
      } catch (error) {
        console.error('❌ 启动恢复作品失败:', error)
        setCurrentView('empty')
      } finally {
        setBooting(false)
      }
    }

    boot()
  }, [])

  // 🔥 窗口获得焦点时，把后端「当前项目」同步为本窗口的作品（多窗口共享单后端）
  useEffect(() => {
    const onFocus = () => {
      syncBackendProject()
    }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [])

  // 工具入口的开关状态：**唯一真源在 toolPanel.store**。
  // 两块是彼此独立的：右侧案头侧栏（与正文并读）与工具工作台（顶掉编辑区）。
  // 分类与去处判据见 lib/toolPanel，不再在这里维护第二份清单。
  const docked = useToolPanelStore((s) => s.docked)
  const closeDocked = useToolPanelStore((s) => s.closeDocked)
  const workspaceOpen = useToolPanelStore((s) => s.workspaceOpen)
  const openWorkspace = useToolPanelStore((s) => s.openWorkspace)
  const closeWorkspace = useToolPanelStore((s) => s.closeWorkspace)
  // 🔥 键盘快捷键参考浮层（按 ? 或 ⌘/ 唤起）
  const [shortcutsOpen, setShortcutsOpen] = useState(false)

  // 🔥 全局快捷键（注册表统一管理，清单见 constants/shortcuts.ts）
  useShortcut({
    id: 'app.command-palette',
    combo: 'cmd+k',
    handler: (e) => {
      e.preventDefault()
      setPaletteOpen((v) => !v)
    },
  })
  useShortcut({
    id: 'app.shortcuts',
    combo: ['?', 'cmd+/'],
    skipWhenTyping: true, // 输入框内 ? 是正常输入，不触发
    handler: (e) => {
      e.preventDefault()
      setShortcutsOpen(true)
    },
  })

  // 🔥 案头侧栏一旦打开过就**留在树上**（收起只是隐藏）：对话轮次是组件内的本地 state，
  // 条件渲染 = 卸载 = 整段对话没了。"问一句再收起来"是每天都会发生的动作。
  const [aiOpened, setAiOpened] = useState(docked === 'ai-assistant')
  useEffect(() => {
    if (docked === 'ai-assistant') setAiOpened(true)
  }, [docked])

  // 工作台同理：开过一次就留在树上（收起只隐藏）。里面每一页都有搜索词、选中条目、
  // 滚动位置这些本地 state，"收起来回正文写两句再打开"不该让它们全部重置。
  const [workspaceVisited, setWorkspaceVisited] = useState(workspaceOpen)
  useEffect(() => {
    if (workspaceOpen) setWorkspaceVisited(true)
  }, [workspaceOpen])

  // Esc 收口在**这一处**：工作台盖在编辑器上，先收它；否则收案头侧栏。
  // 两处各写一个监听就变成"两处都在决定谁收这次 Esc"。压着确认框时不让路，
  // 判据见 hooks/useEscapeClose。
  const closeTopmost = () => {
    if (workspaceOpen) {
      closeWorkspace()
      return
    }
    closeDocked()
  }
  useEscapeClose(closeTopmost, workspaceOpen || docked !== null)

  const [sidebarWidth, setSidebarWidth] = useState(() => readStoredWidth(SIDEBAR))
  const [rightPanelWidth, setRightPanelWidth] = useState(() => readStoredWidth(RIGHT_PANEL))

  // 🔥 面板宽度的唯一真源：写在布局容器的 CSS 变量上。
  // 拖动时 Resizer 直接 setProperty（零 React 渲染），松手后 onCommit 把同一个值
  // 写回 state 与 localStorage。宽度只有这一种表示，
  // 所以不需要"ref 记最新值 + 手写 style.width"这类替身，也不会两处算出不同结果。
  const layoutRef = useRef<HTMLDivElement>(null)

  const commitSidebarWidth = (px: number) => {
    setSidebarWidth(px)
    localStorage.setItem(SIDEBAR.storageKey, String(px))
  }
  const commitPanelWidth = (px: number) => {
    setRightPanelWidth(px)
    localStorage.setItem(RIGHT_PANEL.storageKey, String(px))
  }

  // 🔥 启动 Token 定时刷新调度器
  useEffect(() => {
    if (token) {
      const startScheduler = async () => {
        const { tokenScheduler } = await import('@/utils/tokenScheduler')
        tokenScheduler.startAutoRefresh()
        console.log('🔄 已启动 Token 定时刷新调度器')
      }
      startScheduler()

      return () => {
        const stopScheduler = async () => {
          const { tokenScheduler } = await import('@/utils/tokenScheduler')
          tokenScheduler.stopAutoRefresh()
        }
        stopScheduler()
      }
    }
  }, [token])

  // ==================== 标题栏 / 命令面板 动作 ====================

  // 切换作品：冲刷保存 → 主进程聚焦已有窗口或新开窗口
  const handleSwitchWork = async (work: WorkMeta) => {
    setPaletteOpen(false)
    await openWorkWindow(work.workId, work.title)
  }

  // 入库 / 找回作品：选一个作品目录，收进作品库唯一根后打开
  const handleOpenWork = async () => {
    await ingestAndOpenWork()
  }

  // 模版中心：展开工作台并停在「模版」页（挑一个就走的那种查阅，见 lib/toolPanel）
  const handleTemplates = () => {
    openWorkspace('templates')
    setCurrentView('editor')
  }

  // 🔥 自动保存已移入 novel.store.saveChapterNow：
  // 原先这里是「useEffect 监听全局 isEditing → 保存 currentChapter」，
  // 而 isEditing 由编辑器 3 秒计时器置位、切章时又被清成 false，
  // 于是防抖未到期就切走的编辑既没落盘也没了标记。
  // 现在脏账目按章节记在 store 里，落盘由计时器 / ⌘S / 切章前 flush 三处触发同一动作。

  const inEditor = currentView === 'editor' && currentNovel
  // 案头侧栏与工具工作台在编辑页与大纲详情页都可用；大纲画布是一扇独立窗口，不在此列
  const showPanel = inEditor || currentView === 'outline-detail'
  // 工作台顶掉的是编辑区，所以只在有编辑区可顶的时候展开
  const showWorkspace = showPanel && workspaceOpen
  const aiOpen = docked === 'ai-assistant'

  // 离开可用版面（关掉作品、回到空态）时把工作台收掉，
  // 免得下次进来先看到上一次翻到一半的资料页
  useEffect(() => {
    if (!showPanel && workspaceOpen) closeWorkspace()
  }, [showPanel, workspaceOpen, closeWorkspace])

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-background">
      {/* Toast 提示容器 */}
      <ToastContainer />
      {/* 命令式弹窗（confirm/prompt/message） */}
      <FeedbackHost />

      {/* 标题栏（作品切换 + 保存状态 + 用户菜单） */}
      <TabBar
        currentTitle={currentNovel?.work_name || ''}
        currentWorkId={currentNovel?.id || null}
        onSwitchWork={handleSwitchWork}
        onNewWork={() => setCreateOpen(true)}
        onImportWork={() => setImportOpen(true)}
        onOpenPalette={() => setPaletteOpen(true)}
      />

      {/* 主容器：面板宽度以 CSS 变量为唯一真源（Resizer 拖动时直接改它） */}
      <div
        ref={layoutRef}
        className="flex-1 flex overflow-hidden relative"
        style={
          {
            '--sidebar-w': `${sidebarWidth}px`,
            '--panel-w': `${rightPanelWidth}px`,
          } as React.CSSProperties
        }
      >
        {/* 左侧边栏：章节列表 - 只在编辑页显示；max-w 保证窄窗口下不吃掉编辑区 */}
        {inEditor && <Sidebar />}
        {/* 左侧分割条：拖动调整章节列表宽度 */}
        {inEditor && (
          <Resizer
            cssVar="--sidebar-w"
            targetRef={layoutRef}
            value={sidebarWidth}
            min={SIDEBAR.min}
            max={SIDEBAR.max}
            defaultValue={SIDEBAR.def}
            onCommit={commitSidebarWidth}
            label="章节列表"
          />
        )}

        {/* 中间主内容区 */}
        <main className="flex-1 min-w-0 flex flex-col overflow-hidden">
          {/* 编辑器区：工作台展开时**只隐藏不卸载** —— TipTap 卸载会丢光标、选区与
              尚未落盘的编辑态，而"看一眼资料再回来"最不该付这个代价。
              章节 tab 条随编辑区一起藏起来（工作台里没有"当前章节"这件事）。 */}
          <div
            className={cn(
              'flex-1 min-h-0 flex flex-col overflow-hidden',
              showWorkspace && 'hidden'
            )}
          >
            {/* 🔥 编辑器顶部章节 tab 条：仅编辑页显示；无已打开章节时自身返回 null */}
            {currentView === 'editor' && currentNovel && <EditorTabs />}
            {booting ? (
              <EditorSkeleton />
            ) : currentView === 'outline-detail' ? (
              <OutlineDetail />
            ) : currentView === 'empty' ? (
              <EmptyEditor
                onNewWork={() => setCreateOpen(true)}
                onImportWork={() => setImportOpen(true)}
                onOpenWork={handleOpenWork}
              />
            ) : currentChapter ? (
              <NovelEditor />
            ) : currentNovel ? (
              <div className="flex-1 flex items-center justify-center bg-paper-page">
                <div className="text-center space-y-4">
                  <FileText className="w-16 h-16 text-ink-secondary mx-auto" />
                  <h2 className="text-2xl font-semibold">欢迎使用 神作</h2>
                  <p className="text-muted-foreground">请从左侧选择一个章节开始编辑</p>
                </div>
              </div>
            ) : (
              <EmptyEditor
                onNewWork={() => setCreateOpen(true)}
                onImportWork={() => setImportOpen(true)}
                onOpenWork={handleOpenWork}
              />
            )}
          </div>

          {/* 工具工作台：顶掉编辑区（纵向 tab｜详情页），成员见 lib/toolPanel。
              开过之后收起只隐藏不卸载 —— 各页的搜索词/选中项/滚动位置要留住。 */}
          {showPanel && workspaceVisited && (
            <div
              className={cn(
                'flex-1 min-h-0 flex overflow-hidden',
                !showWorkspace && 'hidden'
              )}
            >
              <ToolWorkspace />
            </div>
          )}
        </main>

        {/* 右侧分割条：拖动调整案头侧栏宽度；右移=变窄。只在侧栏真的占着版面时出现 */}
        {showPanel && aiOpen && (
          <Resizer
            cssVar="--panel-w"
            targetRef={layoutRef}
            value={rightPanelWidth}
            min={RIGHT_PANEL.min}
            max={RIGHT_PANEL.max}
            defaultValue={RIGHT_PANEL.def}
            direction={-1}
            onCommit={commitPanelWidth}
            label="案头"
          />
        )}

        {/* 案头侧栏容器 - 宽度读容器上的 CSS 变量，面板内部 w-full 响应拉伸。
            ⚠️ 容器在**收起之后也留在树上**（整块 display:none）：对话轮次是 ChatPanel
            自己的本地 state，条件渲染 = 卸载 = 整段对话没了。
            宽度给的是 CSS 变量，所以隐藏时不占位置，编辑区会被完整还回来。 */}
        {showPanel && aiOpened && (
          <div
            style={{ width: 'var(--panel-w)' }}
            className={cn(
              'h-full flex-shrink-0 max-w-[55vw] overflow-hidden',
              aiOpen ? 'flex' : 'hidden'
            )}
          >
            <ChatPanel />
          </div>
        )}
      </div>

      {/* 命令面板 */}
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSwitchWork={handleSwitchWork}
        onNewWork={() => setCreateOpen(true)}
        onImportWork={() => setImportOpen(true)}
        onOpenWork={handleOpenWork}
        onOpenTemplates={handleTemplates}
      />

      {/* 新建作品弹窗（下拉/空编辑器/命令面板共用） */}
      <CreateWorkDialog open={createOpen} onOpenChange={setCreateOpen} />

      {/* 导入作品弹窗（全局：下拉/空编辑器/命令面板共用） */}
      <ImportNovelDialog
        open={importOpen}
        onOpenChange={setImportOpen}
        onImportSuccess={async (_workId, _workName, projectPath) => {
          setImportOpen(false)
          if (projectPath) await loadWorkByPath(projectPath)
        }}
      />

      {/* 大纲画布**不挂在这一层**：作者 2026-11-03 第三次改口，画布搬进一只独立窗口
          （`#/outline-canvas?work=xxx`，由 `main.tsx` 那一处按 hash 分叉挂载）。
          这一头只负责工作台里那枚按钮 —— 在这里挂一份画布会同时得到两个入口指同一屏，
          而其中一条改了快捷键/尺寸，另一条不会跟着改。 */}

      {/* 键盘快捷键参考浮层（按 ? 或 ⌘/ 唤起） */}
      <KeyboardShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />

      {/* 配置模型 key（L0-2 b2 那一个输入框）。开关在 store 里，所以只挂这一份：
          菜单里的「设置」与 AI 面板那句「还没有配置模型 key」旁边的按钮共用同一个弹窗。
          挂在这里而不是 UserMenu 内部，是因为未登录时那块菜单根本不存在，而本机后端并不拦他。 */}
      <ModelKeyDialog />
    </div>
  )
}

export default App
