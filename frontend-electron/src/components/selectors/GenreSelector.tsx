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
        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white text-left flex items-center justify-between"
      >
        <span className={selectedOption ? 'text-gray-900' : 'text-gray-500'}>
          {selectedOption ? selectedOption.name : '请选择小说类型'}
        </span>
        <ChevronDownIcon className={`w-5 h-5 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      
      {isOpen && (
        <div className="absolute z-10 w-full mt-1 bg-white border border-gray-300 rounded-md shadow-lg max-h-60 overflow-auto">
          {genreOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              onClick={() => {
                onChange(option.id)
                setIsOpen(false)
              }}
              className={`w-full px-3 py-2 text-left hover:bg-gray-50 focus:bg-gray-50 focus:outline-none ${
                value === option.id ? 'bg-blue-50 text-blue-600' : 'text-gray-900'
              }`}
            >
              <div className="font-medium">{option.name}</div>
              {option.description && (
                <div className="text-sm text-gray-500">{option.description}</div>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
