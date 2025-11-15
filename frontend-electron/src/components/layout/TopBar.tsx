import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog'
import { UserMenu } from '@/components/layout/UserMenu'
import { Plus } from 'lucide-react'

export function TopBar() {
  const { currentNovel } = useNovelStore()
  const [createDialogOpen, setCreateDialogOpen] = useState(false)

  return (
    <>
      {/* 工具栏 */}
      <div className="h-11 bg-white border-b border-gray-200 flex items-center justify-between px-4 flex-shrink-0">
        {/* 左侧：新建按钮 */}
        <div className="flex items-center gap-3">
          {/* 新建作品按钮 */}
          {!currentNovel && (
            <button
              onClick={() => setCreateDialogOpen(true)}
              className="px-3 py-1.5 bg-blue-500 hover:bg-blue-600 text-white text-sm rounded flex items-center gap-1.5 transition-colors"
            >
              <Plus className="w-4 h-4" />
              新增作品
            </button>
          )}
        </div>

        {/* 右侧：用户信息 */}
        <div className="flex items-center gap-2">
          <UserMenu />
        </div>
      </div>

      {/* 新增作品弹窗 */}
      <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
    </>
  )
}
