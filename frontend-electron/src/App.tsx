import { useEffect } from 'react'
import { useNovelStore } from './stores/novel.store'
import { Sidebar } from './components/layout/Sidebar'
import { NovelEditor } from './components/editor/NovelEditor'
import { ChatPanel } from './components/chat/ChatPanel'
import { novelApi } from './api/novel.api'

function App() {
  const { currentNovel, currentChapter, setIsSaving, setLastSaved } = useNovelStore()

  // 自动保存
  useEffect(() => {
    if (!currentChapter || !currentNovel) return

    const timer = setTimeout(async () => {
      try {
        setIsSaving(true)
        await novelApi.saveChapterContent(
          currentNovel.id,
          currentChapter.id,
          currentChapter.content
        )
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
    <div className="h-screen flex overflow-hidden bg-background">
      <Sidebar />
      
      <main className="flex-1 flex flex-col">
        {currentChapter ? (
          <NovelEditor />
        ) : (
          <div className="flex-1 flex items-center justify-center">
            <div className="text-center space-y-4">
              <div className="text-6xl">📝</div>
              <h2 className="text-2xl font-semibold">欢迎使用 AINovel Editor</h2>
              <p className="text-muted-foreground">
                {currentNovel
                  ? '请选择一个章节开始编辑'
                  : '请先创建或选择一部作品'}
              </p>
            </div>
          </div>
        )}
      </main>

      {/* AI 助手对话框 */}
      <ChatPanel />
    </div>
  )
}

export default App

