import { useEffect, useRef, useState } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { EditorToolbar } from './components/layout/EditorToolbar'
import { Sidebar } from './components/layout/Sidebar'
import { RightToolbar } from './components/layout/RightToolbar'
import { Resizer } from './components/layout/Resizer'
import { Dashboard } from './pages/Dashboard'
import { NovelEditor } from './components/editor/NovelEditor'
import { ChatPanel } from './components/chat/ChatPanel'
import { CharacterPanel } from './components/character/CharacterPanel'
import { SettingPanel } from './components/setting/SettingPanel'
import { OutlinePanel } from './components/outline/OutlinePanel'
import { ConflictPanel } from './components/conflict/ConflictPanel'
import { ForeshadowingPanel } from './components/foreshadowing/ForeshadowingPanel'
import { RelationshipGraphDialog } from './components/relationship/RelationshipGraphDialog'
import { OutlineTemplates } from './pages/OutlineTemplates'
import { OutlineDetail } from './pages/OutlineDetail'
import { isEmptyContent } from './utils/wordCount'
import { ToastContainer } from './components/ui/toast'
import { FileText } from 'lucide-react'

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

  // 🔥 启动时静默恢复会话：用主进程加密存储的 refresh token 换发 access token
  useEffect(() => {
    const restoreSession = async () => {
      try {
        const { tokenSecureStore } = await import('@/utils/tokenSecureStore')
        const refreshToken = await tokenSecureStore.get()
        if (!refreshToken) return

        const { authApi } = await import('@/api/auth.api')
        const { useAuthStore } = await import('@/stores/auth.store')
        const data = await authApi.refresh(refreshToken)
        useAuthStore.getState().setAuth(
          data.access_token,
          data.user.id,
          data.user.name || '',
          data.user.email || '',
          data.refresh_token
        )
        console.log('✅ 会话已静默恢复')
      } catch {
        // refresh token 失效（过期/吊销）：清除本地凭证
        const { tokenSecureStore } = await import('@/utils/tokenSecureStore')
        await tokenSecureStore.clear()
        console.warn('⚠️ 会话恢复失败，已清除本地凭证')
      }
    }
    restoreSession()
  }, [])

  // 右侧工具栏状态
  const [activeTool, setActiveTool] = useState<string | null>(null)

  // 🔥 面板宽度状态（localStorage 持久化，拖动分割条调整）
  // 右侧面板指左侧为功能面板的工具（弹窗类 relationship 不占布局宽度）
  const PANEL_TOOLS = [
    'ai-assistant',
    'characters',
    'conflicts',
    'foreshadowing',
    'worldbuilding',
    'outline',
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

  // 初始化：检查后端是否有已恢复的项目
  useEffect(() => {
    const checkBackendProject = async () => {
      try {
        const { apiClient } = await import('@/api/client')
        // 后端 project_context 启动时会自动恢复上次打开的项目
        const currentResponse = await apiClient.get('/api/project/current')

        if (currentResponse.data?.project) {
          const project = currentResponse.data.project
          const projectPath = project.path

          console.log(`� 后端已有打开的项目: ${project.work_name} (${projectPath})`)

          // 保存路径到 store（供其他组件使用）
          const { setLastOpenedProjectPath } = useNovelStore.getState()
          setLastOpenedProjectPath(projectPath)

          // 从本地文件系统读取章节列表
          const { projectApi } = await import('@/api/project.api')
          const chaptersData = await projectApi.getChapters()

          if (chaptersData.success) {
            // 构造章节列表
            const chapters = chaptersData.chapters.map((ch: any) => ({
              id: ch.id,
              title: ch.title,
              content: ch.content || '',
              order: ch.order,
              wordCount: ch.word_count || 0,
              createdAt: ch.created_at || new Date().toISOString(),
              updatedAt: ch.updated_at || new Date().toISOString(),
              volumeId: ch.volume_id || null,
              pending: false,
              indexStatus: ch.index_status || 'unknown',
              vectorStatus: ch.vector_status || 'unknown',
            }))

            // 去重
            const uniqueChapters = chapters.filter(
              (ch: any, index: number, self: any[]) =>
                index === self.findIndex((c: any) => c.id === ch.id)
            )

            if (uniqueChapters.length < chapters.length) {
              console.warn(
                `⚠️ 检测到重复章节，已去重: ${chapters.length} -> ${uniqueChapters.length}`
              )
            }

            // 构造 Novel 对象
            const novel = {
              id: project.work_id,
              work_name: project.work_name,
              novel_genre: '',
              status: project.metadata?.status || ('draft' as const),
              total_words: uniqueChapters.reduce((sum: number, ch: any) => sum + ch.wordCount, 0),
              cover_image: undefined,
              chapters: uniqueChapters,
              volumes: (project.volumes || []).map((v: any) => ({
                id: v.id,
                title: v.title,
                order: v.order,
                createdAt: v.created_at || new Date().toISOString(),
              })),
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              isLocal: project.is_local || false,
            }

            setCurrentNovel(novel)
            console.log(
              `✅ 自动打开项目成功: ${project.work_name}，加载了 ${uniqueChapters.length} 个章节`
            )
          }
        } else {
          console.log('📋 后端没有打开的项目，显示 Dashboard')
          setCurrentView('dashboard')
        }
      } catch (error: any) {
        console.error('❌ 检查后端项目失败:', error)
        setCurrentView('dashboard')
      }
    }

    checkBackendProject()
  }, [])

  // 🔥 启动 Token 定时刷新调度器
  useEffect(() => {
    if (token) {
      const startScheduler = async () => {
        const { tokenScheduler } = await import('@/utils/tokenScheduler')
        tokenScheduler.startAutoRefresh()
        console.log('🔄 已启动 Token 定时刷新调度器')
      }
      startScheduler()

      // 清理函数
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
    // 如果点击的是当前激活的工具，则关闭
    setActiveTool(activeTool === toolId ? null : toolId)
  }

  // 调试：输出认证状态
  useEffect(() => {
    console.log('🔐 App 认证状态:', {
      storeToken: token,
      localStorageToken: localStorage.getItem('authToken'),
    })
  }, [token])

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

  // 如果是 OAuth 回调，显示回调处理页面
  return (
    <div className="h-screen flex flex-col overflow-hidden bg-background">
      {/* Toast 提示容器 */}
      <ToastContainer />

      {/* 自定义标题栏（标签页 + 用户菜单） */}
      <TabBar />

      {/* 编辑器工具栏（查找替换、取名等功能）- 只在编辑页显示 */}
      {currentView === 'editor' && <EditorToolbar />}

      {/* 主容器 */}
      <div className="flex-1 flex overflow-hidden">
        {/* 左侧边栏：章节列表 - 只在编辑页显示 */}
        {currentView === 'editor' && currentNovel && (
          <Sidebar width={sidebarWidth} rootRef={sidebarRef} />
        )}
        {/* 左侧分割条：拖动调整章节列表宽度 */}
        {currentView === 'editor' && currentNovel && (
          <Resizer
            onResize={handleSidebarResize}
            onResizeEnd={handleSidebarResizeEnd}
            title="拖动调整章节列表面板宽度"
          />
        )}

        {/* 中间主内容区 */}
        <main ref={mainRef} className="flex-1 flex flex-col overflow-hidden">
          {currentView === 'dashboard' ? (
            <Dashboard />
          ) : currentView === 'outline-templates' ? (
            <OutlineTemplates />
          ) : currentView === 'outline-detail' ? (
            <OutlineDetail />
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
            <Dashboard />
          )}
        </main>

        {/* 右侧分割条：拖动调整功能面板宽度 */}
        {currentView === 'editor' && isPanelTool && (
          <Resizer
            onResize={handleRightPanelResize}
            onResizeEnd={handleRightPanelResizeEnd}
            title="拖动调整功能面板宽度"
          />
        )}

        {/* 右侧功能面板 - 由 wrapper 控制宽度，面板内部 w-full 响应拉伸 */}
        {currentView === 'editor' && isPanelTool && (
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
          </div>
        )}

        {/* 关系图谱弹窗 - 点击关系按钮时显示 */}
        {currentView === 'editor' && activeTool === 'relationship' && currentNovel && (
          <RelationshipGraphDialog workId={currentNovel.id} onClose={() => setActiveTool(null)} />
        )}

        {/* 右侧工具栏 - 固定在最右侧，只在编辑页显示 */}
        {currentView === 'editor' && currentNovel && (
          <RightToolbar onToolSelect={handleToolSelect} activeTool={activeTool} />
        )}
      </div>
    </div>
  )
}

export default App
