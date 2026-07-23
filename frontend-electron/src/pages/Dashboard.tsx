/**
 * 首页 - Dashboard
 * 包含小说作品和模版中心两个入口，以及作者信息
 */

import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useAuthStore } from '@/stores/auth.store'
import { Sparkles, User, Upload, FolderOpen, Lightbulb } from 'lucide-react'
import { apiClient } from '@/api/client'
import { ImportNovelDialog } from '@/components/dialogs/ImportNovelDialog'

export function Dashboard() {
  const { setCurrentView } = useNovelStore()
  const { name } = useAuthStore()
  const [importDialogOpen, setImportDialogOpen] = useState(false)

  // 打开项目
  const handleOpenProject = async () => {
    try {
      const result = await window.electronAPI.openDirectory()

      if (result.canceled || !result.filePaths || result.filePaths.length === 0) {
        return
      }

      const projectPath = result.filePaths[0]

      const response = await apiClient.post('/api/project/open', {
        project_path: projectPath,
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
            indexStatus: ch.index_status || 'unknown', // L1 提取状态
            vectorStatus: ch.vector_status || 'unknown', // 向量索引状态
          }))

          // 调试：输出前3章的状态
          console.log(
            '📊 前3章状态:',
            chapters.slice(0, 3).map((ch: any) => ({
              title: ch.title,
              indexStatus: ch.indexStatus,
              vectorStatus: ch.vectorStatus,
            }))
          )

          // 构造 Novel 对象
          const novel = {
            id: project.work_id,
            work_name: project.work_name,
            novel_genre: '',
            status: project.metadata?.status || 'draft',
            total_words: chapters.reduce((sum: number, ch: any) => sum + ch.wordCount, 0),
            cover_image: undefined,
            chapters: chapters,
            volumes: (project.volumes || []).map((v: any) => ({
              id: v.id,
              title: v.title,
              order: v.order,
              createdAt: v.created_at || new Date().toISOString(),
              updatedAt: v.updated_at || new Date().toISOString(),
              pending: false,
            })), // 支持卷
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            isLocal: project.is_local !== false, // 默认为 true（本地编辑器）
          }

          // 保存项目路径到 store（用于下次自动打开）
          const { setCurrentNovel, setLastOpenedProjectPath } = useNovelStore.getState()
          setLastOpenedProjectPath(projectPath)

          // 设置当前作品并跳转到编辑页面
          setCurrentNovel(novel)

          console.log(`✅ 本地项目已打开: ${project.work_name}，加载了 ${chapters.length} 个章节`)
          console.log(`💾 项目路径已保存: ${projectPath}`)
        }
      }
    } catch (error: any) {
      console.error('打开项目失败:', error)
      alert(error.response?.data?.detail || '打开项目失败')
    }
  }

  // 导航卡片数据
  const navigationCards = [
    {
      id: 'templates',
      title: '模版中心',
      description: '精选大纲模板库',
      icon: Sparkles,
      color: 'from-purple-500 to-purple-600',
      hoverColor: 'hover:from-purple-600 hover:to-purple-700',
      view: 'outline-templates' as const,
    },
    {
      id: 'import',
      title: '导入作品',
      description: '上传 txt 文件导入',
      icon: Upload,
      color: 'from-green-500 to-green-600',
      hoverColor: 'hover:from-green-600 hover:to-green-700',
      action: () => setImportDialogOpen(true), // 打开导入对话框
    },
    {
      id: 'open-project',
      title: '打开项目',
      description: '打开本地项目目录',
      icon: FolderOpen,
      color: 'from-orange-500 to-orange-600',
      hoverColor: 'hover:from-orange-600 hover:to-orange-700',
      action: handleOpenProject,
    },
  ]

  return (
    <>
      <div className="h-full flex flex-col bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
        {/* 头部：作者信息 */}
        <div className="flex-none bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700">
          <div className="max-w-6xl mx-auto px-8 py-6">
            <div className="flex items-center gap-4">
              {/* 头像 */}
              <div className="w-16 h-16 rounded-full bg-gradient-to-br from-blue-400 to-purple-500 flex items-center justify-center text-white text-2xl font-bold shadow-lg">
                {name ? name.charAt(0).toUpperCase() : <User className="w-8 h-8" />}
              </div>

              {/* 作者信息 */}
              <div className="flex-1">
                <div className="flex items-center gap-3">
                  <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                    {name || '作家'}
                  </h1>
                  <span className="px-3 py-1 bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 text-sm rounded-full">
                    普通
                  </span>
                </div>
                <p className="text-gray-500 dark:text-gray-400 mt-1">欢迎回来，继续你的创作之旅</p>
              </div>

              {/* 统计信息 */}
              <div className="flex gap-8">
                <div className="text-center">
                  <div className="text-2xl font-bold text-gray-900 dark:text-white">0</div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">码字好友</div>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-bold text-gray-900 dark:text-white">0</div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">累计字数</div>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-bold text-gray-900 dark:text-white">0</div>
                  <div className="text-sm text-gray-500 dark:text-gray-400">主页粉丝</div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* 主内容区：导航卡片 */}
        <div className="flex-1 overflow-auto">
          <div className="max-w-6xl mx-auto px-8 py-12">
            {/* 标题 */}
            <div className="mb-8">
              <h2 className="text-3xl font-bold text-gray-900 dark:text-white mb-2">开始创作</h2>
              <p className="text-gray-600 dark:text-gray-400">选择一个功能开始你的创作之旅</p>
            </div>

            {/* 导航卡片网格 */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {navigationCards.map((card) => {
                const Icon = card.icon
                return (
                  <button
                    key={card.id}
                    onClick={() => {
                      if ('action' in card && card.action) {
                        card.action()
                      } else if ('view' in card && card.view) {
                        setCurrentView(card.view)
                      }
                    }}
                    className={`
                    group relative overflow-hidden
                    bg-white dark:bg-gray-800
                    rounded-2xl shadow-lg hover:shadow-2xl
                    transition-all duration-300
                    border-2 border-transparent hover:border-gray-200 dark:hover:border-gray-700
                    p-8
                    text-left
                  `}
                  >
                    {/* 背景渐变 */}
                    <div
                      className={`
                    absolute inset-0 bg-gradient-to-br ${card.color} opacity-0 group-hover:opacity-5
                    transition-opacity duration-300
                  `}
                    />

                    {/* 内容 */}
                    <div className="relative z-10">
                      {/* 图标 */}
                      <div
                        className={`
                      w-16 h-16 rounded-xl bg-gradient-to-br ${card.color}
                      flex items-center justify-center
                      mb-4 shadow-lg
                      group-hover:scale-110 transition-transform duration-300
                    `}
                      >
                        <Icon className="w-8 h-8 text-white" />
                      </div>

                      {/* 标题和描述 */}
                      <h3 className="text-2xl font-bold text-gray-900 dark:text-white mb-2 group-hover:text-transparent group-hover:bg-clip-text group-hover:bg-gradient-to-r group-hover:from-blue-600 group-hover:to-purple-600 transition-all duration-300">
                        {card.title}
                      </h3>
                      <p className="text-gray-600 dark:text-gray-400">{card.description}</p>

                      {/* 箭头 */}
                      <div className="mt-6 flex items-center text-gray-400 group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors duration-300">
                        <span className="text-sm font-medium">进入</span>
                        <svg
                          className="w-5 h-5 ml-2 transform group-hover:translate-x-2 transition-transform duration-300"
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M13 7l5 5m0 0l-5 5m5-5H6"
                          />
                        </svg>
                      </div>
                    </div>

                    {/* 装饰性元素 */}
                    <div className="absolute -right-8 -bottom-8 w-32 h-32 bg-gradient-to-br from-blue-400/10 to-purple-400/10 rounded-full blur-2xl group-hover:scale-150 transition-transform duration-500" />
                  </button>
                )
              })}
            </div>

            {/* 快捷功能提示 */}
            <div className="mt-12 p-6 bg-white dark:bg-gray-800 rounded-xl shadow-md border border-gray-200 dark:border-gray-700">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
                <Lightbulb className="h-5 w-5 text-yellow-500" />
                快捷提示
              </h3>
              <ul className="space-y-2 text-gray-600 dark:text-gray-400">
                <li className="flex items-start gap-2">
                  <span className="text-blue-500 mt-1">•</span>
                  <span>
                    在<strong>小说作品</strong>中管理你的所有创作，支持多部作品同时编辑
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-purple-500 mt-1">•</span>
                  <span>
                    在<strong>模版中心</strong>浏览精选大纲模板，快速构建故事框架
                  </span>
                </li>
                <li className="flex items-start gap-2">
                  <span className="text-green-500 mt-1">•</span>
                  <span>使用 AI 助手帮助你生成章节内容、优化文字、构思情节</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </div>

      {/* 导入作品弹窗 */}
      <ImportNovelDialog
        open={importDialogOpen}
        onOpenChange={setImportDialogOpen}
        onImportSuccess={async (_workId, _workName, projectPath) => {
          setImportDialogOpen(false)
          // 导入完成后，调用后端打开项目并加载章节
          try {
            const { projectApi } = await import('@/api/project.api')
            const { setCurrentNovel, setLastOpenedProjectPath } = useNovelStore.getState()

            // 后端在导入过程中已打开项目，这里直接获取章节列表
            const chaptersData = await projectApi.getChapters()

            if (chaptersData.success && chaptersData.chapters) {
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

              const novel = {
                id: _workId,
                work_name: _workName,
                novel_genre: '',
                status: 'draft' as const,
                total_words: chapters.reduce((sum: number, ch: any) => sum + ch.wordCount, 0),
                cover_image: undefined,
                chapters,
                volumes: [],
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                isLocal: true,
              }

              setLastOpenedProjectPath(projectPath)
              setCurrentNovel(novel)
            }
          } catch (err) {
            console.error('导入后自动打开项目失败:', err)
            setCurrentView('editor')
          }
        }}
      />
    </>
  )
}
