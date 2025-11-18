/**
 * 大纲模板详情页
 */

import { useNovelStore } from '@/stores/novel.store'
import { outlineTemplates } from '@/data/outlineTemplates'
import { MarkmapView } from '@/components/outline/MarkmapView'
import { Button } from '@/components/ui/button'
import { 
  ArrowLeft, 
  Download, 
  Share2,
  TrendingUp,
  FileText,
  Sparkles
} from 'lucide-react'

export function OutlineDetail() {
  const { currentTemplateId, setCurrentView, importedTemplates } = useNovelStore()

  // 合并本地模板和导入的模板
  const allTemplates = [...outlineTemplates, ...importedTemplates]

  // 查找当前模板
  const template = allTemplates.find(t => t.id === currentTemplateId)

  if (!template) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <FileText className="w-16 h-16 mx-auto text-muted-foreground/30 mb-4" />
          <p className="text-muted-foreground">模板不存在</p>
          <Button
            variant="outline"
            className="mt-4"
            onClick={() => setCurrentView('outline-templates')}
          >
            <ArrowLeft className="w-4 h-4 mr-2" />
            返回列表
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col bg-background">
      {/* 头部 */}
      <div className="flex-none border-b bg-card">
        <div className="px-6 py-4">
          <div className="flex items-center justify-between">
            {/* 左侧：返回按钮和标题 */}
            <div className="flex items-center gap-4">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setCurrentView('outline-templates')}
              >
                <ArrowLeft className="w-4 h-4 mr-2" />
                返回
              </Button>

              <div className="border-l h-8" />

              <div>
                <h1 className="text-xl font-bold flex items-center gap-2">
                  <Sparkles className="w-5 h-5 text-primary" />
                  {template.name}
                </h1>
                <p className="text-sm text-muted-foreground mt-1">
                  {template.description}
                </p>
              </div>
            </div>

            {/* 右侧：操作按钮 */}
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-4 text-sm text-muted-foreground mr-4">
                <div className="flex items-center gap-1">
                  <TrendingUp className="w-4 h-4" />
                  <span>{template.usageCount?.toLocaleString()} 次使用</span>
                </div>
                <div className="flex items-center gap-1">
                  <FileText className="w-4 h-4" />
                  <span>{template.author}</span>
                </div>
              </div>

              <Button variant="outline" size="sm">
                <Share2 className="w-4 h-4 mr-2" />
                分享
              </Button>
              <Button size="sm">
                <Download className="w-4 h-4 mr-2" />
                使用模板
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* 思维导图内容区 */}
      <div className="flex-1 overflow-hidden">
        <MarkmapView rootNode={template.mindMap} />
      </div>
    </div>
  )
}
