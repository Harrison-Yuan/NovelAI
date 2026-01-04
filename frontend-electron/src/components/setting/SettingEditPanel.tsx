/**
 * 设定详情编辑面板
 */

import { useState, useEffect, useRef } from 'react'
import { X, BookOpen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { ScrollArea } from '@/components/ui/scroll-area'

export interface Setting {
  id: string
  name: string
  categoryId: string
  parentName?: string | null
  content?: string
  source_chapters?: number[]
  importance?: number
}

interface SettingEditPanelProps {
  setting: Setting
  onClose: () => void
  onFieldChange: (settingId: string, field: string, value: string) => void
}

export function SettingEditPanel({
  setting,
  onClose,
  onFieldChange
}: SettingEditPanelProps) {
  const [editedSetting, setEditedSetting] = useState<Setting>(setting)
  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的 setting 变化时更新本地状态
  useEffect(() => {
    setEditedSetting(setting)
  }, [setting])

  // 处理字段变化（带防抖）
  const handleFieldChange = (field: keyof Setting, value: string) => {
    // 更新本地状态
    setEditedSetting(prev => ({ ...prev, [field]: value }))

    // 清除之前的定时器
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
    }

    // 设置新的定时器（500ms 后自动保存）
    debounceTimers.current[field] = setTimeout(() => {
      onFieldChange(setting.id, field, value)
    }, 500)
  }

  // 组件卸载时清除所有定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer))
    }
  }, [])

  // 格式化章节列表
  const formatChapters = (chapters: number[] | undefined) => {
    if (!chapters || chapters.length === 0) return '暂无'
    // 只显示前10个，如果超过10个显示"等x章"
    const display = chapters.slice(0, 10).join(', ')
    if (chapters.length > 10) {
      return `${display} 等${chapters.length}章`
    }
    return display
  }

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-gray-900">设定详情</h2>
          <Button
            size="sm"
            variant="ghost"
            className="h-8 w-8 p-0"
            onClick={onClose}
          >
            <X className="w-4 h-4" />
          </Button>
        </div>
      </div>

      {/* 内容区域 */}
      <ScrollArea className="flex-1">
        <div className="p-4 space-y-4">
          {/* 设定名称 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              设定名称
            </label>
            <Input
              value={editedSetting.name}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => handleFieldChange('name', e.target.value)}
              placeholder="输入设定名称..."
            />
          </div>

          {/* 设定内容 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              设定内容
            </label>
            <Textarea
              value={editedSetting.content || ''}
              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => handleFieldChange('content', e.target.value)}
              placeholder="输入设定内容..."
              rows={8}
              className="font-mono text-sm"
            />
          </div>

          {/* 父级设定 */}
          {editedSetting.parentName && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                所属分类
              </label>
              <div className="text-sm text-blue-600 bg-blue-50 rounded-md p-2">
                {editedSetting.parentName}
              </div>
            </div>
          )}

          {/* 出现章节 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              <BookOpen className="w-3.5 h-3.5 inline-block mr-1" />
              出现章节
            </label>
            <div className="text-sm text-gray-600 bg-gray-50 rounded-md p-2">
              第 {formatChapters(editedSetting.source_chapters)} 章
            </div>
          </div>

          {/* 重要性 */}
          {editedSetting.importance && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                重要性
              </label>
              <div className="text-sm text-gray-600">
                {editedSetting.importance}/10
              </div>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* 底部提示 */}
      <div className="flex-none p-3 border-t border-gray-200 bg-gray-50">
        <p className="text-xs text-gray-500 text-center">
          💡 修改会自动保存
        </p>
      </div>
    </div>
  )
}
