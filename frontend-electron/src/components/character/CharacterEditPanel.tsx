/**
 * 角色编辑面板
 * 显示在角色列表左侧，用于编辑角色详细信息
 */

import { useState } from 'react'
import { Save } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { Character } from './CharacterPanel'

interface CharacterEditPanelProps {
  character: Character
  onClose?: () => void
  onSave: (character: Character) => void
}

export function CharacterEditPanel({ character, onClose, onSave }: CharacterEditPanelProps) {
  const [editedCharacter, setEditedCharacter] = useState<Character>(character)

  const handleSave = () => {
    onSave(editedCharacter)
  }

  return (
    <div className="w-[300px] bg-white border-r border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-3 border-b border-gray-200">
        <h2 className="text-sm font-semibold text-gray-900">编辑角色</h2>
      </div>

      {/* 编辑表单 */}
      <div className="flex-1 overflow-auto p-4 space-y-4">
        {/* 角色名称 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            角色名称
          </label>
          <Input
            value={editedCharacter.name}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
              setEditedCharacter({ ...editedCharacter, name: e.target.value })
            }
            placeholder="输入角色名称"
            className="text-sm"
          />
        </div>

        {/* 背景 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            背景
          </label>
          <textarea
            value={editedCharacter.background || ''}
            onChange={(e) =>
              setEditedCharacter({ ...editedCharacter, background: e.target.value })
            }
            placeholder="角色的背景故事、经历等"
            className="w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
          />
        </div>

        {/* 性格 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            性格
          </label>
          <textarea
            value={editedCharacter.personality || ''}
            onChange={(e) =>
              setEditedCharacter({ ...editedCharacter, personality: e.target.value })
            }
            placeholder="角色的性格特点、行为习惯等"
            className="w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
          />
        </div>

        {/* 外貌 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            外貌
          </label>
          <textarea
            value={editedCharacter.appearance || ''}
            onChange={(e) =>
              setEditedCharacter({ ...editedCharacter, appearance: e.target.value })
            }
            placeholder="角色的外貌特征、穿着打扮等"
            className="w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
          />
        </div>

        {/* 其他 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            其他
          </label>
          <textarea
            value={editedCharacter.other || ''}
            onChange={(e) =>
              setEditedCharacter({ ...editedCharacter, other: e.target.value })
            }
            placeholder="其他补充信息"
            className="w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
          />
        </div>
      </div>

      {/* 底部操作按钮 */}
      <div className="flex-none p-3 border-t border-gray-200">
        <Button
          size="sm"
          className="w-full gap-1"
          onClick={handleSave}
        >
          <Save className="w-3 h-3" />
          保存修改
        </Button>
      </div>
    </div>
  )
}
