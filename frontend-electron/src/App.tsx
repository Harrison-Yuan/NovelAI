import { useEffect, useState } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { EditorToolbar } from './components/layout/EditorToolbar'
import { Sidebar } from './components/layout/Sidebar'
import { RightToolbar } from './components/layout/RightToolbar'
import { Dashboard } from './pages/Dashboard'
import { HomePage } from './components/pages/HomePage'
import { NovelEditor } from './components/editor/NovelEditor'
import { ChatPanel } from './components/chat/ChatPanel'
import { CharacterPanel } from './components/character/CharacterPanel'
import { SettingPanel } from './components/setting/SettingPanel'
import { OutlinePanel } from './components/outline/OutlinePanel'
import { ConflictPanel } from './components/conflict/ConflictPanel'
import { PlotPanel } from './components/plot/PlotPanel'
import { ForeshadowingPanel } from './components/work/ForeshadowingPanel'
import { RelationshipGraphDialog } from './components/relationship/RelationshipGraphDialog'
import { OutlineTemplates } from './pages/OutlineTemplates'
import { OutlineDetail } from './pages/OutlineDetail'
import { novelApi } from './api/novel.api'
import { isEmptyContent } from './utils/wordCount'
import { ToastContainer } from './components/ui/toast'

function App() {
  const { currentNovel, currentChapter, currentView, isEditing, setIsSaving, setIsEditing, setLastSaved, setCurrentNovel, setCurrentChapter, setCurrentView, updateChapterContent } = useNovelStore()
  const { token } = useAuthStore()

  // 右侧工具栏状态
  const [activeTool, setActiveTool] = useState<string | null>(null)

  // 初始化：清理状态，确保从首页开始
  useEffect(() => {
    setCurrentNovel(null)
    setCurrentChapter(null)
    setCurrentView('dashboard')
  }, [])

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

        // 检查是否是本地项目
        const isLocalProject = !currentNovel.volumes || currentNovel.volumes.length === 0

        let backendWordCount = 0
        let updatedChapterData: any = null

        if (isLocalProject) {
          // 本地项目：保存到本地文件
          const { projectApi } = await import('@/api/project.api')
          const response = await projectApi.saveChapter(currentChapter.id, content)
          backendWordCount = response.word_count || 0
          console.log('📖 本地项目：章节已保存', currentChapter.id, backendWordCount, '字')
        } else {
          // 服务器项目：保存到服务器
          const response = await novelApi.saveChapterContent(
            currentNovel.id,
            currentChapter.id,
            content
          )
          backendWordCount = (response as any).word_count || response.wordCount || 0

          // 刷新章节获取 mentionedCharacters
          updatedChapterData = await novelApi.getChapter(currentNovel.id, currentChapter.id)
        }

        // 更新本地 store（不更新 content）
        const updatedChapter = {
          ...currentChapter,
          wordCount: backendWordCount,
          mentionedCharacters: updatedChapterData?.mentionedCharacters || currentChapter.mentionedCharacters || [],
          content: currentChapter.content
        }
        const updatedChapters = currentNovel.chapters.map(ch =>
          ch.id === currentChapter.id ? { ...ch, wordCount: backendWordCount } : ch
        )
        setCurrentNovel({
          ...currentNovel,
          chapters: updatedChapters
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
        {currentView === 'editor' && currentNovel && <Sidebar />}

        {/* 中间主内容区 */}
        <main className="flex-1 flex flex-col overflow-hidden">
          {currentView === 'dashboard' ? (
            <Dashboard />
          ) : currentView === 'list' ? (
            <HomePage />
          ) : currentView === 'outline-templates' ? (
            <OutlineTemplates />
          ) : currentView === 'outline-detail' ? (
            <OutlineDetail />
          ) : currentChapter ? (
            <NovelEditor />
          ) : currentNovel ? (
            <div className="flex-1 flex items-center justify-center bg-[#f5f5f5]">
              <div className="text-center space-y-4">
                <div className="text-6xl">📝</div>
                <h2 className="text-2xl font-semibold">欢迎使用 AINovel Editor</h2>
                <p className="text-muted-foreground">请从左侧选择一个章节开始编辑</p>
              </div>
            </div>
          ) : (
            <Dashboard />
          )}
        </main>

        {/* 右侧面板 - 根据选择的工具显示不同内容（在工具栏左侧），只在编辑页显示 */}
        {currentView === 'editor' && activeTool === 'ai-assistant' && <ChatPanel />}
        {currentView === 'editor' && activeTool === 'characters' && currentNovel && (
          <CharacterPanel workId={currentNovel.id} />
        )}
        {currentView === 'editor' && activeTool === 'conflicts' && currentNovel && (
          <ConflictPanel workId={currentNovel.id} />
        )}
        {currentView === 'editor' && activeTool === 'plots' && currentNovel && (
          <PlotPanel workId={currentNovel.id} />
        )}
        {currentView === 'editor' && activeTool === 'foreshadowing' && currentNovel && (
          <ForeshadowingPanel
            workId={currentNovel.id}
            onChapterClick={(chapterId) => {
              // 查找并切换到指定章节
              const chapter = currentNovel.chapters.find(ch => ch.id === chapterId)
              if (chapter) {
                setCurrentChapter(chapter)
              }
            }}
          />
        )}
        {currentView === 'editor' && activeTool === 'worldbuilding' && currentNovel && (
          <SettingPanel workId={currentNovel.id} />
        )}
        {currentView === 'editor' && activeTool === 'outline' && (
          <OutlinePanel onClose={() => setActiveTool(null)} />
        )}

        {/* 关系图谱弹窗 - 点击关系按钮时显示 */}
        {currentView === 'editor' && activeTool === 'relationship' && currentNovel && (
          <RelationshipGraphDialog
            workId={currentNovel.id}
            onClose={() => setActiveTool(null)}
          />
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

