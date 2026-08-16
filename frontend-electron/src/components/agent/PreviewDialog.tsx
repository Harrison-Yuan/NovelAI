import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Badge } from '@/components/ui/badge'
import { useOperationHistoryStore } from '@/stores/operation-history.store'
import { BookOpen, FileText, Plus, Minus, Edit, Bot } from 'lucide-react'

// 卷和章节预览
interface VolumeChapterPreview {
  volumes: Array<{
    title: string
    chapters: Array<{
      title: string
      content?: string
    }>
  }>
}

// 内容更新预览
interface ContentUpdatePreview {
  chapter_id: number
  chapter_title: string
  old_content: string
  new_content: string
  mode: 'replace' | 'append'
}

export function PreviewDialog() {
  const { previewDialog, confirmPreview, rejectPreview } = useOperationHistoryStore()
  const { isOpen, operation } = previewDialog

  if (!operation) return null

  const renderPreviewContent = () => {
    switch (operation.type) {
      case 'create_volumes_and_chapters':
        return <VolumeChapterPreviewContent data={operation.previewData} />
      
      case 'create_volume':
        return <SingleVolumePreviewContent data={operation.previewData} />
      
      case 'create_chapter':
        return <SingleChapterPreviewContent data={operation.previewData} />
      
      case 'update_chapter_content':
        return <ContentUpdatePreviewContent data={operation.previewData} />
      
      default:
        return <DefaultPreviewContent data={operation.previewData} />
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && rejectPreview()}>
      <DialogContent className="max-w-3xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Bot className="h-6 w-6 text-brand" />
            <span>Agent 建议的操作</span>
            <Badge variant="outline">{getOperationLabel(operation.type)}</Badge>
          </DialogTitle>
        </DialogHeader>

        <ScrollArea className="max-h-[60vh] pr-4">
          <div className="space-y-4">
            {/* 操作描述 */}
            <div className="bg-brand/10 dark:bg-brand/10 p-4 rounded-lg">
              <p className="text-[13px] text-brand dark:text-brand-300">
                {operation.description}
              </p>
            </div>

            {/* 预览内容 */}
            {renderPreviewContent()}
          </div>
        </ScrollArea>

        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={rejectPreview}>
            拒绝
          </Button>
          <Button onClick={confirmPreview}>
            确认并应用
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// 批量创建卷和章节预览
function VolumeChapterPreviewContent({ data }: { data: VolumeChapterPreview }) {
  const totalChapters = data.volumes.reduce((sum, vol) => sum + vol.chapters.length, 0)

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4 text-[13px] text-ink-secondary dark:text-ink-tertiary">
        <span className="flex items-center gap-1">
          <BookOpen className="h-4 w-4" />
          {data.volumes.length} 个卷
        </span>
        <span className="flex items-center gap-1">
          <FileText className="h-4 w-4" />
          {totalChapters} 个章节
        </span>
      </div>

      <div className="space-y-4">
        {data.volumes.map((volume, volIdx) => (
          <div key={volIdx} className="border rounded-lg p-4 space-y-3">
            <div className="flex items-center gap-2">
              <BookOpen className="w-5 h-5 text-brand" />
              <h3 className="font-semibold text-lg">{volume.title}</h3>
              <Badge variant="secondary">{volume.chapters.length} 章</Badge>
            </div>

            <div className="pl-7 space-y-2">
              {volume.chapters.map((chapter, chIdx) => (
                <div key={chIdx} className="flex items-start gap-2 text-[13px]">
                  <FileText className="w-4 h-4 text-ink-tertiary mt-0.5" />
                  <div className="flex-1">
                    <div className="font-medium">{chapter.title}</div>
                    {chapter.content && (
                      <div className="text-ink-secondary text-xs mt-1 line-clamp-2">
                        {chapter.content}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// 单个卷预览
function SingleVolumePreviewContent({ data }: { data: any }) {
  return (
    <div className="border rounded-lg p-4">
      <div className="flex items-center gap-2">
        <Plus className="w-5 h-5 text-success" />
        <BookOpen className="w-5 h-5 text-brand" />
        <span className="font-semibold text-lg">{data.title}</span>
      </div>
    </div>
  )
}

// 单个章节预览
function SingleChapterPreviewContent({ data }: { data: any }) {
  return (
    <div className="border rounded-lg p-4 space-y-3">
      <div className="flex items-center gap-2">
        <Plus className="w-5 h-5 text-success" />
        <FileText className="w-5 h-5 text-ink-secondary" />
        <span className="font-semibold">{data.title}</span>
      </div>
      
      {data.volume_title && (
        <div className="text-[13px] text-ink-secondary">
          所属卷：{data.volume_title}
        </div>
      )}

      {data.content && (
        <div className="bg-surface-2 dark:bg-surface-2 p-3 rounded text-[13px]">
          <div className="text-ink-secondary mb-1">初始内容：</div>
          <div className="line-clamp-3">{data.content}</div>
        </div>
      )}
    </div>
  )
}

// 内容更新预览
function ContentUpdatePreviewContent({ data }: { data: ContentUpdatePreview }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Edit className="w-5 h-5 text-warning" />
        <span className="font-semibold">{data.chapter_title}</span>
        <Badge variant={data.mode === 'replace' ? 'destructive' : 'default'}>
          {data.mode === 'replace' ? '替换' : '追加'}
        </Badge>
      </div>

      {/* Diff 预览 */}
      <div className="grid grid-cols-2 gap-4">
        {/* 旧内容 */}
        {data.mode === 'replace' && data.old_content && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-[13px] text-error">
              <Minus className="w-4 h-4" />
              <span>原内容</span>
            </div>
            <div className="bg-error/10 dark:bg-error/10 p-3 rounded text-[13px] max-h-60 overflow-y-auto">
              <pre className="whitespace-pre-wrap font-mono text-xs">
                {data.old_content}
              </pre>
            </div>
          </div>
        )}

        {/* 新内容 */}
        <div className={`space-y-2 ${data.mode === 'replace' ? '' : 'col-span-2'}`}>
          <div className="flex items-center gap-2 text-[13px] text-success">
            <Plus className="w-4 h-4" />
            <span>{data.mode === 'replace' ? '新内容' : '追加内容'}</span>
          </div>
          <div className="bg-success/10 dark:bg-success/10 p-3 rounded text-[13px] max-h-60 overflow-y-auto">
            <pre className="whitespace-pre-wrap font-mono text-xs">
              {data.new_content}
            </pre>
          </div>
        </div>
      </div>

      {/* 字数统计 */}
      <div className="flex items-center gap-4 text-[13px] text-ink-secondary">
        {data.mode === 'replace' && (
          <>
            <span>原字数: {data.old_content?.length || 0}</span>
            <span>→</span>
          </>
        )}
        <span>新字数: {data.new_content?.length || 0}</span>
      </div>
    </div>
  )
}

// 默认预览
function DefaultPreviewContent({ data }: { data: any }) {
  return (
    <div className="bg-surface-2 dark:bg-surface-2 p-4 rounded">
      <pre className="text-[13px] whitespace-pre-wrap">
        {JSON.stringify(data, null, 2)}
      </pre>
    </div>
  )
}

// 获取操作标签
function getOperationLabel(type: string): string {
  const labels: Record<string, string> = {
    create_volume: '创建卷',
    create_chapter: '创建章节',
    create_volumes_and_chapters: '批量创建',
    update_chapter_content: '更新内容',
    delete_volume: '删除卷',
    delete_chapter: '删除章节',
    rename_volume: '重命名卷',
    rename_chapter: '重命名章节'
  }
  return labels[type] || type
}
