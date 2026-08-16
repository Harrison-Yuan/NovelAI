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
        className="flex w-full items-center justify-between rounded-md border border-line-1 bg-surface-1 px-3 py-2 text-left text-[13px] focus:outline-none focus:ring-2 focus:ring-brand/40"
      >
        <span className={selectedOption ? 'text-ink-primary' : 'text-ink-tertiary'}>
          {selectedOption ? selectedOption.name : '请选择写作风格'}
        </span>
        <ChevronDownIcon className={`h-5 w-5 text-ink-tertiary transition-transform ${isOpen ? 'rotate-180' : ''}`} />
      </button>
      
      {isOpen && (
        <div className="absolute z-10 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-line-1 bg-surface-1 py-1 shadow-apple">
          {styleOptions.map((option) => (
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
