/**
 * 查找替换对话框
 */

import { useState } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Search } from 'lucide-react'

interface FindReplaceDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onFind: (searchText: string) => void
  onReplace: (searchText: string, replaceText: string, replaceAll: boolean) => void
}

export function FindReplaceDialog({
  open,
  onOpenChange,
  onFind,
  onReplace,
}: FindReplaceDialogProps) {
  const [searchText, setSearchText] = useState('')
  const [replaceText, setReplaceText] = useState('')

  const handleFind = () => {
    if (searchText.trim()) {
      onFind(searchText)
    }
  }

  const handleReplace = () => {
    if (searchText.trim()) {
      onReplace(searchText, replaceText, false)
    }
  }

  const handleReplaceAll = () => {
    if (searchText.trim()) {
      onReplace(searchText, replaceText, true)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle>查找替换</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-4">
          {/* 查找输入框 */}
          <div className="space-y-2">
            <label className="text-[13px] font-medium">查找</label>
            <div className="relative">
              <input
                type="text"
                placeholder="输入要查找的内容"
                value={searchText}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSearchText(e.target.value)}
                onKeyDown={(e: React.KeyboardEvent<HTMLInputElement>) => {
                  // IME 组合态按 Enter 是上屏候选词，不触发查找
                  if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                    handleFind()
                  }
                }}
                className="w-full px-3 py-2 pr-10 border rounded-lg focus:outline-none focus:ring-2 focus:ring-brand/40"
              />
              <Button
                variant="ghost"
                size="sm"
                onClick={handleFind}
                className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 p-0"
              >
                <Search className="h-4 w-4" />
              </Button>
            </div>
            <p className="text-xs text-ink-secondary">
              搜索全部{' '}
              <span className="text-brand cursor-pointer hover:underline">搜索全部</span>
            </p>
          </div>

          {/* 替换输入框 */}
          <div className="space-y-2">
            <label className="text-[13px] font-medium">替换</label>
            <input
              type="text"
              placeholder="输入替换词"
              value={replaceText}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => setReplaceText(e.target.value)}
              onKeyDown={(e: React.KeyboardEvent<HTMLInputElement>) => {
                // IME 组合态按 Enter 是上屏候选词，不触发替换
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                  handleReplace()
                }
              }}
              className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-brand/40"
            />
          </div>

          {/* 操作按钮 */}
          <div className="flex items-center justify-end gap-2 pt-2">
            <Button
              variant="outline"
              onClick={handleReplace}
              disabled={!searchText.trim()}
              className="gap-2"
            >
              替换
            </Button>
            <Button
              variant="outline"
              onClick={handleReplaceAll}
              disabled={!searchText.trim()}
              className="gap-2"
            >
              本章替换
            </Button>
            <Button onClick={handleReplaceAll} disabled={!searchText.trim()} className="gap-2">
              全书替换
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
