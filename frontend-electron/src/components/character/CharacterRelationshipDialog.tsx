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
        className="absolute inset-0 bg-black/50"
        onClick={onClose}
      />
      
      {/* 弹窗内容 */}
      <div className="relative bg-white rounded-lg shadow-2xl w-[90vw] h-[85vh] max-w-7xl flex flex-col">
        {/* 头部 */}
        <div className="flex-none flex items-center justify-between px-6 py-4 border-b border-gray-200">
          <h2 className="text-lg font-semibold text-gray-900">角色关系网</h2>
          <Button
            size="sm"
            variant="ghost"
            className="h-8 w-8 p-0"
            onClick={onClose}
          >
            <X className="w-5 h-5" />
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
