import { useState } from 'react'
import { ChevronDownIcon } from 'lucide-react'

interface GenreOption {
  id: string
  name: string
  description?: string
}

interface GenreSelectorProps {
  value: string
  onChange: (value: string) => void
  className?: string
}

const genreOptions: GenreOption[] = [
  { id: 'xuanhuan', name: '玄幻修仙', description: '修仙、玄幻、仙侠类小说' },
  { id: 'urban', name: '都市言情', description: '现代都市背景的爱情故事' },
  { id: 'scifi', name: '科幻未来', description: '科幻、未来、星际题材' },
  { id: 'wuxia', name: '武侠仙侠', description: '传统武侠、仙侠小说' },
  { id: 'history', name: '历史军事', description: '历史、军事、战争题材' },
  { id: 'game', name: '游戏竞技', description: '游戏、电竞、虚拟现实' },
  { id: 'mystery', name: '悬疑推理', description: '悬疑、推理、犯罪题材' },
  { id: 'other', name: '其他', description: '其他类型' }
]

export function GenreSelector({ value, onChange, className = '' }: GenreSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  
  const selectedOption = genreOptions.find(option => option.id === value)
  
  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="flex w-full items-center justify-between rounded-md border border-line-1 bg-surface-1 px-3 py-2 text-left text-[13px] focus:outline-none focus:ring-2 focus:ring-brand/40"
      >
        <span className={selectedOption ? 'text-ink-primary' : 'text-ink-tertiary'}>
          {selectedOption ? selectedOption.name : '请选择小说类型'}
        </span>
        <ChevronDownIcon className={`h-5 w-5 text-ink-tertiary transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      
      {isOpen && (
        <div className="absolute z-10 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-line-1 bg-surface-1 py-1 shadow-apple">
          {genreOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              onClick={() => {
                onChange(option.id)
                setIsOpen(false)
              }}
              className={`w-full px-3 py-2 text-left transition-colors hover:bg-surface-2 focus:bg-surface-2 focus:outline-none ${
                value === option.id ? 'bg-surface-2 text-ink-primary' : 'text-ink-primary'
              }`}
            >
              <div className="font-medium text-[13px]">{option.name}</div>
              {option.description && (
                <div className="text-xs text-ink-tertiary">{option.description}</div>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
