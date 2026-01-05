import { useEffect, useState } from 'react'
import { novelApi } from '@/api/novel.api'
import { X, ChevronDown, ChevronRight, FolderOpen, Folder } from 'lucide-react'
import { cn } from '@/lib/utils'
import { mindmapToMarkdown } from '@/utils/mindmapToMarkdown'
import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import { Markdown } from 'tiptap-markdown'

interface OutlineTemplate {
  id: string
  title: string
  description?: string
  category?: string
}

interface OutlinePanelProps {
  onClose: () => void
}

// 分类映射
const CATEGORY_NAMES: Record<string, string> = {
  general: '总纲模板',
  detail: '细纲模板',
  detailed: '细纲模板',  // 兼容 detailed
  opening: '开头模板',
}

export function OutlinePanel({ onClose }: OutlinePanelProps) {
  const [templates, setTemplates] = useState<OutlineTemplate[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedTemplate, setSelectedTemplate] = useState<OutlineTemplate | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(new Set(['general', 'detail', 'detailed', 'opening']))

  // 使用 TipTap 编辑器（只读模式）展示 Markdown
  const editor = useEditor({
    extensions: [
      StarterKit,
      Markdown.configure({
        html: false,
        transformPastedText: false,
        transformCopiedText: false,
      }),
    ],
    content: '# 大纲预览\n\n请从右侧选择一个大纲模板查看详情。',
    editable: false, // 只读模式
    editorProps: {
      attributes: {
        class: 'prose prose-sm max-w-none focus:outline-none',
      },
    },
  })

  useEffect(() => {
    loadTemplates()
  }, [])

  const loadTemplates = async () => {
    try {
      setLoading(true)
      const data = await novelApi.getOutlineTemplates()
      setTemplates(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败')
      console.error('加载大纲模板失败:', err)
    } finally {
      setLoading(false)
    }
  }

  // 切换分类展开/收起
  const toggleCategory = (category: string) => {
    setExpandedCategories(prev => {
      const newSet = new Set(prev)
      if (newSet.has(category)) {
        newSet.delete(category)
      } else {
        newSet.add(category)
      }
      return newSet
    })
  }

  // 按分类分组模板
  const groupedTemplates = templates.reduce((acc, template) => {
    const category = template.category || 'general'
    if (!acc[category]) {
      acc[category] = []
    }
    acc[category].push(template)
    return acc
  }, {} as Record<string, OutlineTemplate[]>)

  const handleTemplateClick = async (template: OutlineTemplate) => {
    try {
      setSelectedTemplate(template)
      setLoadingDetail(true)

      // 获取模板详情
      const detail = await novelApi.getOutlineTemplateDetail(template.id)
      console.log('大纲模板详情:', detail)
      console.log('mindMap 数据:', detail?.mindMap)

      // 将思维导图数据转换为 Markdown
      const markdown = mindmapToMarkdown(detail)
      console.log('转换后的 Markdown:', markdown)

      // 更新编辑器内容
      if (editor) {
        editor.commands.setContent(markdown)
      }
    } catch (err) {
      console.error('获取模板详情失败:', err)
      if (editor) {
        editor.commands.setContent('# 加载失败\n\n无法加载该大纲模板的详情。')
      }
    } finally {
      setLoadingDetail(false)
    }
  }

  return (
    <div className="flex h-full border-l border-gray-200">
      {/* 左侧：Markdown 展示区 */}
      <div className="w-[300px] bg-white flex flex-col border-r border-gray-200">
        {/* 头部 */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
          <h2 className="text-sm font-semibold text-gray-900">大纲预览</h2>
          <button
            onClick={onClose}
            className="p-1 hover:bg-gray-100 rounded transition-colors"
            title="关闭"
          >
            <X className="w-4 h-4 text-gray-500" />
          </button>
        </div>

        {/* Markdown 内容 */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {loadingDetail ? (
            <div className="flex items-center justify-center h-32">
              <div className="text-sm text-gray-500">加载中...</div>
            </div>
          ) : (
            <EditorContent editor={editor} />
          )}
        </div>
      </div>

      {/* 右侧：大纲列表 */}
      <div className="w-[162px] bg-white flex flex-col">
        {/* 头部 */}
        <div className="px-3 py-3 border-b border-gray-200">
          <h2 className="text-sm font-semibold text-gray-900">大纲模板</h2>
        </div>

        {/* 列表区域 */}
        <div className="flex-1 overflow-y-auto">
          {loading ? (
            <div className="flex items-center justify-center h-32">
              <div className="text-xs text-gray-500">加载中...</div>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center h-32 px-2">
              <div className="text-xs text-red-500 text-center">{error}</div>
            </div>
          ) : templates.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-32 px-2 text-center">
              <p className="text-xs text-gray-500">暂无模板</p>
            </div>
          ) : (
            <div>
              {Object.entries(groupedTemplates).map(([category, categoryTemplates]) => {
                const isExpanded = expandedCategories.has(category)
                const categoryName = CATEGORY_NAMES[category] || category

                return (
                  <div key={category}>
                    {/* 分类标题 */}
                    <button
                      onClick={() => toggleCategory(category)}
                      className="w-full flex items-center gap-1.5 px-3 py-2 text-left hover:bg-gray-50 transition-colors border-b border-gray-100"
                    >
                      {isExpanded ? (
                        <FolderOpen className="w-4 h-4 text-gray-600 flex-shrink-0" />
                      ) : (
                        <Folder className="w-4 h-4 text-gray-600 flex-shrink-0" />
                      )}
                      <span className="text-xs font-medium text-gray-900 flex-1">
                        {categoryName}
                      </span>
                      {isExpanded ? (
                        <ChevronDown className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                      )}
                    </button>

                    {/* 分类下的模板列表 */}
                    {isExpanded && (
                      <div>
                        {categoryTemplates.map((template) => (
                          <button
                            key={template.id}
                            onClick={() => handleTemplateClick(template)}
                            className={cn(
                              'w-full pl-8 pr-3 py-2 text-left transition-colors',
                              'border-b border-gray-50 last:border-b-0',
                              selectedTemplate?.id === template.id
                                ? 'bg-blue-50 text-blue-700'
                                : 'hover:bg-gray-50 text-gray-700'
                            )}
                          >
                            <h3 className="text-xs truncate">
                              {template.title}
                            </h3>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>

        {/* 底部操作区 */}
        <div className="px-2 py-2 border-t border-gray-200 space-y-1.5">
          <button
            onClick={async () => {
              try {
                const result = await novelApi.fillOutlineFromL1()
                if (result.success) {
                  alert(`✅ ${result.message}`)
                  // 可以刷新大纲显示
                  if (editor) {
                    const outlineData = await novelApi.getOutline()
                    if (outlineData.exists) {
                      editor.commands.setContent(`# 大纲已填充\n\n实体: ${result.stats.entities}\n关系: ${result.stats.relations}\n活跃伏笔: ${result.stats.active_hooks}`)
                    }
                  }
                }
              } catch (err: any) {
                alert(`❌ 填充失败: ${err.response?.data?.detail || err.message}`)
              }
            }}
            className="w-full px-2 py-1.5 text-xs text-white bg-blue-500 hover:bg-blue-600 rounded transition-colors"
          >
            从L1填充大纲
          </button>
          <button
            onClick={loadTemplates}
            className="w-full px-2 py-1.5 text-xs text-gray-700 bg-gray-50 hover:bg-gray-100 rounded transition-colors"
          >
            刷新模板
          </button>
        </div>
      </div>
    </div>
  )
}
