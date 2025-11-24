import { useState } from 'react'
import { ChevronDownIcon } from 'lucide-react'

interface StyleOption {
  id: string
  name: string
  description?: string
}

interface StyleSelectorProps {
  value: string
  onChange: (value: string) => void
  className?: string
}

const styleOptions: StyleOption[] = [
  { id: 'shuangwen', name: '爽文', description: '轻松愉快，主角一路开挂' },
  { id: 'nuewen', name: '虐文', description: '情节虐心，角色命运多舛' },
  { id: 'humor', name: '轻松幽默', description: '诙谐有趣，轻松搞笑' },
  { id: 'serious', name: '严肃正剧', description: '严肃认真，深度思考' },
  { id: 'suspense', name: '悬疑烧脑', description: '烧脑推理，悬疑刺激' },
  { id: 'healing', name: '温馨治愈', description: '温暖治愈，正能量满满' }
]

export function StyleSelector({ value, onChange, className = '' }: StyleSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  
  const selectedOption = styleOptions.find(option => option.id === value)
  
  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white text-left flex items-center justify-between"
      >
        <span className={selectedOption ? 'text-gray-900' : 'text-gray-500'}>
          {selectedOption ? selectedOption.name : '请选择写作风格'}
        </span>
        <ChevronDownIcon className={`w-5 h-5 text-gray-400 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      
      {isOpen && (
        <div className="absolute z-10 w-full mt-1 bg-white border border-gray-300 rounded-md shadow-lg max-h-60 overflow-auto">
          {styleOptions.map((option) => (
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
