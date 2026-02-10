import { useEffect, useState, useRef } from 'react'
import { useNovelStore } from './stores/novel.store'
import { useAuthStore } from './stores/auth.store'
import { TabBar } from './components/layout/TabBar'
import { EditorToolbar } from './components/layout/EditorToolbar'
import { Sidebar } from './components/layout/Sidebar'
import { RightToolbar } from './components/layout/RightToolbar'
import { Dashboard } from './pages/Dashboard'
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
import { OAuthCallback } from './pages/OAuthCallback'
import { isEmptyContent } from './utils/wordCount'
import { ToastContainer } from './components/ui/toast'
import { FileText } from 'lucide-react'

function App() {
  const { currentNovel, currentChapter, currentView, isEditing, setIsSaving, setIsEditing, setLastSaved, setCurrentNovel, setCurrentChapter, setCurrentView, updateChapterContent } = useNovelStore()
  const { token } = useAuthStore()

  // 检查是否是 OAuth 回调
  const [isOAuthCallback, setIsOAuthCallback] = useState(false)

  useEffect(() => {
    // 检测 URL 中是否有 OAuth 回调参数
    const urlParams = new URLSearchParams(window.location.search)
    const code = urlParams.get('code')
    const state = urlParams.get('state')

    if (code && state) {
      console.log('🔐 检测到 OAuth 回调')
      setIsOAuthCallback(true)
    }
  }, [])

  // 右侧工具栏状态
  const [activeTool, setActiveTool] = useState<string | null>(null)

  // 初始化：尝试自动打开上次的项目
  useEffect(() => {
    const autoOpenLastProject = async () => {
      const { lastOpenedProjectPath } = useNovelStore.getState()

      if (!lastOpenedProjectPath) {
        // 没有上次打开的项目，显示 Dashboard
        console.log('📋 没有上次打开的项目，显示 Dashboard')
        setCurrentView('dashboard')
        return
      }

      try {
        console.log(`🔄 尝试自动打开上次的项目: ${lastOpenedProjectPath}`)

        // 调用后端 API 打开项目
        const { apiClient } = await import('@/api/client')
        const response = await apiClient.post('/api/project/open', {
          project_path: lastOpenedProjectPath
        })

        if (response.data.success) {
          const project = response.data.project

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
              indexStatus: ch.index_status || 'unknown',  // L1 提取状态
              vectorStatus: ch.vector_status || 'unknown'  // 向量索引状态
            }))

            // 🔥 去重：确保没有重复的章节 ID
            const uniqueChapters = chapters.filter((ch: any, index: number, self: any[]) =>
              index === self.findIndex((c: any) => c.id === ch.id)
            )

            if (uniqueChapters.length < chapters.length) {
              console.warn(`⚠️ 检测到重复章节，已去重: ${chapters.length} -> ${uniqueChapters.length}`)
            }

            // 构造 Novel 对象
            const novel = {
              id: project.work_id,
              work_name: project.work_name,
              novel_genre: '',
              status: project.metadata?.status || 'draft',
              total_words: uniqueChapters.reduce((sum: number, ch: any) => sum + ch.wordCount, 0),
              cover_image: undefined,
              chapters: uniqueChapters,
              volumes: (project.volumes || []).map((v: any) => ({
                id: v.id,
                title: v.title,
                order: v.order,
                createdAt: v.created_at || new Date().toISOString(),
              })),  // 支持卷
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              isLocal: project.is_local || false  // 标记是否为本地项目
            }

            // 设置当前作品并跳转到编辑页面
            setCurrentNovel(novel)
            console.log(`✅ 自动打开项目成功: ${project.work_name}，加载了 ${uniqueChapters.length} 个章节`)

            // 延迟检查全局索引状态（使用事件统一触发）
            setTimeout(() => {
              window.dispatchEvent(new CustomEvent('check-global-index'))
            }, 2000)
          }
        }
      } catch (error: any) {
        console.error('❌ 自动打开项目失败:', error)
        // 如果自动打开失败，显示 Dashboard
        setCurrentView('dashboard')
      }
    }

    autoOpenLastProject()

    // 监听全局索引检查事件
    const handleCheckIndex = () => {
      checkAndStartGlobalIndex()
    }
    window.addEventListener('check-global-index', handleCheckIndex)

    return () => {
      window.removeEventListener('check-global-index', handleCheckIndex)
    }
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


  // 🔥 防抖：防止短时间内重复触发索引检查
  const lastCheckTimeRef = useRef<number>(0)
  const isCheckingRef = useRef<boolean>(false)  // 🔥 新增：防止并发检查
  const CHECK_DEBOUNCE_MS = 5000  // 5秒内不重复检查

  // 检查并启动全局索引
  const checkAndStartGlobalIndex = async () => {
    // 🔥 如果正在检查中，直接返回
    if (isCheckingRef.current) {
      console.log('⏭️ 已有检查正在进行，跳过')
      return
    }

    try {
      // 🔥 防抖检查
      const now = Date.now()
      if (now - lastCheckTimeRef.current < CHECK_DEBOUNCE_MS) {
        console.log(`⏭️ 跳过重复检查（距离上次检查 ${now - lastCheckTimeRef.current}ms）`)
        return
      }
      lastCheckTimeRef.current = now
      isCheckingRef.current = true  // 🔥 设置为正在检查

      const { apiClient } = await import('@/api/client')
      const { lastOpenedProjectPath } = useNovelStore.getState()

      // 如果没有项目路径，直接返回
      if (!lastOpenedProjectPath) {
        console.log('⚠️ 没有项目路径，跳过索引检查')
        return
      }

      // 1. 先检查进度（是否有未完成的索引）
      const progressResponse = await apiClient.get('/api/global-index/progress', {
        params: { project_path: lastOpenedProjectPath }
      })
      const progress = progressResponse.data

      console.log(`🔍 索引进度:`, progress)

      // 2. 如果有未完成的索引，提示用户是否继续
      if (progress.status === 'building') {
        const indexed = progress.progress?.current || 0
        const total = progress.progress?.total || 0

        const shouldResume = window.confirm(
          `检测到未完成的索引（已索引 ${indexed}/${total} 章），是否继续？`
        )

        if (shouldResume) {
          console.log('🔄 用户选择继续索引')
          await apiClient.post('/api/global-index/resume', {}, {
            params: { project_path: lastOpenedProjectPath }
          })
          console.log('✅ 索引续传已启动')
        } else {
          console.log('⏸️ 用户取消继续索引')
        }

        // 🔥 处理完未完成的索引后，直接返回，不再检查新索引
        return
      }

      // 🔥 只有在没有进行中的索引时，才检查是否需要新建索引
      // 3. 检查统计信息
      const statsResponse = await apiClient.get('/api/global-index/stats', {
        params: { project_path: lastOpenedProjectPath }
      })
      const stats = statsResponse.data
      const { total_chapters, l1_count, layers, is_complete, top_layer } = stats

      console.log(`📊 索引统计: 总共 ${total_chapters} 章，L1=${l1_count}/${total_chapters}`)
      if (layers) {
        Object.entries(layers).forEach(([layer, info]: [string, any]) => {
          console.log(`  - ${layer}: ${info.indexed}/${info.total} (${info.progress}%)`)
        })
      }

      // 4. 🔥 检查是否已完成
      if (is_complete) {
        console.log(`✅ 全局索引已完成: 顶层=${top_layer}`)
        return
      }

      // 5. 计算未索引的数量
      let message = '检测到未索引数据：\n\n'
      let hasPending = false

      if (layers) {
        Object.entries(layers).forEach(([layer, info]: [string, any]) => {
          if (info.pending > 0) {
            hasPending = true
            if (layer === 'L1') {
              message += `📄 ${layer} 章节索引：${info.pending} 个待提取（共 ${info.total} 章）\n`
            } else {
              message += `📖 ${layer} 聚合单元：${info.pending} 个待提取（共 ${info.total} 个）\n`
            }
          }
        })
      }

      if (!hasPending) {
        console.log('✅ 所有索引已完成')
        return
      }

      message += '\n是否立即构建索引？\n\n全局索引可以帮助 AI 更好地理解作品内容。'

      const shouldBuild = window.confirm(message)
      if (shouldBuild) {
        console.log(`🚀 用户选择构建索引`)
        await apiClient.post('/api/global-index/build', {
          arc_size: 10,
          max_concurrency: 50
        }, {
          params: { project_path: lastOpenedProjectPath }
        })
        console.log('✅ 索引构建已启动')
      } else {
        console.log('⏭️ 用户跳过索引')
      }

    } catch (error) {
      console.error('❌ 检查索引状态失败:', error)
    } finally {
      isCheckingRef.current = false  // 🔥 重置检查标志
    }
  }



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

  // 如果是 OAuth 回调，显示回调处理页面
  if (isOAuthCallback) {
    return <OAuthCallback />
  }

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

