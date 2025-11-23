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
      className="fixed z-50 bg-white dark:bg-gray-800 rounded-xl shadow-2xl border border-gray-200 dark:border-gray-700 w-80"
      style={{
        left: `${position.x}px`,
        top: `${position.y}px`,
        transform: 'translateY(8px)',
      }}
      onMouseLeave={onClose}
    >
      {loading ? (
        <div className="flex items-center gap-2 text-sm text-gray-500 p-4">
          <div className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span>加载中...</span>
        </div>
      ) : character ? (
        <div>
          {/* 角色名称 - 顶部标题栏 */}
          <div className="px-4 py-3 border-b border-gray-100 dark:border-gray-700">
            <h3 className="text-base font-medium text-gray-900 dark:text-gray-100">{character.name}</h3>
            {character.status && (
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">{character.status}</p>
            )}
          </div>

          {/* 角色信息 - 内容区域 */}
          <div className="px-4 py-3 space-y-3 text-sm max-h-80 overflow-y-auto">
            {character.background && (
              <div>
                <div className="text-xs text-gray-400 dark:text-gray-500 mb-1">背景</div>
                <div className="text-gray-900 dark:text-gray-100 leading-relaxed">{character.background}</div>
              </div>
            )}
            
            {character.personality && (
              <div>
                <div className="text-xs text-gray-400 dark:text-gray-500 mb-1">性格</div>
                <div className="text-gray-900 dark:text-gray-100 leading-relaxed">{character.personality}</div>
              </div>
            )}
            
            {character.appearance && (
              <div>
                <div className="text-xs text-gray-400 dark:text-gray-500 mb-1">外貌</div>
                <div className="text-gray-900 dark:text-gray-100 leading-relaxed">{character.appearance}</div>
              </div>
            )}
            
            {character.other && (
              <div>
                <div className="text-xs text-gray-400 dark:text-gray-500 mb-1">其他</div>
                <div className="text-gray-900 dark:text-gray-100 leading-relaxed">{character.other}</div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="text-sm text-gray-500 p-4">
          角色信息加载失败
        </div>
      )}
    </div>
  )
}
