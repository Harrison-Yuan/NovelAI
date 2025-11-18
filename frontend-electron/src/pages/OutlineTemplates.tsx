/**
 * 大纲模板列表页
 */

import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { outlineTemplates, outlineCategories } from '@/data/outlineTemplates'
import { OutlineTemplate } from '@/types/outline.types'
import { Button } from '@/components/ui/button'
import { ImportTemplateDialog } from '@/components/dialogs/ImportTemplateDialog'
import { 
  Search, 
  TrendingUp, 
  FileText,
  ChevronRight,
  Sparkles,
  Download,
  Trash2
} from 'lucide-react'
import { cn } from '@/lib/utils'

export function OutlineTemplates() {
  const { setCurrentView, importedTemplates, addImportedTemplate, deleteTemplate, deletedTemplateIds } = useNovelStore()
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [importDialogOpen, setImportDialogOpen] = useState(false)
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null)

  // 合并本地模板和导入的模板，过滤掉已删除的模板
  const allTemplates = [...outlineTemplates, ...importedTemplates].filter(
    template => !deletedTemplateIds.includes(template.id)
  )

  // 动态计算分类数量
  const categoryCounts = allTemplates.reduce((acc, template) => {
    acc[template.category] = (acc[template.category] || 0) + 1
    return acc
  }, {} as Record<string, number>)

  // 更新分类列表的数量
  const categoriesWithCount = outlineCategories.map(cat => ({
    ...cat,
    count: cat.id === 'all' ? allTemplates.length : (categoryCounts[cat.id] || 0)
  }))

  // 过滤模板
  const filteredTemplates = allTemplates.filter(template => {
    const matchCategory = selectedCategory === 'all' || template.category === selectedCategory
    const matchSearch = template.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
                       template.description.toLowerCase().includes(searchQuery.toLowerCase())
    return matchCategory && matchSearch
  })

  // 处理模板点击
  const handleTemplateClick = (template: OutlineTemplate) => {
    setCurrentView('outline-detail', template.id)
  }

  // 处理导入成功
  const handleImportSuccess = (template: OutlineTemplate) => {
    addImportedTemplate(template)
  }

  // 处理删除模板
  const handleDeleteTemplate = (templateId: string, e: React.MouseEvent) => {
    e.stopPropagation() // 阻止事件冒泡
    setDeleteConfirmId(templateId)
  }

  // 确认删除
  const confirmDelete = () => {
    if (deleteConfirmId) {
      deleteTemplate(deleteConfirmId)
      setDeleteConfirmId(null)
    }
  }

  return (
    <div className="h-full flex flex-col bg-background">
      {/* 头部 */}
      <div className="flex-none border-b bg-card">
        <div className="max-w-7xl mx-auto px-6 py-6">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-2xl font-bold flex items-center gap-2">
                <Sparkles className="w-6 h-6 text-primary" />
                大纲模板库
              </h1>
              <p className="text-sm text-muted-foreground mt-1">
                精选优质大纲模板，助你快速构建故事框架
              </p>
            </div>
            <Button
              onClick={() => setImportDialogOpen(true)}
              className="flex items-center gap-2"
            >
              <Download className="w-4 h-4" />
              导入模板
            </Button>
          </div>

          {/* 搜索栏 */}
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <input
              type="text"
              placeholder="搜索模板名称或描述..."
              value={searchQuery}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSearchQuery(e.target.value)}
              className="w-full pl-10 pr-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>
      </div>

      {/* 主内容区 */}
      <div className="flex-1 overflow-auto">
        <div className="max-w-7xl mx-auto px-6 py-6">
          {/* 分类标签 */}
          <div className="flex gap-2 mb-6 flex-wrap">
            {categoriesWithCount.map(category => (
              <Button
                key={category.id}
                variant={selectedCategory === category.id ? 'default' : 'outline'}
                size="sm"
                onClick={() => setSelectedCategory(category.id)}
                className="rounded-full"
              >
                {category.name}
                {category.count !== undefined && (
                  <span className="ml-1 text-xs opacity-70">
                    ({category.count})
                  </span>
                )}
              </Button>
            ))}
          </div>

          {/* 模板网格 */}
          {filteredTemplates.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredTemplates.map(template => (
                <div
                  key={template.id}
                  onClick={() => handleTemplateClick(template)}
                  className={cn(
                    "group relative bg-card border rounded-lg p-5 cursor-pointer",
                    "transition-all duration-200",
                    "hover:shadow-lg hover:border-primary/50 hover:-translate-y-1"
                  )}
                >
                  {/* 模板卡片内容 */}
                  <div className="flex flex-col h-full">
                    {/* 标题和图标 */}
                    <div className="flex items-start justify-between mb-3">
                      <div className="flex-1">
                        <h3 className="font-semibold text-lg mb-1 group-hover:text-primary transition-colors">
                          {template.name}
                        </h3>
                        <p className="text-sm text-muted-foreground line-clamp-2">
                          {template.description}
                        </p>
                      </div>
                      <ChevronRight className="w-5 h-5 text-muted-foreground group-hover:text-primary group-hover:translate-x-1 transition-all flex-none ml-2" />
                    </div>

                    {/* 底部信息 */}
                    <div className="mt-auto pt-4 border-t flex items-center justify-between text-xs text-muted-foreground">
                      <div className="flex items-center gap-4">
                        <div className="flex items-center gap-1">
                          <TrendingUp className="w-3.5 h-3.5" />
                          <span>{template.usageCount?.toLocaleString()} 次使用</span>
                        </div>
                        <div className="flex items-center gap-1">
                          <FileText className="w-3.5 h-3.5" />
                          <span>{template.author}</span>
                        </div>
                      </div>
                      {/* 删除按钮 */}
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={(e) => handleDeleteTemplate(template.id, e)}
                        className="h-7 w-7 p-0 hover:bg-destructive/10 hover:text-destructive"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </Button>
                    </div>
                  </div>

                  {/* 悬浮效果 */}
                  <div className="absolute inset-0 rounded-lg bg-primary/5 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none" />
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-20">
              <FileText className="w-16 h-16 mx-auto text-muted-foreground/30 mb-4" />
              <p className="text-muted-foreground">未找到相关模板</p>
              <p className="text-sm text-muted-foreground/70 mt-1">
                试试其他搜索词或分类
              </p>
            </div>
          )}
        </div>
      </div>

      {/* 导入对话框 */}
      <ImportTemplateDialog
        open={importDialogOpen}
        onOpenChange={setImportDialogOpen}
        onImportSuccess={handleImportSuccess}
      />

      {/* 删除确认对话框 */}
      {deleteConfirmId && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-card border rounded-lg p-6 max-w-md w-full mx-4">
            <h3 className="text-lg font-semibold mb-2">确认删除</h3>
            <p className="text-sm text-muted-foreground mb-6">
              确定要删除这个模板吗？此操作无法撤销。
            </p>
            <div className="flex justify-end gap-3">
              <Button
                variant="outline"
                onClick={() => setDeleteConfirmId(null)}
              >
                取消
              </Button>
              <Button
                variant="destructive"
                onClick={confirmDelete}
              >
                删除
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
