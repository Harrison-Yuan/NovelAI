import { useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { FindReplaceDialog } from '@/components/dialogs/FindReplaceDialog'
import { QuickNameDialog } from '@/components/dialogs/QuickNameDialog'
import { Search, Sparkles, TextSelect } from 'lucide-react'
import { useEditorStore } from '@/stores/editor.store'
import { apiClient } from '@/api/client'
import { toast } from '@/stores/toast.store'

export function EditorToolbar() {
  const { currentNovel, currentChapter, updateChapterContent } = useNovelStore()
  const { editor } = useEditorStore()
  const [findReplaceOpen, setFindReplaceOpen] = useState(false)
  const [quickNameOpen, setQuickNameOpen] = useState(false)
  const [repairing, setRepairing] = useState(false)

  // 查找文本
  const handleFind = (searchText: string) => {
    if (!editor) return
    // TODO: 实现查找功能
    console.log('查找:', searchText)
  }

  // 替换文本
  const handleReplace = (searchText: string, replaceText: string, replaceAll: boolean) => {
    if (!editor) return
    const content = editor.getHTML()
    let newContent = content
    
    if (replaceAll) {
      // 全部替换 - 使用全局正则
      const regex = new RegExp(searchText.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g')
      newContent = content.replace(regex, replaceText)
    } else {
      // 替换第一个
      newContent = content.replace(searchText, replaceText)
    }
    
    editor.commands.setContent(newContent)
    if (currentChapter) {
      updateChapterContent(currentChapter.id, newContent)
    }
  }

  // 选择名字
  const handleSelectName = (name: string) => {
    if (!editor) return
    editor.chain().focus().insertContent(name).run()
    setQuickNameOpen(false)
  }

  // 一键修复所有章节段落格式
  const handleRepairParagraphs = async () => {
    if (repairing) return
    setRepairing(true)
    try {
      const res = await apiClient.post('/api/project/repair-paragraphs')
      const { fixed, skipped, errors } = res.data
      const total = fixed + skipped + errors
      if (fixed > 0) {
        toast.success(`修复完成：${total}章中修复了${fixed}章${errors ? `，${errors}章失败` : ''}`, 5000)
      } else {
        toast.info('所有章节段落格式已正确，无需修复')
      }
    } catch (e: any) {
      const msg = e?.backendMessage || e?.message || '修复失败'
      toast.error(msg)
    } finally {
      setRepairing(false)
    }
  }

  return (
    <>
      {/* 工具栏 */}
      <div className="h-11 bg-white border-b border-gray-200 flex items-center justify-end px-4 flex-shrink-0">
        {/* 右侧：工具按钮 */}
        <div className="flex items-center gap-2">
          {/* 编辑工具按钮 - 只在有当前作品时显示 */}
          {currentNovel && (
            <>
              <button
                onClick={() => setFindReplaceOpen(true)}
                className="px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded flex items-center gap-1.5 transition-colors"
              >
                <Search className="w-4 h-4" />
                查找替换
              </button>
              <button
                onClick={() => setQuickNameOpen(true)}
                className="px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded flex items-center gap-1.5 transition-colors"
              >
                <Sparkles className="w-4 h-4" />
                取名
              </button>
              <button
                onClick={handleRepairParagraphs}
                disabled={repairing}
                className="px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded flex items-center gap-1.5 transition-colors disabled:opacity-50"
              >
                <TextSelect className="w-4 h-4" />
                {repairing ? '修复中...' : '修复段落'}
              </button>
            </>
          )}
        </div>
      </div>

      {/* 查找替换对话框 */}
      <FindReplaceDialog
        open={findReplaceOpen}
        onOpenChange={setFindReplaceOpen}
        onFind={handleFind}
        onReplace={handleReplace}
      />

      {/* 快速取名对话框 */}
      <QuickNameDialog
        open={quickNameOpen}
        onOpenChange={setQuickNameOpen}
        onSelectName={handleSelectName}
      />
    </>
  )
}
