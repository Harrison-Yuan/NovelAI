import { useEffect, useRef, useState } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { Sidebar } from './components/layout/Sidebar'
import { EditorTabs } from './components/layout/EditorTabs'
import { RightToolbar } from './components/layout/RightToolbar'
import { Resizer } from './components/layout/Resizer'
import { CommandPalette } from './components/layout/CommandPalette'
import { NovelEditor } from './components/editor/NovelEditor'
import { EmptyEditor } from './components/editor/EmptyEditor'
import { EditorSkeleton } from './components/editor/EditorSkeleton'
import { ChatPanel } from './components/chat/ChatPanel'
import { CharacterPanel } from './components/character/CharacterPanel'
import { SettingPanel } from './components/setting/SettingPanel'
import { OutlinePanel } from './components/outline/OutlinePanel'
import { ConflictPanel } from './components/conflict/ConflictPanel'
import { ForeshadowingPanel } from './components/foreshadowing/ForeshadowingPanel'
import { RelationshipGraphDialog } from './components/relationship/RelationshipGraphDialog'
import { OutlineTemplates } from './pages/OutlineTemplates'
import { OutlineDetail } from './pages/OutlineDetail'
import { OutlineCanvasDialog } from './components/outline/OutlineCanvasDialog'
import { CommunityDrawer } from './components/community/CommunityDrawer'
import { FloatPanel } from './components/panel/FloatPanel'
import { useRightPanelStore } from './stores/rightPanel.store'
import { panelForm } from './lib/rightPanel'
import { useEscapeClose } from './hooks/useEscapeClose'
import { cn } from './lib/utils'
import { ImportNovelDialog } from './components/dialogs/ImportNovelDialog'
import { CreateWorkDialog } from './components/dialogs/CreateWorkDialog'
import { QuickNameDialog } from './components/dialogs/QuickNameDialog'
import { ModelKeyDialog } from './components/dialogs/ModelKeyDialog'
import { KeyboardShortcutsDialog } from './components/dialogs/KeyboardShortcutsDialog'
import { useEditorStore } from './stores/editor.store'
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
    lastOpenedProjectPath,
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

  // 右侧工具的开关状态：**唯一真源在 rightPanel.store**（这里曾经是一个 useState）。
  // 搬走的三个理由（关闭按钮要能就近、切换不能重置面板、开关要能被记住）
  // 见 stores/rightPanel.store.ts 的文件头。渲染用哪个容器由 lib/rightPanel 的形态判据决定。
  const activeTool = useRightPanelStore((s) => s.active)
  const openTool = useRightPanelStore((s) => s.open)
  const toggleTool = useRightPanelStore((s) => s.toggle)
  const closeTool = useRightPanelStore((s) => s.close)
  // 🔥 快速取名对话框（右侧工具栏入口，弹窗类不占用面板布局）
  const [quickNameOpen, setQuickNameOpen] = useState(false)
  // 🔥 大纲画布弹窗（入口在大纲面板头上那枚「画布」）。这一格开关**不写进 currentView**：
  // 画布是一扇盖在正文上的窗，不是"作者离开了编辑页"，切走主区会把他的正文藏起来。
  const [outlineCanvasOpen, setOutlineCanvasOpen] = useState(false)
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

  // 🔥 面板宽度状态（localStorage 持久化，拖动分割条调整）
  // 右侧内容用哪种容器由 `lib/rightPanel.panelForm` 判：只有"要与正文并读"的那几个
  // 才推挤布局（dock），查阅/挑选类走覆盖浮层，独立任务走弹窗。那张表就是分类判据，
  // 别再在这里维护第二份清单 —— 两边各写一份，迟早出现"归了类却没人按它渲染"。
  const form = panelForm(activeTool)
  const isDockedTool = form === 'docked'

  // 🔥 驻留面板一旦打开过就**留在树上**（切走只是隐藏），因为它们是分钟级编辑器：
  // 内部有搜索词、选中的条目、滚动位置这些本地 state，而条件渲染 = 卸载 = 全丢。
  // "查一眼大纲再切回来"是每天都会发生的动作，不该每次都从头找。
  // 浮层与弹窗不在此列 —— 它们本来就是用完即走的一次性容器。
  const [openedDocked, setOpenedDocked] = useState<readonly string[]>([])
  useEffect(() => {
    const id = activeTool
    if (!id || panelForm(id) !== 'docked') return
    setOpenedDocked((prev) => (prev.includes(id) ? prev : [...prev, id]))
  }, [activeTool])

  // Esc 收口在**这一处**：驻留面板与浮层共用同一个开关状态，两处各写一个监听
  // 就变成"两处都在决定谁收这次 Esc"。压着确认框时不让路，判据见 hooks/useEscapeClose。
  useEscapeClose(closeTool, form !== null)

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

  // 处理工具选择
  const handleToolSelect = (toolId: string) => {
    // 取名是弹窗类工具，不占用右侧面板（所以它不在 rightPanel 的三档分类里）
    if (toolId === 'quick-name') {
      setQuickNameOpen(true)
      return
    }
    // 点的是当前激活的那一个 ⇒ 收起来。这条对三种容器形态一致（见 lib/rightPanel.nextActive）
    toggleTool(toolId)
  }

  // 🔥 取名选中 → 插入编辑器光标处
  const handleSelectName = (name: string) => {
    const editor = useEditorStore.getState().editor
    if (editor) {
      editor.chain().focus().insertContent(name).run()
    }
    setQuickNameOpen(false)
  }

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

  // 模版中心：打开右侧的模版浮层（它是"挑一个就走"的查阅型，不占版面，见 lib/rightPanel）
  const handleTemplates = () => {
    openTool('templates')
    setCurrentView('editor')
  }

  // 🔥 自动保存已移入 novel.store.saveChapterNow：
  // 原先这里是「useEffect 监听全局 isEditing → 保存 currentChapter」，
  // 而 isEditing 由编辑器 3 秒计时器置位、切章时又被清成 false，
  // 于是防抖未到期就切走的编辑既没落盘也没了标记。
  // 现在脏账目按章节记在 store 里，落盘由计时器 / ⌘S / 切章前 flush 三处触发同一动作。

  const inEditor = currentView === 'editor' && currentNovel
  // 右侧工具栏/面板在编辑页与大纲详情页都展示（模版详情保持面板可用）
  // 大纲画布**不在此列**：它是一扇盖在一切都上面的窗，右侧面板该照常留在底下
  const showPanel = inEditor || currentView === 'outline-detail'

  /** 驻留面板的内容。id 到组件的对应关系只此一处，容器形态由 `lib/rightPanel` 决定 */
  const renderDockedPanel = (id: string) => {
    switch (id) {
      case 'ai-assistant':
        return <ChatPanel />
      case 'characters':
        return currentNovel ? <CharacterPanel workId={currentNovel.id} /> : null
      case 'foreshadowing':
        return <ForeshadowingPanel projectPath={lastOpenedProjectPath || ''} />
      case 'worldbuilding':
        return currentNovel ? <SettingPanel workId={currentNovel.id} /> : null
      case 'conflicts':
        return currentNovel ? <ConflictPanel workId={currentNovel.id} /> : null
      case 'outline':
        return (
          <OutlinePanel
            projectPath={lastOpenedProjectPath || ''}
            onOpenCanvas={() => setOutlineCanvasOpen(true)}
          />
        )
      default:
        // 只有"分到 docked 一档、但这里没登记组件"才会走到 —— 新增工具时两处要一起加。
        // 报出来而不是静默画一片空白：空白看起来像加载慢，而它其实是漏接线。
        console.error(`[rightPanel] 没有为驻留面板 ${id} 登记组件`)
        return null
    }
  }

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
            <div className="flex-1 flex items-center justify-center bg-[#f5f5f5]">
              <div className="text-center space-y-4">
                <FileText className="w-16 h-16 text-gray-400 mx-auto" />
                <h2 className="text-2xl font-semibold">欢迎使用 AINovel Editor</h2>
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
        </main>

        {/* 右侧分割条：拖动调整驻留面板宽度；右移=变窄。
            只在真的有驻留面板占着版面时才出现 —— 浮层与弹窗不占布局（见 lib/rightPanel）。 */}
        {showPanel && isDockedTool && (
          <Resizer
            cssVar="--panel-w"
            targetRef={layoutRef}
            value={rightPanelWidth}
            min={RIGHT_PANEL.min}
            max={RIGHT_PANEL.max}
            defaultValue={RIGHT_PANEL.def}
            direction={-1}
            onCommit={commitPanelWidth}
            label="功能面板"
          />
        )}

        {/* 驻留面板容器 - 宽度读容器上的 CSS 变量，面板内部 w-full 响应拉伸。
            ⚠️ 容器在**关掉之后也留在树上**（整块 display:none），这是 keep-alive 的一半：
            另一半是里面那几块面板各自 `hidden`。只留容器不留面板，或反过来，都保不住
            面板内部的搜索词/选中项/滚动位置 —— 而那正是"切走再切回被重置"的成因。
            宽度给的是 CSS 变量，所以隐藏时不占位置，编辑区会被完整还回来。 */}
        {showPanel && openedDocked.length > 0 && (
          <div
            style={{ width: 'var(--panel-w)' }}
            className={cn(
              'h-full flex-shrink-0 max-w-[55vw] overflow-hidden',
              isDockedTool ? 'flex' : 'hidden'
            )}
          >
            {openedDocked.map((id) => (
              <div key={id} className={cn('h-full w-full', id !== activeTool && 'hidden')}>
                {renderDockedPanel(id)}
              </div>
            ))}
          </div>
        )}

        {/* 浮层（非模态，覆盖编辑区，可拖宽）：查阅/挑选型，用完即走，不需要与正文并读 */}
        {showPanel && activeTool === 'community' && <CommunityDrawer onClose={closeTool} />}
        {showPanel && activeTool === 'templates' && (
          <FloatPanel
            storageKey="novel.templatesWidth"
            defaultWidth={520}
            minWidth={400}
            maxWidth={720}
          >
            <OutlineTemplates />
          </FloatPanel>
        )}

        {/* 关系图谱弹窗 - 需要独占空间的独立任务 */}
        {showPanel && activeTool === 'relationship' && currentNovel && (
          <RelationshipGraphDialog workId={currentNovel.id} onClose={closeTool} />
        )}

        {/* 右侧工具栏 - 固定在最右侧 */}
        {showPanel && <RightToolbar onToolSelect={handleToolSelect} activeTool={activeTool} />}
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

      {/* 快速取名弹窗（右侧工具栏入口） */}
      <QuickNameDialog
        open={quickNameOpen}
        onOpenChange={setQuickNameOpen}
        onSelectName={handleSelectName}
      />

      {/* 大纲画布（入口只有大纲面板头上那一枚 ⇒ 开关住在这一层就够。
          哪天命令面板也要开它，就照下面 ModelKeyDialog 那句先例把开关搬进 store ——
          两个入口各持一份布尔，会得到两扇关不掉的窗。 */}
      <OutlineCanvasDialog
        open={outlineCanvasOpen}
        onOpenChange={setOutlineCanvasOpen}
        projectPath={lastOpenedProjectPath || ''}
      />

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
