/**
 * 角色管理面板（重构版 - 使用世界圣经 API）
 * 
 * 改造要点：
 * 1. 使用新的世界圣经 API
 * 2. 保留分类功能（前端本地维护）
 * 3. 新增基本信息、性格标签、背景信息、当前状态
 * 4. 保留搜索、创建、编辑、删除功能
 */

import { useState, useEffect } from 'react'
import {
  UserPlus,
  Search,
  User,
  FolderPlus,
  Edit,
  Trash2,
  Tag
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { CharacterEditPanel } from './CharacterEditPanel'
import { characterApi } from '@/api/world-bible.api'

// ==================== 类型定义 ====================

// 角色分类（前端本地维护）
export interface CharacterCategory {
  id: string
  name: string
  order: number
}

// 角色数据类型（世界圣经格式）
export interface Character {
  id: string
  name: string
  aliases: string[]
  basic_info: {
    age?: number
    gender?: string
    occupation?: string
  }
  personality: {
    traits: string[]
    description: string
  }
  background: {
    birthplace?: string
    family?: string
    education?: string
  }
  current_state: {
    power_level?: string
    location?: string
    status: string
    last_appearance?: number
  }
  source: 'user' | 'l1_extracted' | 'agent'
  created_at: string
  updated_at: string
  // 前端本地字段
  categoryId?: string
}

interface CharacterPanelProps {
  projectPath: string  // 项目路径（新参数）
}

// ==================== 本地存储工具 ====================

const STORAGE_KEY_PREFIX = 'character_categories_'
const STORAGE_KEY_MAPPING = 'character_category_mapping_'

// 获取分类列表（从 localStorage）
function getLocalCategories(projectPath: string): CharacterCategory[] {
  const key = STORAGE_KEY_PREFIX + projectPath
  const stored = localStorage.getItem(key)
  if (stored) {
    return JSON.parse(stored)
  }
  // 默认分类
  return [
    { id: 'main', name: '主要角色', order: 1 },
    { id: 'secondary', name: '次要角色', order: 2 }
  ]
}

// 保存分类列表
function saveLocalCategories(projectPath: string, categories: CharacterCategory[]) {
  const key = STORAGE_KEY_PREFIX + projectPath
  localStorage.setItem(key, JSON.stringify(categories))
}

// 获取角色分类映射
function getCategoryMapping(projectPath: string): Record<string, string> {
  const key = STORAGE_KEY_MAPPING + projectPath
  const stored = localStorage.getItem(key)
  return stored ? JSON.parse(stored) : {}
}

// 保存角色分类映射
function saveCategoryMapping(projectPath: string, mapping: Record<string, string>) {
  const key = STORAGE_KEY_MAPPING + projectPath
  localStorage.setItem(key, JSON.stringify(mapping))
}

// ==================== 主组件 ====================

export function CharacterPanel({ projectPath }: CharacterPanelProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCharacter, setSelectedCharacter] = useState<Character | null>(null)
  const [editingCategoryId, setEditingCategoryId] = useState<string | null>(null)
  const [editingCategoryName, setEditingCategoryName] = useState('')

  // 分类列表（前端本地维护）
  const [categories, setCategories] = useState<CharacterCategory[]>([])

  // 角色列表
  const [characters, setCharacters] = useState<Character[]>([])
  const [loading, setLoading] = useState(true)

  // 角色分类映射（characterId -> categoryId）
  const [categoryMapping, setCategoryMapping] = useState<Record<string, string>>({})

  // 加载分类和角色数据
  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true)

        // 1. 加载本地分类
        const localCategories = getLocalCategories(projectPath)
        setCategories(localCategories)

        // 2. 加载分类映射
        const mapping = getCategoryMapping(projectPath)
        setCategoryMapping(mapping)

        // 3. 从世界圣经加载角色列表
        const response = await characterApi.getCharacters(projectPath)
        const loadedCharacters = response.data.characters.map((char: any) => ({
          ...char,
          categoryId: mapping[char.id] || localCategories[0]?.id || 'main'
        }))

        setCharacters(loadedCharacters)
        console.log('✅ 加载了', loadedCharacters.length, '个角色')
      } catch (error) {
        console.error('❌ 加载数据失败:', error)
      } finally {
        setLoading(false)
      }
    }

    if (projectPath) {
      loadData()
    }
  }, [projectPath])

  // 组件挂载时自动选中第一个角色
  useEffect(() => {
    if (characters.length > 0 && !selectedCharacter) {
      setSelectedCharacter(characters[0])
    }
  }, [characters.length])

  // 过滤角色（只按搜索词过滤）
  const filteredCharacters = characters.filter(char => {
    return char.name.toLowerCase().includes(searchQuery.toLowerCase())
  })

  // 按分类分组
  const groupedCharacters = categories.map(category => ({
    ...category,
    characters: filteredCharacters.filter(char => char.categoryId === category.id),
  }))

  // ==================== 分类管理 ====================

  // 处理新建分类
  const handleCreateCategory = () => {
    const newCategory: CharacterCategory = {
      id: `cat_${Date.now()}`,
      name: '新分类',
      order: categories.length + 1
    }
    const newCategories = [...categories, newCategory]
    setCategories(newCategories)
    saveLocalCategories(projectPath, newCategories)
    setEditingCategoryId(newCategory.id)
    setEditingCategoryName(newCategory.name)
  }

  // 处理编辑分类名称
  const handleEditCategoryName = (categoryId: string, currentName: string) => {
    setEditingCategoryId(categoryId)
    setEditingCategoryName(currentName)
  }

  // 处理保存分类名称
  const handleSaveCategoryName = () => {
    if (editingCategoryId && editingCategoryName.trim()) {
      const newCategories = categories.map(cat =>
        cat.id === editingCategoryId
          ? { ...cat, name: editingCategoryName.trim() }
          : cat
      )
      setCategories(newCategories)
      saveLocalCategories(projectPath, newCategories)
    }
    setEditingCategoryId(null)
    setEditingCategoryName('')
  }

  // 处理删除分类
  const handleDeleteCategory = (categoryId: string) => {
    // 检查分类下是否有角色
    const categoryCharacters = characters.filter(char => char.categoryId === categoryId)
    if (categoryCharacters.length > 0) {
      alert(`该分类下还有 ${categoryCharacters.length} 个角色，无法删除`)
      return
    }

    const category = categories.find(cat => cat.id === categoryId)
    if (window.confirm(`确定要删除分类「${category?.name}」吗？`)) {
      const newCategories = categories.filter(cat => cat.id !== categoryId)
      setCategories(newCategories)
      saveLocalCategories(projectPath, newCategories)
    }
  }

  // ==================== 角色管理 ====================

  // 处理新建角色
  const handleCreateCharacter = async (categoryId: string) => {
    try {
      // 调用世界圣经 API 创建角色
      const response = await characterApi.createCharacter(projectPath, {
        name: '新角色',
        aliases: [],
        personality_traits: [],
        personality_description: ''
      })

      const newCharacter: Character = {
        ...response.data,
        categoryId
      }

      // 更新本地列表
      setCharacters([...characters, newCharacter])
      setSelectedCharacter(newCharacter)

      // 保存分类映射
      const newMapping = { ...categoryMapping, [newCharacter.id]: categoryId }
      setCategoryMapping(newMapping)
      saveCategoryMapping(projectPath, newMapping)

      console.log('✅ 角色创建成功:', newCharacter.name)
    } catch (error) {
      console.error('创建角色失败:', error)
      alert(`创建角色失败: ${error}`)
    }
  }

  // 处理删除角色
  const handleDeleteCharacter = async (character: Character) => {
    if (window.confirm(`确定要删除角色「${character.name}」吗？`)) {
      try {
        await characterApi.deleteCharacter(projectPath, character.id)

        setCharacters(characters.filter(char => char.id !== character.id))
        if (selectedCharacter?.id === character.id) {
          setSelectedCharacter(null)
        }

        // 删除分类映射
        const newMapping = { ...categoryMapping }
        delete newMapping[character.id]
        setCategoryMapping(newMapping)
        saveCategoryMapping(projectPath, newMapping)

        console.log('✅ 角色删除成功')
      } catch (error) {
        console.error('删除角色失败:', error)
        alert(`删除角色失败: ${error}`)
      }
    }
  }

  // 处理选择角色（加载详情）
  const handleSelectCharacter = async (character: Character) => {
    try {
      const response = await characterApi.getCharacter(projectPath, character.id)
      const fullCharacter: Character = {
        ...response.data,
        categoryId: character.categoryId
      }
      setSelectedCharacter(fullCharacter)
      console.log('✅ 加载角色详情:', fullCharacter)
    } catch (error) {
      console.error('加载角色详情失败:', error)
      setSelectedCharacter(character)
    }
  }

  // 处理保存角色
  const handleSaveCharacter = (updatedCharacter: Character) => {
    setCharacters(characters.map(char =>
      char.id === updatedCharacter.id ? updatedCharacter : char
    ))
    setSelectedCharacter(updatedCharacter)
  }

  // 处理字段自动保存
  const handleFieldChange = async (characterId: string, updates: Partial<Character>) => {
    try {
      await characterApi.updateCharacter(projectPath, characterId, updates as any)

      // 更新本地状态
      setCharacters(characters.map(char =>
        char.id === characterId ? { ...char, ...updates } : char
      ))

      if (selectedCharacter?.id === characterId) {
        setSelectedCharacter({ ...selectedCharacter, ...updates })
      }

      console.log(`✅ 角色已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  // ==================== 渲染 ====================

  return (
    <>
      {/* 角色编辑面板 - 有选中角色时显示 */}
      {selectedCharacter && (
        <CharacterEditPanel
          character={selectedCharacter}
          characters={characters}
          projectPath={projectPath}
          onClose={() => setSelectedCharacter(null)}
          onSave={handleSaveCharacter}
          onFieldChange={handleFieldChange}
        />
      )}

      {/* 角色列表面板 - 始终显示 */}
      <div className="w-[162px] bg-white border-l border-gray-200 flex flex-col h-full">
        {/* 头部 */}
        <div className="flex-none p-3 border-b border-gray-200">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-gray-700">角色</h2>
            <Button
              variant="ghost"
              size="sm"
              className="h-6 w-6 p-0"
              onClick={handleCreateCategory}
              title="新建分类"
            >
              <FolderPlus className="h-4 w-4" />
            </Button>
          </div>

          {/* 搜索框 */}
          <div className="relative">
            <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-3.5 w-3.5 text-gray-400" />
            <Input
              type="text"
              placeholder="搜索角色..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-7 h-7 text-xs"
            />
          </div>
        </div>

        {/* 角色列表 */}
        <ScrollArea className="flex-1">
          {loading ? (
            <div className="p-4 text-center text-sm text-gray-500">加载中...</div>
          ) : (
            <div className="p-2">
              {groupedCharacters.map(category => (
                <div key={category.id} className="mb-4">
                  {/* 分类标题 */}
                  <div className="flex items-center justify-between px-2 py-1 mb-1">
                    {editingCategoryId === category.id ? (
                      <Input
                        value={editingCategoryName}
                        onChange={(e) => setEditingCategoryName(e.target.value)}
                        onBlur={handleSaveCategoryName}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') handleSaveCategoryName()
                          if (e.key === 'Escape') setEditingCategoryId(null)
                        }}
                        className="h-6 text-xs"
                        autoFocus
                      />
                    ) : (
                      <>
                        <span className="text-xs font-medium text-gray-600">
                          {category.name}
                        </span>
                        <div className="flex items-center gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-5 w-5 p-0"
                            onClick={() => handleCreateCharacter(category.id)}
                            title="新建角色"
                          >
                            <UserPlus className="h-3 w-3" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-5 w-5 p-0"
                            onClick={() => handleEditCategoryName(category.id, category.name)}
                            title="编辑分类"
                          >
                            <Edit className="h-3 w-3" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-5 w-5 p-0"
                            onClick={() => handleDeleteCategory(category.id)}
                            title="删除分类"
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        </div>
                      </>
                    )}
                  </div>

                  {/* 角色列表 */}
                  {category.characters.map(character => (
                    <div
                      key={character.id}
                      className={`
                        flex items-center justify-between px-2 py-1.5 rounded cursor-pointer
                        hover:bg-gray-100 transition-colors
                        ${selectedCharacter?.id === character.id ? 'bg-blue-50' : ''}
                      `}
                      onClick={() => handleSelectCharacter(character)}
                    >
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <User className="h-3.5 w-3.5 text-gray-400 flex-shrink-0" />
                        <span className="text-xs truncate">{character.name}</span>
                        {/* 数据来源标记 */}
                        {character.source !== 'user' && (
                          <Tag className="h-3 w-3 text-blue-500 flex-shrink-0" title={character.source} />
                        )}
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-5 w-5 p-0 opacity-0 group-hover:opacity-100"
                        onClick={(e) => {
                          e.stopPropagation()
                          handleDeleteCharacter(character)
                        }}
                        title="删除角色"
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </div>
                  ))}

                  {category.characters.length === 0 && (
                    <div className="px-2 py-2 text-xs text-gray-400 text-center">
                      暂无角色
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </ScrollArea>
      </div>
    </>
  )
}
