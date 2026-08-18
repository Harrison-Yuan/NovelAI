/**
 * 角色关系网弹窗
 * 以弹窗形式展示角色关系网
 */

import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { Character } from './CharacterPanel'
import { CharacterRelationshipGraph } from './CharacterRelationshipGraph'

interface CharacterRelationshipDialogProps {
  workId: string
  characters: Character[]
  currentCharacterId?: string
  onClose: () => void
}

export function CharacterRelationshipDialog({
  workId,
  characters,
  currentCharacterId,
  onClose
}: CharacterRelationshipDialogProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* 遮罩层 */}
      <div 
        className="absolute inset-0 bg-black/60 backdrop-blur-[2px]"
        onClick={onClose}
      />
      
      {/* 弹窗内容 */}
      <div className="relative flex h-[85vh] w-[90vw] max-w-7xl flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
        {/* 头部 */}
        <div className="flex-none flex items-center justify-between border-b border-line-1 px-5 py-3.5">
          <h2 className="text-[15px] font-semibold tracking-tight text-ink-primary">角色关系网</h2>
          <Button
            size="sm"
            variant="ghost"
            className="h-8 w-8 p-0"
            onClick={onClose}
          >
            <X className="h-5 w-5" />
          </Button>
        </div>

        {/* 关系网内容 */}
        <div className="flex-1 overflow-hidden">
          <CharacterRelationshipGraph
            workId={workId}
            characters={characters}
            currentCharacterId={currentCharacterId}
          />
        </div>
      </div>
    </div>
  )
}
