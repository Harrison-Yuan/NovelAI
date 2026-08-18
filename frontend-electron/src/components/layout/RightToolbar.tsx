import {
  Search,
  BookText,
  Map,
  Users,
  Lightbulb,
  Sparkles,
  Zap,
  GitBranch,
  Network,
  MessagesSquare,
  LayoutTemplate,
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface ToolbarItem {
  id: string
  label: string
  icon: React.ReactNode
  disabled?: boolean
  disabledTooltip?: string
}

interface RightToolbarProps {
  onToolSelect: (toolId: string) => void
  activeTool: string | null
}

export function RightToolbar({ onToolSelect, activeTool }: RightToolbarProps) {
  const tools: ToolbarItem[] = [
    {
      id: 'proofread',
      label: '校对',
      icon: <Search className="w-5 h-5" />,
      disabled: true,
      disabledTooltip: '即将上线',
    },
    {
      id: 'dictionary',
      label: '词库',
      icon: <BookText className="w-5 h-5" />,
      disabled: true,
      disabledTooltip: '即将上线',
    },
    { id: 'outline', label: '大纲', icon: <Map className="w-5 h-5" /> },
    { id: 'templates', label: '模版', icon: <LayoutTemplate className="w-5 h-5" /> },
    { id: 'characters', label: '角色', icon: <Users className="w-5 h-5" /> },
    { id: 'conflicts', label: '矛盾', icon: <Zap className="w-5 h-5" /> },
    { id: 'foreshadowing', label: '伏笔', icon: <GitBranch className="w-5 h-5" /> },
    { id: 'worldbuilding', label: '设定', icon: <Map className="w-5 h-5" /> },
    { id: 'inspiration', label: '灵感', icon: <Lightbulb className="w-5 h-5" />, disabled: true, disabledTooltip: '即将上线' },
    { id: 'quick-name', label: '取名', icon: <Sparkles className="w-5 h-5" /> },
    { id: 'community', label: '圈子', icon: <MessagesSquare className="w-5 h-5" /> },
    { id: 'ai-assistant', label: '妙笔', icon: <Sparkles className="w-5 h-5" /> },
    { id: 'relationship', label: '关系', icon: <Network className="w-5 h-5" /> },
  ]

  return (
    <div className="w-16 bg-white dark:bg-[#1c1c1e] border-l border-line-1 flex flex-col items-center py-4 gap-2">
      {tools.map((tool) => (
        <button
          key={tool.id}
          onClick={() => !tool.disabled && onToolSelect(tool.id)}
          disabled={tool.disabled}
          className={cn(
            'flex flex-col items-center justify-center gap-1 p-2 rounded-lg transition-colors w-14 h-14',
            tool.disabled
              ? 'opacity-30 cursor-not-allowed'
              : cn('hover:bg-surface-2', activeTool === tool.id && 'bg-brand-300/20 text-brand-500')
          )}
          title={tool.disabled ? tool.disabledTooltip : tool.label}
        >
          {tool.icon}
          <span className="text-xs">{tool.label}</span>
        </button>
      ))}
    </div>
  )
}
