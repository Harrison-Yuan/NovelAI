/**
 * 大纲模板库
 *
 * 由编辑器右侧工具栏「模版」入口唤起的**覆盖浮层**（见 lib/rightPanel 的形态判据：
 * "挑一个就走"的查阅型，不与正文并读，所以不占版面）。
 * 点击模板在主区域打开大纲详情，并**顺手收起自己** —— 选完还留一块浮层盖在
 * 刚打开的大纲上只会挡路。
 */

import { useState, useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useRightPanelStore } from '@/stores/rightPanel.store'
import { OutlineTemplate } from '@/types/outline.types'
import { novelApi } from '@/api/novel.api'
import { ImportTemplateDialog } from '@/components/dialogs/ImportTemplateDialog'
import { Search, TrendingUp, FileText, Sparkles, Download, X } from 'lucide-react'
import { cn } from '@/lib/utils'

// 大纲分类
const outlineCategories = [
  { id: 'all', name: '全部' },
  { id: 'general', name: '总纲模板' },
  { id: 'detailed', name: '细纲模板' },
  { id: 'opening', name: '开头模板' },
]

export function OutlineTemplates() {
  const { setCurrentView } = useNovelStore()
  const closePanel = useRightPanelStore((s) => s.close)
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [importDialogOpen, setImportDialogOpen] = useState(false)
  const [templates, setTemplates] = useState<OutlineTemplate[]>([])
  const [loading, setLoading] = useState(true)

  // 从数据库加载模板
  useEffect(() => {
    loadTemplates()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const loadTemplates = async () => {
    try {
      setLoading(true)
      const data = await novelApi.getOutlineTemplates()
      setTemplates(data)
    } catch (error) {
      console.error('加载模板失败:', error)
    } finally {
      setLoading(false)
    }
  }

  const allTemplates = templates

  // 动态计算分类数量
  const categoryCounts = allTemplates.reduce(
    (acc, template) => {
      acc[template.category] = (acc[template.category] || 0) + 1
      return acc
    },
    {} as Record<string, number>
  )

  const categoriesWithCount = outlineCategories.map((cat) => ({
    ...cat,
    count: cat.id === 'all' ? allTemplates.length : categoryCounts[cat.id] || 0,
  }))

  // 过滤模板
  const filteredTemplates = allTemplates.filter((template) => {
    const matchCategory = selectedCategory === 'all' || template.category === selectedCategory
    const matchSearch =
      template.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      template.description.toLowerCase().includes(searchQuery.toLowerCase())
    return matchCategory && matchSearch
  })

  // 处理模板点击：主区域打开大纲详情，并收起这块浮层（挑完就走）
  const handleTemplateClick = (template: OutlineTemplate) => {
    setCurrentView('outline-detail', template.id)
    closePanel()
  }

  // 处理导入成功
  const handleImportSuccess = () => {
    loadTemplates()
  }

  return (
    <div className="h-full w-full flex flex-col bg-background">
      {/* 面板头部：标题 + 导入 */}
      <div className="flex-none flex items-center justify-between gap-2 px-4 py-3 border-b border-line-1">
        <div className="flex items-center gap-2 min-w-0">
          <Sparkles className="w-4 h-4 text-primary flex-shrink-0" />
          <h2 className="text-sm font-semibold truncate">大纲模板库</h2>
        </div>
        <div className="flex items-center gap-1 flex-shrink-0">
          <button
            onClick={() => setImportDialogOpen(true)}
            className="flex items-center gap-1 px-2 py-1 rounded-md text-xs text-brand-500 hover:bg-brand-300/10 transition-colors"
            title="导入模板"
          >
            <Download className="w-3.5 h-3.5" />
            导入
          </button>
          {/* 收起这一块浮层：翻遍整个浮层只有一个入口（右侧工具条）才算"关闭动作远"，
              而这轮改造要治的正是那个。驻留面板的 X 由 PanelShell 统一画，
              这里自持头部，就自己画一个（Esc 与再点工具栏图标同样能收）。 */}
          <button
            onClick={closePanel}
            className="flex items-center justify-center w-7 h-7 rounded-md text-ink-tertiary hover:text-ink-primary hover:bg-surface-3 transition-colors"
            title="收起浮层（Esc）"
          >
            <X className="w-4 h-4" />
            <span className="sr-only">收起浮层</span>
          </button>
        </div>
      </div>

      {/* 搜索栏 */}
      <div className="flex-none px-4 py-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <input
            type="text"
            placeholder="搜索模板名称或描述..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
          />
        </div>
      </div>

      {/* 分类标签 */}
      <div className="flex-none px-4 pb-2">
        <div className="flex gap-1.5 flex-wrap">
          {categoriesWithCount.map((category) => (
            <button
              key={category.id}
              onClick={() => setSelectedCategory(category.id)}
              className={cn(
                'px-2.5 py-1 rounded-full text-xs transition-colors',
                selectedCategory === category.id
                  ? 'bg-brand-500 text-white'
                  : 'bg-surface-2 text-ink-secondary hover:bg-surface-3'
              )}
            >
              {category.name}
              {category.count !== undefined && (
                <span
                  className={cn(
                    'ml-1 text-[11px]',
                    selectedCategory === category.id ? 'opacity-80' : 'opacity-60'
                  )}
                >
                  ({category.count})
                </span>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* 模板列表 */}
      <div className="flex-1 overflow-y-auto px-3 pb-3">
        {loading ? (
          <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-2 border-primary border-t-transparent" />
            <p className="mt-3 text-sm">加载模板中...</p>
          </div>
        ) : filteredTemplates.length > 0 ? (
          <div className="space-y-2">
            {filteredTemplates.map((template) => (
              <div
                key={template.id}
                onClick={() => handleTemplateClick(template)}
                className={cn(
                  'group relative bg-card border border-line-1 rounded-lg p-3.5 cursor-pointer',
                  'transition-all duration-200 hover:shadow-md hover:border-brand-300/60'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex-1 min-w-0">
                    <h3 className="font-medium text-sm mb-0.5 truncate group-hover:text-brand-500 transition-colors">
                      {template.name}
                    </h3>
                    <p className="text-xs text-muted-foreground line-clamp-2">
                      {template.description}
                    </p>
                  </div>
                </div>
                <div className="mt-2 pt-2 border-t border-line-1 flex items-center gap-4 text-[11px] text-muted-foreground">
                  <span className="flex items-center gap-1">
                    <TrendingUp className="w-3 h-3" />
                    {template.usageCount?.toLocaleString()} 次使用
                  </span>
                  <span className="flex items-center gap-1 min-w-0">
                    <FileText className="w-3 h-3" />
                    <span className="truncate">{template.author}</span>
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="flex flex-col items-center py-16 text-muted-foreground">
            <FileText className="w-12 h-12 text-muted-foreground/30 mb-3" />
            <p className="text-sm">未找到相关模板</p>
            <p className="text-xs text-muted-foreground/70 mt-1">试试其他搜索词或分类</p>
          </div>
        )}
      </div>

      {/* 导入对话框 */}
      <ImportTemplateDialog
        open={importDialogOpen}
        onOpenChange={setImportDialogOpen}
        onImportSuccess={handleImportSuccess}
      />
    </div>
  )
}
