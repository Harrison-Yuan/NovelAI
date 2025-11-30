import { X, Edit3, BookOpen } from 'lucide-react'
import { useNovelStore } from '@/stores/novel.store'

interface PageTab {
  id: string
  title: string
  type: 'home' | 'editor'
  workId?: string
}

export function EditorTabs() {
  const { currentNovel, setCurrentNovel } = useNovelStore()

  // 打开的标签页
  const tabs: PageTab[] = [
    { id: 'home', title: '作家助手', type: 'home' },
    ...(currentNovel ? [{
      id: `work-${currentNovel.id}`,
      title: (currentNovel as any).title || (currentNovel as any).name || currentNovel.id,
      type: 'editor' as const,
      workId: currentNovel.id,
    }] : []),
  ]

  const activeTabId = currentNovel ? `work-${currentNovel.id}` : 'home'

  const handleTabClick = (tab: PageTab) => {
    if (tab.type === 'home') {
      // 返回首页
      setCurrentNovel(null)
    }
    // 如果是编辑器标签，已经是当前作品，不需要操作
  }

  const handleCloseTab = (tab: PageTab, e: React.MouseEvent) => {
    e.stopPropagation()
    if (tab.type === 'editor') {
      // 关闭编辑器，返回首页
      setCurrentNovel(null)
    }
  }

  return (
    <div className="flex items-center h-10 bg-[#e5e5e5] border-b border-gray-300 px-2 gap-1">
      {tabs.map((tab) => {
        const isActive = activeTabId === tab.id

        return (
          <div
            key={tab.id}
            onClick={() => handleTabClick(tab)}
            className={`
              flex items-center gap-2 px-3 h-7 rounded-md cursor-pointer
              transition-colors duration-150
              ${isActive 
                ? 'bg-white text-gray-900 shadow-sm' 
                : 'bg-transparent text-gray-600 hover:bg-gray-200'
              }
            `}
          >
            {/* 图标 */}
            {tab.type === 'home' ? (
              <Edit3 className="w-3.5 h-3.5 text-gray-500" />
            ) : (
              <BookOpen className="w-3.5 h-3.5 text-blue-500" />
            )}

            {/* 标题 */}
            <span className="text-sm font-medium max-w-[150px] truncate">
              {tab.title}
            </span>

            {/* 关闭按钮 */}
            {tab.type === 'editor' && (
              <button
                onClick={(e) => handleCloseTab(tab, e)}
                className="ml-1 p-0.5 hover:bg-gray-300 rounded transition-colors"
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
        )
      })}
    </div>
  )
}
