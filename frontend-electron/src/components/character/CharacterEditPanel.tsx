/**
 * 角色编辑面板
 * 显示在角色列表左侧，用于编辑角色详细信息
 */

import { useState, useEffect, useCallback } from 'react'
import { Input } from '@/components/ui/input'
import type { Character } from './CharacterPanel'

interface CharacterEditPanelProps {
  character: Character
  onClose?: () => void
  onSave: (character: Character) => void
  onFieldChange?: (characterId: string, field: string, value: string) => void
}

interface MentionedChapter {
  id: string
  title: string
  volume_id?: string
  volume_title?: string
  order: number
}

export function CharacterEditPanel({ character, onClose, onSave, onFieldChange }: CharacterEditPanelProps) {
  const [editedCharacter, setEditedCharacter] = useState<Character>(character)
  const [activeTab, setActiveTab] = useState<'info' | 'chapters'>('info')
  const [mentionedChapters, setMentionedChapters] = useState<MentionedChapter[]>([])
  const [loadingChapters, setLoadingChapters] = useState(false)

  // 当传入的character变化时，更新本地状态
  useEffect(() => {
    setEditedCharacter(character)
  }, [character])

  // 当切换到提及章节tab时，加载章节列表
  useEffect(() => {
    if (activeTab === 'chapters' && character.id) {
      loadMentionedChapters()
    }
  }, [activeTab, character.id])

  const loadMentionedChapters = async () => {
    console.log('开始加载提及章节, character.id:', character.id)
    setLoadingChapters(true)
    try {
      // 调用API获取提及章节列表
      const token = localStorage.getItem('token')
      const url = `http://localhost:8000/api/characters/${character.id}/chapters`
      console.log('请求URL:', url)
      
      const response = await fetch(url, {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      })
      
      console.log('响应状态:', response.status, response.statusText)
      
      if (!response.ok) {
        const errorText = await response.text()
        console.error('API错误响应:', errorText)
        throw new Error(`获取提及章节失败: ${response.status}`)
      }
      
      const result = await response.json()
      console.log('API响应数据:', result)
      
      if (result.success && result.data?.items) {
        console.log('设置章节列表:', result.data.items.length, '个章节')
        setMentionedChapters(result.data.items)
      } else {
        console.log('没有章节数据')
        setMentionedChapters([])
      }
    } catch (error) {
      console.error('加载提及章节失败:', error)
      setMentionedChapters([])
    } finally {
      setLoadingChapters(false)
      console.log('加载完成')
    }
  }

  // 自动保存函数
  const handleFieldChange = useCallback((field: string, value: string) => {
    setEditedCharacter(prev => ({ ...prev, [field]: value }))
    
    // 调用父组件的字段更新回调（自动保存到后端）
    if (onFieldChange && character.id) {
      onFieldChange(character.id, field, value)
    }
  }, [character.id, onFieldChange])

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
              handleFieldChange('name', e.target.value)
            }
            placeholder="输入角色名称"
            className="text-sm"
          />
          <p className="text-xs text-gray-500 mt-1">
            💡 修改名称会自动更新提及关系，但不会修改章节内容
          </p>
        </div>

        {/* 与主角的关系 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            与主角的关系
          </label>
          <select
            value={editedCharacter.relationship || ''}
            onChange={(e) => handleFieldChange('relationship', e.target.value)}
            className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">请选择</option>
            <option value="Mentor">导师</option>
            <option value="Enemy">敌人</option>
            <option value="Family">家人</option>
            <option value="Lover">恋人</option>
            <option value="Friend">朋友</option>
            <option value="Rival">对手</option>
          </select>
        </div>

        {/* 当前状态 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            当前状态
          </label>
          <select
            value={editedCharacter.status || ''}
            onChange={(e) => handleFieldChange('status', e.target.value)}
            className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">请选择</option>
            <option value="Alive">存活</option>
            <option value="Deceased">已故</option>
            <option value="Missing">失踪</option>
          </select>
        </div>

        {/* 背景 */}
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">
            背景
          </label>
          <textarea
            value={editedCharacter.background || ''}
            onChange={(e) => handleFieldChange('background', e.target.value)}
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
            onChange={(e) => handleFieldChange('personality', e.target.value)}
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
            onChange={(e) => handleFieldChange('appearance', e.target.value)}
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
            onChange={(e) => handleFieldChange('other', e.target.value)}
            placeholder="其他补充信息"
            className="w-full min-h-[80px] px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
          />
        </div>
          </>
        ) : (
          /* 提及章节列表 */
          <div className="space-y-2">
            <p className="text-xs text-gray-500 mb-3">
              该角色出现的章节列表（自动检测）
            </p>
            
            {loadingChapters ? (
              <div className="text-xs text-gray-400 text-center py-8">
                加载中...
              </div>
            ) : mentionedChapters.length === 0 ? (
              <div className="text-xs text-gray-400 text-center py-8">
                暂无提及章节
              </div>
            ) : (
              <div className="space-y-1">
                {mentionedChapters.map((chapter) => (
                  <div
                    key={chapter.id}
                    className="px-3 py-2 text-xs bg-gray-50 hover:bg-gray-100 rounded cursor-pointer transition-colors"
                  >
                    <div className="font-medium text-gray-900">
                      {chapter.title}
                    </div>
                    {chapter.volume_title && (
                      <div className="text-gray-500 mt-0.5">
                        {chapter.volume_title}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
