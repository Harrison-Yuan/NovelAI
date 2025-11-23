/**
 * 角色管理面板
 * 显示在编辑器右侧，包含四个角色分类
 */

import { useState } from 'react'
import { 
  Users, 
  UserPlus, 
  Search, 
  Star, 
  User, 
  MapPin, 
  Building2,
  ChevronRight,
  MoreVertical,
  Edit,
  Trash2
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

// 角色分类类型
type CharacterCategory = 'main' | 'secondary' | 'background' | 'entity'

// 角色分类配置
const CATEGORIES = [
  {
    id: 'main' as CharacterCategory,
    label: '主要角色',
    icon: Star,
    description: '故事的核心人物',
    color: 'text-yellow-600',
    bgColor: 'bg-yellow-50',
  },
  {
    id: 'secondary' as CharacterCategory,
    label: '次要角色',
    icon: User,
    description: '重要的配角',
    color: 'text-blue-600',
    bgColor: 'bg-blue-50',
  },
  {
    id: 'background' as CharacterCategory,
    label: '背景角色',
    icon: MapPin,
    description: '特定场景出现的角色',
    color: 'text-gray-600',
    bgColor: 'bg-gray-50',
  },
  {
    id: 'entity' as CharacterCategory,
    label: '实体角色',
    icon: Building2,
    description: '组织、势力、神器等',
    color: 'text-purple-600',
    bgColor: 'bg-purple-50',
  },
]

// 临时的角色数据类型（后端实现后替换）
interface Character {
  id: string
  name: string
  category: CharacterCategory
  description?: string
  avatar?: string
}

export function CharacterPanel() {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<CharacterCategory | null>(null)
  const [characters] = useState<Character[]>([
    // 临时示例数据
    { id: '1', name: '张三', category: 'main', description: '男主角，25岁侦探' },
    { id: '2', name: '李四', category: 'secondary', description: '助手，警察' },
    { id: '3', name: '守卫队长', category: 'background', description: '王城守卫' },
    { id: '4', name: '天机阁', category: 'entity', description: '神秘组织' },
  ])

  // 过滤角色
  const filteredCharacters = characters.filter(char => {
    const matchesSearch = char.name.toLowerCase().includes(searchQuery.toLowerCase())
    const matchesCategory = !selectedCategory || char.category === selectedCategory
    return matchesSearch && matchesCategory
  })

  // 按分类分组
  const groupedCharacters = CATEGORIES.map(category => ({
    ...category,
    characters: filteredCharacters.filter(char => char.category === category.id),
  }))

  // 处理新建角色
  const handleCreateCharacter = (category: CharacterCategory) => {
    console.log('创建角色:', category)
    // TODO: 打开创建角色对话框
  }

  // 处理编辑角色
  const handleEditCharacter = (character: Character) => {
    console.log('编辑角色:', character)
    // TODO: 打开编辑角色对话框
  }

  // 处理删除角色
  const handleDeleteCharacter = (character: Character) => {
    console.log('删除角色:', character)
    // TODO: 确认删除
  }

  return (
    <div className="w-80 bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-gray-700" />
            <h2 className="text-lg font-semibold text-gray-900">角色管理</h2>
          </div>
          <Button
            size="sm"
            variant="ghost"
            className="gap-1"
            onClick={() => handleCreateCharacter('main')}
          >
            <UserPlus className="w-4 h-4" />
            新建
          </Button>
        </div>

        {/* 搜索框 */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <Input
            placeholder="搜索角色..."
            value={searchQuery}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSearchQuery(e.target.value)}
            className="pl-9"
          />
        </div>

        {/* 分类过滤 */}
        <div className="flex gap-2 mt-3 flex-wrap">
          <Button
            size="sm"
            variant={selectedCategory === null ? 'default' : 'outline'}
            onClick={() => setSelectedCategory(null)}
            className="h-7 text-xs"
          >
            全部
          </Button>
          {CATEGORIES.map(category => (
            <Button
              key={category.id}
              size="sm"
              variant={selectedCategory === category.id ? 'default' : 'outline'}
              onClick={() => setSelectedCategory(category.id)}
              className="h-7 text-xs"
            >
              {category.label}
            </Button>
          ))}
        </div>
      </div>

      {/* 角色列表 */}
      <ScrollArea className="flex-1">
        <div className="p-4 space-y-4">
          {groupedCharacters.map(category => {
            if (category.characters.length === 0) return null

            const CategoryIcon = category.icon

            return (
              <div key={category.id} className="space-y-2">
                {/* 分类标题 */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <CategoryIcon className={cn('w-4 h-4', category.color)} />
                    <h3 className="text-sm font-medium text-gray-700">
                      {category.label}
                    </h3>
                    <span className="text-xs text-gray-400">
                      ({category.characters.length})
                    </span>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-6 w-6 p-0"
                    onClick={() => handleCreateCharacter(category.id)}
                  >
                    <UserPlus className="w-3 h-3" />
                  </Button>
                </div>

                {/* 角色卡片 */}
                <div className="space-y-2">
                  {category.characters.map(character => (
                    <div
                      key={character.id}
                      className={cn(
                        'group relative p-3 rounded-lg border border-gray-200',
                        'hover:border-gray-300 hover:shadow-sm transition-all cursor-pointer',
                        category.bgColor
                      )}
                    >
                      <div className="flex items-start gap-3">
                        {/* 头像 */}
                        <div className={cn(
                          'w-10 h-10 rounded-full flex items-center justify-center',
                          'bg-gradient-to-br from-gray-200 to-gray-300',
                          'text-gray-600 font-medium flex-shrink-0'
                        )}>
                          {character.avatar ? (
                            <img src={character.avatar} alt={character.name} className="w-full h-full rounded-full" />
                          ) : (
                            character.name.charAt(0)
                          )}
                        </div>

                        {/* 信息 */}
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center justify-between">
                            <h4 className="font-medium text-gray-900 truncate">
                              {character.name}
                            </h4>
                            <DropdownMenu>
                              <DropdownMenuTrigger asChild>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100 transition-opacity"
                                >
                                  <MoreVertical className="w-3 h-3" />
                                </Button>
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end">
                                <DropdownMenuItem onClick={() => handleEditCharacter(character)}>
                                  <Edit className="w-4 h-4 mr-2" />
                                  编辑
                                </DropdownMenuItem>
                                <DropdownMenuItem 
                                  onClick={() => handleDeleteCharacter(character)}
                                  className="text-red-600"
                                >
                                  <Trash2 className="w-4 h-4 mr-2" />
                                  删除
                                </DropdownMenuItem>
                              </DropdownMenuContent>
                            </DropdownMenu>
                          </div>
                          {character.description && (
                            <p className="text-xs text-gray-500 mt-1 line-clamp-2">
                              {character.description}
                            </p>
                          )}
                        </div>

                        {/* 箭头 */}
                        <ChevronRight className="w-4 h-4 text-gray-400 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0" />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )
          })}

          {/* 空状态 */}
          {filteredCharacters.length === 0 && (
            <div className="text-center py-12">
              <Users className="w-12 h-12 text-gray-300 mx-auto mb-3" />
              <p className="text-sm text-gray-500">
                {searchQuery ? '没有找到匹配的角色' : '还没有创建角色'}
              </p>
              <Button
                size="sm"
                variant="outline"
                className="mt-4"
                onClick={() => handleCreateCharacter('main')}
              >
                <UserPlus className="w-4 h-4 mr-2" />
                创建第一个角色
              </Button>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* 底部提示 */}
      <div className="flex-none p-3 border-t border-gray-200 bg-gray-50">
        <p className="text-xs text-gray-500 text-center">
          💡 点击角色卡片查看详情
        </p>
      </div>
    </div>
  )
}
