import { useEffect, useState } from 'react'
import { getCharacter, type CharacterDetail } from '@/api/character.api'

interface CharacterTooltipProps {
  characterId: string
  characterName: string
  position: { x: number; y: number }
}

export function CharacterTooltip({ characterId, position }: CharacterTooltipProps) {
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
      className="fixed z-50 w-80 rounded-xl border border-line-1 bg-surface-1 shadow-apple"
      style={{
        left: `${position.x}px`,
        top: `${position.y}px`,
        transform: 'translateY(8px)',
      }}
    >
      {loading ? (
        <div className="flex items-center gap-2 p-4 text-[13px] text-ink-secondary">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-brand/40 border-t-transparent" />
          <span>加载中...</span>
        </div>
      ) : character ? (
        <div>
          {/* 角色名称 - 顶部标题栏 */}
          <div className="border-b border-line-1 px-4 py-3">
            <h3 className="text-[15px] font-semibold tracking-tight text-ink-primary">{character.name}</h3>
            {character.status && (
              <p className="mt-0.5 text-xs text-ink-tertiary">{character.status}</p>
            )}
          </div>

          {/* 角色信息 - 内容区域 */}
          <div className="max-h-80 space-y-3 overflow-y-auto px-4 py-3 text-[13px]">
            {character.background && (
              <div>
                <div className="mb-1 text-xs text-ink-tertiary">背景</div>
                <div className="leading-relaxed text-ink-primary">{character.background}</div>
              </div>
            )}
            
            {character.personality && (
              <div>
                <div className="mb-1 text-xs text-ink-tertiary">性格</div>
                <div className="leading-relaxed text-ink-primary">{character.personality}</div>
              </div>
            )}
            
            {character.appearance && (
              <div>
                <div className="mb-1 text-xs text-ink-tertiary">外貌</div>
                <div className="leading-relaxed text-ink-primary">{character.appearance}</div>
              </div>
            )}
            
            {character.other && (
              <div>
                <div className="mb-1 text-xs text-ink-tertiary">其他</div>
                <div className="leading-relaxed text-ink-primary">{character.other}</div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="p-4 text-[13px] text-ink-secondary">
          角色信息加载失败
        </div>
      )}
    </div>
  )
}
