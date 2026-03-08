/**
 * 卷编辑器
 */

import { useState } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { X } from 'lucide-react'

interface VolumeEditorProps {
  volume: any
  projectPath: string
  onClose?: () => void
  onSave: () => void
}

export function VolumeEditor({
  volume,
  projectPath,
  onClose,
  onSave
}: VolumeEditorProps) {
  const [edited, setEdited] = useState(volume)
  const [saving, setSaving] = useState(false)

  const handleSave = async () => {
    try {
      setSaving(true)
      // TODO: 调用更新 API
      // await outlineApi.updateVolume(projectPath, volume.id, edited)
      onSave()
    } catch (error) {
      console.error('保存失败:', error)
      alert(`保存失败: ${error}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">编辑卷</h2>
          {onClose && (
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0" onClick={onClose}>
              <X className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* 标题 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">标题</label>
          <Input
            value={edited.title}
            onChange={(e) => setEdited({ ...edited, title: e.target.value })}
            className="text-sm"
          />
        </div>

        {/* 描述 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">描述</label>
          <Textarea
            value={edited.description || ''}
            onChange={(e) => setEdited({ ...edited, description: e.target.value })}
            rows={4}
            className="text-sm"
            placeholder="描述这一卷的主要内容..."
          />
        </div>

        {/* 排序 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">排序</label>
          <Input
            type="number"
            value={edited.order}
            onChange={(e) => setEdited({ ...edited, order: parseInt(e.target.value) || 0 })}
            className="text-sm"
          />
        </div>

        {/* 统计信息 */}
        <div className="p-3 bg-gray-50 rounded-lg">
          <div className="text-xs text-gray-600 space-y-1">
            <div>篇章数量: {edited.arcs?.length || 0}</div>
            <div>
              情节点数量: {edited.arcs?.reduce((sum: number, arc: any) => 
                sum + (arc.plot_points?.length || 0), 0) || 0}
            </div>
          </div>
        </div>
      </div>

      {/* 底部按钮 */}
      <div className="flex-none p-4 border-t border-gray-200">
        <div className="flex gap-2">
          <Button
            onClick={handleSave}
            disabled={saving}
            className="flex-1"
          >
            {saving ? '保存中...' : '保存'}
          </Button>
          {onClose && (
            <Button
              variant="outline"
              onClick={onClose}
              className="flex-1"
            >
              取消
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
