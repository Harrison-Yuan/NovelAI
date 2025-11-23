import { useEffect, useState } from 'react'
import { getCharacter, type CharacterDetail } from '@/api/character.api'

interface CharacterTooltipProps {
  characterId: string
  characterName: string
  position: { x: number; y: number }
  onClose: () => void
}

export function CharacterTooltip({ characterId, position, onClose }: CharacterTooltipProps) {
  const [character, setCharacter] = useState<CharacterDetail | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const loadCharacter = async () => {
      try {
        setLoading(true)
        const data = await getCharacter(characterId)
        setCharacter(data)
      } catch (error) {
        console.error('加载角色详情失败:', error)
      } finally {
        setLoading(false)
      }
    }

    loadCharacter()
  }, [characterId])

  return (
    <div
      className="fixed z-50 bg-white dark:bg-gray-800 rounded-lg shadow-xl border border-gray-200 dark:border-gray-700 p-4 max-w-sm"
      style={{
        left: `${position.x}px`,
        top: `${position.y}px`,
        transform: 'translateY(8px)',
      }}
      onMouseLeave={onClose}
    >
      {loading ? (
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span>加载中...</span>
        </div>
      ) : character ? (
        <div className="space-y-3">
          {/* 角色名称 */}
          <div className="flex items-center gap-2 border-b border-gray-200 dark:border-gray-700 pb-2">
            <div className="w-8 h-8 rounded-full bg-blue-100 dark:bg-blue-900 flex items-center justify-center text-blue-600 dark:text-blue-300 font-medium">
              {character.name.charAt(0)}
            </div>
            <div>
              <h3 className="font-medium text-gray-900 dark:text-gray-100">{character.name}</h3>
              {character.status && (
                <p className="text-xs text-gray-500 dark:text-gray-400">{character.status}</p>
              )}
            </div>
          </div>

          {/* 角色信息 */}
          <div className="space-y-2 text-sm max-h-64 overflow-y-auto">
            {character.description && (
              <div>
                <span className="text-gray-500 dark:text-gray-400">简介：</span>
                <span className="text-gray-900 dark:text-gray-100">{character.description}</span>
              </div>
            )}
            
            {character.personality && (
              <div>
                <span className="text-gray-500 dark:text-gray-400">性格：</span>
                <span className="text-gray-900 dark:text-gray-100">{character.personality}</span>
              </div>
            )}
            
            {character.appearance && (
              <div>
                <span className="text-gray-500 dark:text-gray-400">外貌：</span>
                <span className="text-gray-900 dark:text-gray-100">{character.appearance}</span>
              </div>
            )}
            
            {character.background && (
              <div>
                <span className="text-gray-500 dark:text-gray-400">背景：</span>
                <span className="text-gray-900 dark:text-gray-100">{character.background}</span>
              </div>
            )}
            
            {character.relationship && (
              <div>
                <span className="text-gray-500 dark:text-gray-400">关系：</span>
                <span className="text-gray-900 dark:text-gray-100">{character.relationship}</span>
              </div>
            )}
          </div>

          {/* 提示 */}
          <div className="text-xs text-gray-400 dark:text-gray-500 pt-2 border-t border-gray-100 dark:border-gray-700">
            点击查看完整信息
          </div>
        </div>
      ) : (
        <div className="text-sm text-gray-500">
          角色信息加载失败
        </div>
      )}
    </div>
  )
}
