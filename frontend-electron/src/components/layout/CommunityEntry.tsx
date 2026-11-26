/**
 * 标题栏的圈子入口 —— 头像最左侧的一枚图标，点开是弹窗。
 *
 * 与 `TitleTools` 同口径（`h-7 w-7` / `w-4 h-4` / `hover:bg-surface-3`），
 * 但不跟随作品与视图置灰：圈子是全局入口，没打开作品也能看。
 *
 * 未登录时**不打开**圈子，只提示去登录（账号是圈子这部分的前提），
 * 提示落成一条 toast，不再多弹一层窗口。
 */
import { useState } from 'react'
import { MessagesSquare } from 'lucide-react'

import { CommunityDialog } from '@/components/community/CommunityDialog'
import { useAuthStore } from '@/stores/auth.store'
import { toast } from '@/stores/toast.store'

export function CommunityEntry() {
  const token = useAuthStore((s) => s.token)
  const [open, setOpen] = useState(false)

  const handleClick = () => {
    if (!token) {
      toast.info('登录后才能进入圈子，请点右上角头像登录')
      return
    }
    setOpen(true)
  }

  return (
    <>
      <button
        onClick={handleClick}
        className="flex h-7 w-7 items-center justify-center rounded-md transition-colors text-ink-secondary hover:bg-surface-3 hover:text-ink-primary"
        title={token ? '圈子' : '登录后查看圈子'}
        aria-label="圈子"
        aria-haspopup="dialog"
      >
        <MessagesSquare className="w-4 h-4" />
      </button>
      {/* 登出后 token 变空，已开着的圈子也跟着收起 —— 没账号就不该继续看 */}
      <CommunityDialog open={open && !!token} onOpenChange={setOpen} />
    </>
  )
}
