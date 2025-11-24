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
import { OutlinePanel } from './components/outline/OutlinePanel'
import { OutlineTemplates } from './pages/OutlineTemplates'
import { OutlineDetail } from './pages/OutlineDetail'
import { novelApi } from './api/novel.api'
import { isEmptyContent } from './utils/wordCount'

function App() {
  const { currentNovel, currentChapter, currentView, setIsSaving, setLastSaved, setCurrentNovel, setCurrentChapter, setCurrentView, updateChapterContent } = useNovelStore()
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

  // 自动保存
  useEffect(() => {
    if (!currentChapter || !currentNovel) return

    const timer = setTimeout(async () => {
      try {
        setIsSaving(true)
        
        // 处理内容：如果是空内容，清理为空字符串
        let content = currentChapter.content
        if (isEmptyContent(content)) {
          content = ''
          // 同步更新 store
          if (currentChapter) {
            updateChapterContent(currentChapter.id, content)
          }
        }
        
        // 保存到后端（字数由后端自动计算）
        const response = await novelApi.saveChapterContent(
          currentNovel.id,
          currentChapter.id,
          content
        )
        
        // 使用后端返回的字数更新本地 store
        const backendWordCount = (response as any).word_count || response.wordCount || 0
        if (currentChapter.wordCount !== backendWordCount) {
          const updatedChapter = { ...currentChapter, wordCount: backendWordCount }
          const updatedChapters = currentNovel.chapters.map(ch =>
            ch.id === currentChapter.id ? { ...ch, wordCount: backendWordCount } : ch
          )
          setCurrentNovel({
            ...currentNovel,
            chapters: updatedChapters
          })
          setCurrentChapter(updatedChapter)
        }
        
        setLastSaved(new Date())
      } catch (error) {
        console.error('自动保存失败:', error)
      } finally {
        setIsSaving(false)
      }
    }, 3000) // 3秒后自动保存

    return () => clearTimeout(timer)
  }, [currentChapter?.content, currentChapter?.id, currentNovel?.id])

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-background">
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
        {currentView === 'editor' && activeTool === 'outline' && (
          <OutlinePanel onClose={() => setActiveTool(null)} />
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

