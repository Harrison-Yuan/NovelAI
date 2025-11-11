import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import {
  FileText,
  Plus,
  ChevronRight,
  BookOpen,
  Settings,
  Menu,
} from 'lucide-react'

export function Sidebar() {
  const {
    currentNovel,
    currentChapter,
    setCurrentChapter,
    sidebarOpen,
    toggleSidebar,
  } = useNovelStore()

  if (!sidebarOpen) {
    return (
      <div className="w-12 border-r bg-background flex flex-col items-center py-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="展开侧边栏"
        >
          <Menu className="h-5 w-5" />
        </Button>
      </div>
    )
  }

  return (
    <div className="w-64 border-r bg-background flex flex-col">
      {/* 头部 */}
      <div className="flex items-center justify-between p-4 border-b">
        <div className="flex items-center gap-2">
          <BookOpen className="h-5 w-5" />
          <span className="font-semibold truncate">
            {currentNovel?.title || '未选择作品'}
          </span>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="收起侧边栏"
        >
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>

      {/* 章节列表 */}
      <div className="flex-1 overflow-auto p-2">
        <div className="flex items-center justify-between mb-2 px-2">
          <span className="text-sm font-medium text-muted-foreground">章节</span>
          <Button variant="ghost" size="icon" className="h-6 w-6" title="新建章节">
            <Plus className="h-4 w-4" />
          </Button>
        </div>

        {currentNovel?.chapters.length === 0 ? (
          <div className="text-center py-8 text-sm text-muted-foreground">
            暂无章节
          </div>
        ) : (
          <div className="space-y-1">
            {currentNovel?.chapters.map((chapter) => (
              <button
                key={chapter.id}
                onClick={() => setCurrentChapter(chapter)}
                className={cn(
                  'w-full flex items-start gap-2 p-2 rounded-md text-left transition-colors',
                  'hover:bg-accent',
                  currentChapter?.id === chapter.id &&
                    'bg-accent text-accent-foreground font-medium'
                )}
              >
                <FileText className="h-4 w-4 mt-0.5 flex-shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="truncate text-sm">{chapter.title}</div>
                  <div className="text-xs text-muted-foreground">
                    {chapter.wordCount.toLocaleString()} 字
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 底部 */}
      <div className="border-t p-2">
        <Button variant="ghost" className="w-full justify-start gap-2">
          <Settings className="h-4 w-4" />
          设置
        </Button>
      </div>
    </div>
  )
}

