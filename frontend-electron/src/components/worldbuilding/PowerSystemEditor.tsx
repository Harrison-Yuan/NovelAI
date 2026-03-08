/**
 * 力量体系编辑器
 */

import { useState, useCallback, useRef, useEffect } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { X, Plus, Trash2 } from 'lucide-react'

interface PowerSystemEditorProps {
  powerSystem: any
  projectPath: string
  onClose?: () => void
  onSave: (powerSystem: any) => void
}

export function PowerSystemEditor({
  powerSystem,
  projectPath,
  onClose,
  onSave
}: PowerSystemEditorProps) {
  const [edited, setEdited] = useState(powerSystem)
  const [newLevel, setNewLevel] = useState({ name: '', description: '' })

  // 添加等级
  const handleAddLevel = () => {
    if (newLevel.name.trim()) {
      const newLevels = [...(edited.levels || []), newLevel]
      setEdited({ ...edited, levels: newLevels })
      setNewLevel({ name: '', description: '' })
    }
  }

  // 删除等级
  const handleRemoveLevel = (index: number) => {
    const newLevels = edited.levels.filter((_: any, i: number) => i !== index)
    setEdited({ ...edited, levels: newLevels })
  }

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">力量体系详情</h2>
          {onClose && (
            <Button variant="ghost" size="sm" className="h-6 w-6 p-0" onClick={onClose}>
              <X className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* 名称 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">名称</label>
          <Input
            value={edited.name}
            onChange={(e) => setEdited({ ...edited, name: e.target.value })}
            className="text-sm"
          />
        </div>

        {/* 类型 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">类型</label>
          <Input
            value={edited.type}
            onChange={(e) => setEdited({ ...edited, type: e.target.value })}
            placeholder="修真、魔法、科技等"
            className="text-sm"
          />
        </div>

        {/* 描述 */}
        <div>
          <label className="text-xs text-gray-600 mb-1 block">描述</label>
          <Textarea
            value={edited.description}
            onChange={(e) => setEdited({ ...edited, description: e.target.value })}
            rows={4}
            className="text-sm"
          />
        </div>

        {/* 等级列表 */}
        <div>
          <h3 className="text-sm font-semibold mb-2">等级列表</h3>
          {edited.levels && edited.levels.length > 0 ? (
            <div className="space-y-2 mb-3">
              {edited.levels.map((level: any, index: number) => (
                <div key={index} className="p-3 border rounded-lg">
                  <div className="flex items-start justify-between mb-1">
                    <div className="flex-1">
                      <div className="font-medium text-sm">{level.name}</div>
                      {level.description && (
                        <div className="text-xs text-gray-600 mt-1">{level.description}</div>
                      )}
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 w-6 p-0"
                      onClick={() => handleRemoveLevel(index)}
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-gray-500 text-center py-4 mb-3">暂无等级</div>
          )}

          {/* 添加等级 */}
          <div className="space-y-2">
            <Input
              placeholder="等级名称"
              value={newLevel.name}
              onChange={(e) => setNewLevel({ ...newLevel, name: e.target.value })}
              className="text-sm"
            />
            <Input
              placeholder="等级描述"
              value={newLevel.description}
              onChange={(e) => setNewLevel({ ...newLevel, description: e.target.value })}
              className="text-sm"
            />
            <Button
              onClick={handleAddLevel}
              disabled={!newLevel.name.trim()}
              className="w-full"
              size="sm"
            >
              <Plus className="h-4 w-4 mr-1" />
              添加等级
            </Button>
          </div>
        </div>
      </div>

      {/* 底部按钮 */}
      <div className="flex-none p-4 border-t border-gray-200">
        <div className="flex gap-2">
          <Button
            onClick={() => onSave(edited)}
            className="flex-1"
          >
            保存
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
