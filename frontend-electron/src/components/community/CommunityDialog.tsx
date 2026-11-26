/**
 * 圈子弹窗（创作者社区）
 *
 * 入口在标题栏、头像最左侧那枚图标（`components/layout/CommunityEntry.tsx`）。
 * 它不再是工具工作台的一页（`lib/toolPanel` 的去处表里已没有 `community`）：
 * 圈子是全局入口，不依附某一本书 —— 没打开作品也该能看。
 *
 * 打开即挂载、关闭即卸载（Radix 默认行为），所以帖子列表只在每次打开时拉一次。
 */
import { MessagesSquare } from 'lucide-react'

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { CommunityPanel } from '@/components/community/CommunityPanel'

interface CommunityDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function CommunityDialog({ open, onOpenChange }: CommunityDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl gap-0 p-0 overflow-hidden">
        <DialogHeader className="px-4 py-3 pr-12 border-b border-line-1">
          <DialogTitle className="flex items-center gap-2 text-sm font-semibold">
            <MessagesSquare className="w-4 h-4 text-brand-500" />
            圈子
          </DialogTitle>
          <DialogDescription className="text-[11px] text-ink-tertiary">
            创作者交流 / 反馈 / 建议 —— 发布的内容保存在云端
          </DialogDescription>
        </DialogHeader>

        {/* 固定高度：列表自己滚动，弹窗不随帖子条数长高 */}
        <div className="h-[min(72vh,640px)]">
          <CommunityPanel />
        </div>
      </DialogContent>
    </Dialog>
  )
}
