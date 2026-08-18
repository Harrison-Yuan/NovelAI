import { useEffect, useRef, useState } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { Sidebar } from './components/layout/Sidebar'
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
import { CommunityDrawer } from './components/community/CommunityDrawer'
import { ImportNovelDialog } from './components/dialogs/ImportNovelDialog'
import { QuickNameDialog } from './components/dialogs/QuickNameDialog'
import { KeyboardShortcutsDialog } from './components/dialogs/KeyboardShortcutsDialog'
import { useEditorStore } from './stores/editor.store'
import { useShortcut } from './shortcuts/useShortcut'
import { isEmptyContent } from './utils/wordCount'
import { ToastContainer } from './components/ui/toast'
import { FeedbackHost } from './components/ui/feedback'
import { FileText } from 'lucide-react'
import {
  loadWorkById,
  loadWorkByPath,
  openWorkWindow,
  syncBackendProject,
  type WorkMeta,
} from './utils/workLoader'

function App() {
  const {
    currentNovel,
    currentChapter,
    currentView,
    isEditing,
    setIsSaving,
    setIsEditing,
    setLastSaved,
    setCurrentNovel,
    setCurrentChapter,
    setCurrentView,
    updateChapterContent,
    lastOpenedProjectPath,
  } = useNovelStore()
  const { token } = useAuthStore()

  // 启动加载中（骨架屏）
  const [booting, setBooting] = useState(true)
  // 命令面板
  const [paletteOpen, setPaletteOpen] = useState(false)
  // 导入作品弹窗
  const [importOpen, setImportOpen] = useState(false)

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

  // 🔥 启动直达编辑器：
  // 1) 解析窗口参数 ?work=xxx（多窗口场景，明确指定本窗口展示的作品）
  // 2) 否则恢复后端最近打开的项目
  // 3) 都没有 → 空编辑器引导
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
          const novel = await loadWorkById(targetWorkId)
          if (novel) return
        }

        // 无指定作品：优先后端最近打开的项目（project_context 自动恢复）
        const { apiClient } = await import('@/api/client')
        const currentResponse = await apiClient.get('/api/project/current')
        if (currentResponse.data?.project) {
          const loaded = await loadWorkByPath(currentResponse.data.project.path)
          if (loaded) return
        }

        // 🔥 回退：本地持久化的「上次编辑作品」路径
        // 覆盖后端 current 为空的两类场景：未登录（账号隔离返回 null）、后端重启丢失内存状态
        const { lastOpenedProjectPath: lastPath } = useNovelStore.getState()
        if (lastPath) {
          const loaded = await loadWorkByPath(lastPath)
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // 🔥 窗口获得焦点时，把后端「当前项目」同步为本窗口的作品（多窗口共享单后端）
  useEffect(() => {
    const onFocus = () => {
      syncBackendProject()
    }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [])

  // 右侧工具栏状态
  const [activeTool, setActiveTool] = useState<string | null>(null)
  // 🔥 快速取名对话框（右侧工具栏入口，弹窗类不占用面板布局）
  const [quickNameOpen, setQuickNameOpen] = useState(false)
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
  // 右侧面板指左侧为功能面板的工具（弹窗类 relationship、浮层类 community 不占布局宽度）
  const PANEL_TOOLS = [
    'ai-assistant',
    'characters',
    'conflicts',
    'foreshadowing',
    'worldbuilding',
    'outline',
    'templates',
  ]
  const isPanelTool = activeTool !== null && PANEL_TOOLS.includes(activeTool)

  const [sidebarWidth, setSidebarWidth] = useState(() => {
    const v = Number(localStorage.getItem('novel.sidebarWidth'))
    return Number.isFinite(v) && v >= 56 && v <= 480 ? v : 256
  })
  const [rightPanelWidth, setRightPanelWidth] = useState(() => {
    const v = Number(localStorage.getItem('novel.rightPanelWidth'))
    return Number.isFinite(v) && v >= 320 && v <= 760 ? v : 400
  })

  // 🔥 丝滑拖动：拖动中直接改 DOM style（不触发 React 渲染），
  // refs 记录最新宽度供 delta 计算，mouseup 时才同步 state + 持久化
  const sidebarRef = useRef<HTMLDivElement>(null)
  const rightPanelRef = useRef<HTMLDivElement>(null)
  const mainRef = useRef<HTMLElement>(null)
  const sidebarWidthRef = useRef(sidebarWidth)
  const rightPanelWidthRef = useRef(rightPanelWidth)

  // 🔥 拖动中冻结编辑器：①ProseMirror 宽度固定为起始宽度（文本不重排 = 零 reflow）
  // ②contain 隔离布局/绘制传播 ③translateZ 提升合成层（paint 走 GPU）
  // ④body.is-resizing 全局禁用 transition，防布局抖动
  const freezeMain = () => {
    const el = mainRef.current
    if (el && !el.dataset.frozen) {
      const pm = el.querySelector('.ProseMirror') as HTMLElement | null
      if (pm) {
        pm.style.width = `${el.clientWidth}px`
        pm.style.overflowX = 'hidden'
        pm.style.contain = 'layout paint style'
        pm.style.transform = 'translateZ(0)' // 合成层：宽度变化时仅重绘该层
      }
      el.style.contain = 'layout paint'
      el.style.pointerEvents = 'none'
      el.dataset.frozen = '1'
      document.body.classList.add('is-resizing')
    }
  }
  const unfreezeMain = () => {
    const el = mainRef.current
    if (el && el.dataset.frozen) {
      const pm = el.querySelector('.ProseMirror') as HTMLElement | null
      if (pm) {
        pm.style.width = ''
        pm.style.overflowX = ''
        pm.style.contain = ''
        pm.style.transform = ''
      }
      el.style.contain = ''
      el.style.pointerEvents = ''
      delete el.dataset.frozen
      document.body.classList.remove('is-resizing')
    }
  }

  const handleSidebarResize = (delta: number) => {
    freezeMain()
    const next = Math.min(480, Math.max(56, sidebarWidthRef.current + delta))
    if (sidebarRef.current) sidebarRef.current.style.width = `${next}px`
  }
  const handleSidebarResizeEnd = (delta: number) => {
    unfreezeMain()
    const next = Math.min(480, Math.max(56, sidebarWidthRef.current + delta))
    sidebarWidthRef.current = next
    setSidebarWidth(next)
    localStorage.setItem('novel.sidebarWidth', String(next))
  }
  const handleRightPanelResize = (delta: number) => {
    freezeMain()
    // 鼠标右移(delta>0) → 右面板变窄
    const next = Math.min(760, Math.max(320, rightPanelWidthRef.current - delta))
    if (rightPanelRef.current) rightPanelRef.current.style.width = `${next}px`
  }
  const handleRightPanelResizeEnd = (delta: number) => {
    unfreezeMain()
    const next = Math.min(760, Math.max(320, rightPanelWidthRef.current - delta))
    rightPanelWidthRef.current = next
    setRightPanelWidth(next)
    localStorage.setItem('novel.rightPanelWidth', String(next))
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
    // 取名是弹窗类工具，不占用右侧面板
    if (toolId === 'quick-name') {
      setQuickNameOpen(true)
      return
    }
    // 如果点击的是当前激活的工具，则关闭
    setActiveTool(activeTool === toolId ? null : toolId)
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

  // 打开本地作品目录
  const handleOpenWork = async () => {
    const electronAPI = (window as any)?.electronAPI
    const res = electronAPI?.openDirectory ? await electronAPI.openDirectory() : null
    if (res && !res.canceled && res.filePaths?.[0]) {
      await loadWorkByPath(res.filePaths[0])
    }
  }

  // 模版中心：作为右侧工具栏面板展开
  const handleTemplates = () => {
    setActiveTool('templates')
    setCurrentView('editor')
  }

  // 自动保存：isEditing 为 true 时立即保存
  useEffect(() => {
    if (!currentChapter || !currentNovel || !isEditing) return

    // 立即执行保存（防抖已在编辑器内部处理）
    const save = async () => {
      try {
        setIsSaving(true)

        // 处理内容
        let content = currentChapter.content
        if (isEmptyContent(content)) {
          content = ''
          updateChapterContent(currentChapter.id, content)
        }

        let backendWordCount = 0
        let updatedChapterData: any = null

        // 本地项目：保存到本地文件
        const { projectApi } = await import('@/api/project.api')
        const response = await projectApi.saveChapter(currentChapter.id, content)
        backendWordCount = response.word_count || 0
        console.log('📖 章节已保存', currentChapter.id, backendWordCount, '字')

        // 更新本地 store（不更新 content）
        const updatedChapter = {
          ...currentChapter,
          wordCount: backendWordCount,
          mentionedCharacters:
            updatedChapterData?.mentionedCharacters || currentChapter.mentionedCharacters || [],
          content: currentChapter.content,
        }
        const updatedChapters = currentNovel.chapters.map((ch) =>
          ch.id === currentChapter.id ? { ...ch, wordCount: backendWordCount } : ch
        )
        setCurrentNovel({
          ...currentNovel,
          chapters: updatedChapters,
        })
        setCurrentChapter(updatedChapter)

        setLastSaved(new Date())
        setIsEditing(false)
      } catch (error) {
        console.error('自动保存失败:', error)
      } finally {
        setIsSaving(false)
      }
    }

    save()
  }, [isEditing])

  const inEditor = currentView === 'editor' && currentNovel
  // 右侧工具栏/面板在编辑页与大纲详情页都展示（模版详情保持面板可用）
  const showPanel = inEditor || currentView === 'outline-detail'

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
        onNewWork={() => setImportOpen(true)}
        onOpenWork={handleOpenWork}
        onOpenPalette={() => setPaletteOpen(true)}
      />

      {/* 主容器 */}
      <div className="flex-1 flex overflow-hidden relative">
        {/* 左侧边栏：章节列表 - 只在编辑页显示 */}
        {inEditor && <Sidebar width={sidebarWidth} rootRef={sidebarRef} />}
        {/* 左侧分割条：拖动调整章节列表宽度 */}
        {inEditor && (
          <Resizer
            onResize={handleSidebarResize}
            onResizeEnd={handleSidebarResizeEnd}
            title="拖动调整章节列表面板宽度"
          />
        )}

        {/* 中间主内容区 */}
        <main ref={mainRef} className="flex-1 flex flex-col overflow-hidden">
          {booting ? (
            <EditorSkeleton />
          ) : currentView === 'outline-detail' ? (
            <OutlineDetail />
          ) : currentView === 'empty' ? (
            <EmptyEditor onNewWork={() => setImportOpen(true)} onOpenWork={handleOpenWork} />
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
            <EmptyEditor onNewWork={() => setImportOpen(true)} onOpenWork={handleOpenWork} />
          )}
        </main>

        {/* 右侧分割条：拖动调整功能面板宽度（编辑页 / 大纲详情页） */}
        {showPanel && isPanelTool && (
          <Resizer
            onResize={handleRightPanelResize}
            onResizeEnd={handleRightPanelResizeEnd}
            title="拖动调整功能面板宽度"
          />
        )}

        {/* 右侧功能面板 - 由 wrapper 控制宽度，面板内部 w-full 响应拉伸 */}
        {showPanel && isPanelTool && (
          <div
            ref={rightPanelRef}
            style={{ width: rightPanelWidth }}
            className="h-full flex-shrink-0 flex overflow-hidden"
          >
            {activeTool === 'ai-assistant' && <ChatPanel />}
            {activeTool === 'characters' && currentNovel && (
              <CharacterPanel workId={currentNovel.id} />
            )}
            {activeTool === 'conflicts' && currentNovel && (
              <ConflictPanel workId={currentNovel.id} />
            )}
            {activeTool === 'foreshadowing' && currentNovel && (
              <ForeshadowingPanel projectPath={lastOpenedProjectPath || ''} />
            )}
            {activeTool === 'worldbuilding' && currentNovel && (
              <SettingPanel workId={currentNovel.id} />
            )}
            {activeTool === 'outline' && (
              <OutlinePanel
                projectPath={lastOpenedProjectPath || ''}
                onClose={() => setActiveTool(null)}
              />
            )}
            {activeTool === 'templates' && <OutlineTemplates />}
          </div>
        )}

        {/* 圈子浮层抽屉（非模态，覆盖编辑区，可拖宽） */}
        {showPanel && activeTool === 'community' && (
          <CommunityDrawer onClose={() => setActiveTool(null)} />
        )}

        {/* 关系图谱弹窗 - 点击关系按钮时显示 */}
        {showPanel && activeTool === 'relationship' && currentNovel && (
          <RelationshipGraphDialog workId={currentNovel.id} onClose={() => setActiveTool(null)} />
        )}

        {/* 右侧工具栏 - 固定在最右侧 */}
        {showPanel && <RightToolbar onToolSelect={handleToolSelect} activeTool={activeTool} />}
      </div>

      {/* 命令面板 */}
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSwitchWork={handleSwitchWork}
        onNewWork={() => setImportOpen(true)}
        onOpenWork={handleOpenWork}
        onOpenTemplates={handleTemplates}
      />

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

      {/* 键盘快捷键参考浮层（按 ? 或 ⌘/ 唤起） */}
      <KeyboardShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
    </div>
  )
}

export default App
