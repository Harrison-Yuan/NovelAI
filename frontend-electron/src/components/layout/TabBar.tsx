import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { X, List, BookOpen, Plus } from 'lucide-react'
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog'
import { UserMenu } from '@/components/layout/UserMenu'

interface Tab {
  id: string
  title: string
  type: 'list' | 'work'
  workId?: string
}

export function TabBar() {
  const { openedNovels, currentNovel, currentView, setCurrentView, setCurrentNovel, closeNovel, loadVolumesAndChapters } = useNovelStore()
  const [createDialogOpen, setCreateDialogOpen] = useState(false)

  // 构建标签页列表
  const tabs: Tab[] = [
    { id: 'list', title: '作品列表', type: 'list' },
  ]

  // 添加所有打开的作品标签
  openedNovels.forEach(novel => {
    tabs.push({
      id: novel.id,
      title: novel.title,
      type: 'work',
      workId: novel.id,
    })
  })

  // 当前激活的标签
  const activeTabId = currentView === 'list' ? 'list' : currentNovel?.id || 'list'

  const handleTabClick = async (tab: Tab) => {
    if (tab.type === 'list') {
      // 切换到作品列表页
      setCurrentView('list')
      setCurrentNovel(null)
    } else if (tab.workId) {
      // 切换到对应的作品编辑页
      const novel = openedNovels.find(n => n.id === tab.workId)
      if (novel) {
        setCurrentNovel(novel)
        // 重新加载卷和章节数据，确保数据是最新的
        await loadVolumesAndChapters(novel.id)
      }
    }
  }

  const handleCloseTab = (tab: Tab, e: React.MouseEvent) => {
    e.stopPropagation()
    if (tab.type === 'work' && tab.workId) {
      // 关闭作品标签
      closeNovel(tab.workId)
    }
  }

  return (
    <>
      <div 
        className="h-10 bg-[#e5e5e5] border-b border-gray-300 flex items-center justify-between px-2 gap-1"
        style={{ 
          WebkitAppRegion: 'drag',
          paddingLeft: '70px' // 为红绿灯按钮留出空间
        } as any}
      >
        {/* 左侧：标签页 */}
        <div className="flex items-center gap-1">
          {tabs.map((tab) => {
            const isActive = activeTabId === tab.id

            return (
              <div
                key={tab.id}
                onClick={() => handleTabClick(tab)}
                className={`
                  flex items-center gap-1.5 px-3 h-7 rounded-md cursor-pointer
                  transition-all duration-150
                  ${isActive 
                    ? 'bg-white text-gray-900 shadow-sm' 
                    : 'bg-transparent text-gray-600 hover:bg-gray-200'
                  }
                `}
                style={{ WebkitAppRegion: 'no-drag' } as any}
              >
                {/* 图标 */}
                {tab.type === 'list' ? (
                  <List className="w-3.5 h-3.5" />
                ) : (
                  <BookOpen className="w-3.5 h-3.5 text-blue-500" />
                )}

                {/* 标题 */}
                <span className="text-xs font-medium max-w-[120px] truncate">
                  {tab.title}
                </span>

                {/* 关闭按钮 - 只有作品标签可以关闭 */}
                {tab.type === 'work' && (
                  <button
                    onClick={(e) => handleCloseTab(tab, e)}
                    className="ml-1 p-0.5 hover:bg-gray-300 rounded transition-colors"
                    title="关闭"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
            )
          })}
        </div>

        {/* 右侧：新建作品按钮和用户菜单 */}
        <div className="flex items-center gap-2" style={{ WebkitAppRegion: 'no-drag' } as any}>
          {/* 新建作品按钮 - 只在列表页显示 */}
          {currentView === 'list' && (
            <button
              onClick={() => setCreateDialogOpen(true)}
              className="px-2 py-1 bg-blue-500 hover:bg-blue-600 text-white text-xs rounded flex items-center gap-1 transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              新增作品
            </button>
          )}
          
          {/* 用户菜单 */}
          <UserMenu />
        </div>
      </div>

      {/* 新增作品弹窗 */}
      <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
    </>
  )
}
