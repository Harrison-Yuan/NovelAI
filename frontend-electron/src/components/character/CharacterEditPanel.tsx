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
  const [activeTab, setActiveTab] = useState<'info' | 'chapters'>('info')

  const handleSave = () => {
    onSave(editedCharacter)
  }

  return (
    <div className="w-[300px] bg-white border-r border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none border-b border-gray-200">
        <div className="p-3">
          <h2 className="text-sm font-semibold text-gray-900">编辑角色</h2>
        </div>
        
        {/* Tab 切换 */}
        <div className="flex border-t border-gray-200">
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'info'
                ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50'
                : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
            }`}
            onClick={() => setActiveTab('info')}
          >
            角色
          </button>
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'chapters'
                ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50'
                : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50'
            }`}
            onClick={() => setActiveTab('chapters')}
          >
            提及章节
          </button>
        </div>
      </div>

      {/* 编辑表单 */}
      <div className="flex-1 overflow-auto p-4 space-y-4">
        {activeTab === 'info' ? (
          <>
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
          </>
        ) : (
          /* 提及章节列表 */
          <div className="space-y-2">
            <p className="text-xs text-gray-500 mb-3">
              该角色出现的章节列表
            </p>
            {/* TODO: 从后端获取章节列表 */}
            <div className="text-xs text-gray-400 text-center py-8">
              暂无提及章节
            </div>
          </div>
        )}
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
