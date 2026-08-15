/**
 * 首页 — Dashboard
 *
 * 显示已有作品列表（自动加载）和新建/导入入口
 */

import { useState, useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useAuthStore } from '@/stores/auth.store'
import { projectApi } from '@/api/project.api'
import { apiClient } from '@/api/client'
import {
  Sparkles, User, Upload, BookOpen, Clock,
} from 'lucide-react'
import { ImportNovelDialog } from '@/components/dialogs/ImportNovelDialog'

interface ProjectItem {
  path: string
  title: string
  projectId: string
  createdAt: string
  updatedAt: string
  statistics?: Record<string, any>
}

function formatDate(dateStr: string): string {
  try {
    const d = new Date(dateStr)
    const now = new Date()
    const diffMs = now.getTime() - d.getTime()
    const diffDays = Math.floor(diffMs / 86400000)
    if (diffDays === 0) return '今天'
    if (diffDays === 1) return '昨天'
    if (diffDays < 7) return `${diffDays} 天前`
    return d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
  } catch {
    return dateStr
  }
}

async function openProjectByPath(projectPath: string) {
  const response = await apiClient.post('/api/project/open', {
    project_path: projectPath,
  })

  if (response.data.success) {
    const project = response.data.project
    const chaptersData = await projectApi.getChapters()

    if (chaptersData.success) {
      const chapters = (chaptersData.chapters || []).map((ch: any) => ({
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
        id: project.work_id,
        work_name: project.work_name,
        novel_genre: '',
        status: project.metadata?.status || 'draft',
        total_words: chapters.reduce((sum: number, ch: any) => sum + ch.wordCount, 0),
        cover_image: undefined,
        chapters,
        volumes: (project.volumes || []).map((v: any) => ({
          id: v.id, title: v.title, order: v.order,
          createdAt: v.created_at || new Date().toISOString(),
          updatedAt: v.updated_at || new Date().toISOString(),
          pending: false,
        })),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        isLocal: project.is_local !== false,
      }

      const { setCurrentNovel, setLastOpenedProjectPath } = useNovelStore.getState()
      setLastOpenedProjectPath(projectPath)
      setCurrentNovel(novel)
    }
  }
}

export function Dashboard() {
  const { setCurrentView } = useNovelStore()
  const { name, token } = useAuthStore()
  const [importDialogOpen, setImportDialogOpen] = useState(false)
  const [projects, setProjects] = useState<ProjectItem[]>([])
  const [loading, setLoading] = useState(true)
  const isAuthenticated = !!token

  // 加载当前账号绑定的本地项目列表
  useEffect(() => {
    let cancelled = false
    // 未登录不请求（避免 401 弹"登录已过期"），展示登录引导
    if (!isAuthenticated) {
      setLoading(false)
      return () => { cancelled = true }
    }
    setLoading(true)
    projectApi.listProjects()
      .then(data => {
        if (!cancelled && data.success) {
          setProjects(data.data || [])
        }
      })
      .catch(err => {
        if (!cancelled) console.error('加载项目列表失败:', err)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated])

  // 导航卡片
  const navigationCards = [
    {
      id: 'templates',
      title: '模版中心',
      description: '精选大纲模板库',
      icon: Sparkles,
      color: 'from-purple-500 to-purple-600',
      view: 'outline-templates' as const,
    },
    {
      id: 'import',
      title: '导入作品',
      description: '上传 txt 文件创建新作品',
      icon: Upload,
      color: 'from-green-500 to-green-600',
      action: () => setImportDialogOpen(true),
    },
  ]

  return (
    <>
      <div className="h-full flex flex-col bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
        {/* 头部 */}
        <div className="flex-none bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700">
          <div className="max-w-6xl mx-auto px-8 py-6">
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-full bg-gradient-to-br from-blue-400 to-purple-500 flex items-center justify-center text-white text-2xl font-bold shadow-lg">
                {name ? name.charAt(0).toUpperCase() : <User className="w-8 h-8" />}
              </div>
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
            </div>
          </div>
        </div>

        {/* 主内容区 */}
        <div className="flex-1 overflow-auto">
          <div className="max-w-6xl mx-auto px-8 py-12">
            {/* 导航卡片网格（模版中心 + 导入作品） */}
            <div className="mb-8">
              <h2 className="text-xl font-bold text-gray-900 dark:text-white mb-4">快速入口</h2>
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
                      className="group relative overflow-hidden bg-white dark:bg-gray-800 rounded-2xl shadow-lg hover:shadow-2xl transition-all duration-300 border-2 border-transparent hover:border-gray-200 dark:hover:border-gray-700 p-6 text-left"
                    >
                      <div className={`absolute inset-0 bg-gradient-to-br ${card.color} opacity-0 group-hover:opacity-5 transition-opacity duration-300`} />
                      <div className="relative z-10 flex items-center gap-4">
                        <div className={`w-12 h-12 rounded-xl bg-gradient-to-br ${card.color} flex items-center justify-center shadow-lg group-hover:scale-110 transition-transform duration-300`}>
                          <Icon className="w-6 h-6 text-white" />
                        </div>
                        <div className="flex-1">
                          <h3 className="text-lg font-bold text-gray-900 dark:text-white">{card.title}</h3>
                          <p className="text-sm text-gray-500 dark:text-gray-400">{card.description}</p>
                        </div>
                        <svg className="w-5 h-5 text-gray-400 group-hover:text-blue-600 dark:group-hover:text-blue-400 group-hover:translate-x-1 transition-all" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                        </svg>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* 已有作品列表 */}
            <div>
              <h2 className="text-xl font-bold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
                <BookOpen className="w-5 h-5" />
                我的作品
              </h2>

              {loading ? (
                <div className="flex items-center justify-center py-12 text-gray-400">
                  <div className="animate-spin rounded-full h-6 w-6 border-2 border-blue-500 border-t-transparent mr-3" />
                  加载中...
                </div>
              ) : !isAuthenticated ? (
                <div className="bg-white dark:bg-gray-800 rounded-xl shadow-md border border-gray-200 dark:border-gray-700 p-12 text-center">
                  <User className="w-12 h-12 mx-auto text-gray-300 dark:text-gray-600 mb-4" />
                  <p className="text-gray-500 dark:text-gray-400 mb-2">登录后查看你的本地作品</p>
                  <p className="text-sm text-gray-400 dark:text-gray-500">点击右上角「登录」，打开浏览器完成官网授权</p>
                </div>
              ) : projects.length === 0 ? (
                <div className="bg-white dark:bg-gray-800 rounded-xl shadow-md border border-gray-200 dark:border-gray-700 p-12 text-center">
                  <BookOpen className="w-12 h-12 mx-auto text-gray-300 dark:text-gray-600 mb-4" />
                  <p className="text-gray-500 dark:text-gray-400 mb-2">还没有作品</p>
                  <p className="text-sm text-gray-400 dark:text-gray-500">点击上方「导入作品」开始你的第一部小说</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {projects.map((project) => (
                    <button
                      key={project.projectId}
                      onClick={() => openProjectByPath(project.path)}
                      className="group relative bg-white dark:bg-gray-800 rounded-xl shadow-md hover:shadow-xl transition-all duration-300 border border-gray-200 dark:border-gray-700 hover:border-blue-300 dark:hover:border-blue-700 p-5 text-left overflow-hidden"
                    >
                      {/* 顶部色条 */}
                      <div className="absolute top-0 left-0 right-0 h-1 bg-gradient-to-r from-blue-500 to-purple-500 opacity-0 group-hover:opacity-100 transition-opacity" />

                      {/* 标题 */}
                      <h3 className="font-bold text-gray-900 dark:text-white mb-2 truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">
                        {project.title}
                      </h3>

                      {/* 统计信息 */}
                      <div className="flex items-center gap-3 text-xs text-gray-400">
                        <span className="flex items-center gap-1">
                          <Clock className="w-3 h-3" />
                          {formatDate(project.updatedAt || project.createdAt)}
                        </span>
                        {project.statistics?.chapter_count != null && (
                          <span>{project.statistics.chapter_count} 章</span>
                        )}
                        {project.statistics?.total_words != null && (
                          <span>{(project.statistics.total_words / 10000).toFixed(1)} 万字</span>
                        )}
                      </div>

                      {/* 底部 hover 提示 */}
                      <div className="mt-3 text-xs text-blue-500 opacity-0 group-hover:opacity-100 transition-opacity flex items-center gap-1">
                        <span>点击打开</span>
                        <svg className="w-3 h-3 group-hover:translate-x-0.5 transition-transform" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                        </svg>
                      </div>
                    </button>
                  ))}
                </div>
              )}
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
          // 导入后刷新项目列表
          try {
            const data = await projectApi.listProjects()
            if (data.success) setProjects(data.data || [])
          } catch { /* ignore */ }
          // 自动打开新导入的项目
          if (projectPath) {
            try {
              await openProjectByPath(projectPath)
            } catch (err) {
              console.error('导入后打开项目失败:', err)
            }
          }
        }}
      />
    </>
  )
}
