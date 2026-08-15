/**
 * 角色管理面板
 * 显示在编辑器右侧，包含四个角色分类
 */

import { useState, useEffect } from 'react'
import {
  UserPlus,
  Search,
  User,
  FolderPlus,
  Edit,
  Trash2,
  Pencil,
  Lightbulb,
  Users,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { CharacterEditPanel } from './CharacterEditPanel'
import { ContextMenu } from '@/components/ui/context-menu'
import { useNovelStore } from '@/stores/novel.store'

// 角色分类数据类型
export interface CharacterCategory {
  id: string
  name: string
  order: number
}

// 角色数据类型
export interface Character {
  id: string
  name: string
  categoryId: string
  description?: string
  avatar?: string
  background?: string
  personality?: string
  appearance?: string
  other?: string
  relationship?: string // 与主角的关系
  status?: string // 当前状态
  chapterIds?: string[] // 出现的章节ID列表
}

interface CharacterPanelProps {
  workId: string // 当前作品ID
}

export function CharacterPanel({ workId }: CharacterPanelProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCharacter, setSelectedCharacter] = useState<Character | null>(null)
  const [editingCategoryId, setEditingCategoryId] = useState<string | null>(null)
  const [editingCategoryName, setEditingCategoryName] = useState('')

  // 右键菜单状态
  const [contextMenu, setContextMenu] = useState<{
    x: number
    y: number
    type: 'category' | 'character'
    data: CharacterCategory | Character
  } | null>(null)

  // 分类列表（从后端加载，不使用硬编码）
  const [categories, setCategories] = useState<CharacterCategory[]>([])

  // 角色列表
  const [characters, setCharacters] = useState<Character[]>([])
  const [loading, setLoading] = useState(true)

  // 组件挂载时自动选中第一个角色
  useEffect(() => {
    if (characters.length > 0 && !selectedCharacter) {
      handleSelectCharacter(characters[0])
    }
  }, [characters.length])

  // 组件卸载时清除选中的角色
  useEffect(() => {
    return () => {
      setSelectedCharacter(null)
    }
  }, [])

  // 加载分类和角色数据
  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true)

        // 1. 加载分类列表
        const { getCategories, createCategory } = await import('@/api/character.api')
        let categoriesResult = await getCategories(workId)

        // 如果没有分类，创建默认分类
        if (categoriesResult.length === 0) {
          console.log('📝 没有分类，创建默认分类...')
          const mainCategory = await createCategory({
            name: '主要角色',
            work_id: workId,
            order: 1,
          })
          const secondaryCategory = await createCategory({
            name: '次要角色',
            work_id: workId,
            order: 2,
          })
          categoriesResult = [mainCategory, secondaryCategory]
        }

        const loadedCategories: CharacterCategory[] = categoriesResult.map((cat) => ({
          id: cat.id,
          name: cat.name,
          order: cat.order,
        }))
        setCategories(loadedCategories)
        console.log('✅ 加载了', loadedCategories.length, '个分类')

        // 2. 使用统一 API 获取角色列表
        const { getCharacters } = await import('@/api/character.api')
        const result = await getCharacters(workId)

        console.log('📋 角色列表数据:', result)

        // 转换数据格式
        const loadedCharacters: Character[] = result.items.map((char) => ({
          id: char.id,
          name: char.name,
          categoryId: char.category_id || loadedCategories[0]?.id, // 使用刚加载的分类
          description: char.description,
          background: char.background,
          personality: char.personality,
          appearance: char.appearance,
          other: char.other,
          relationship: char.character_relationship,
          status: char.character_status,
          chapterIds: char.chapter_ids || [],
        }))

        setCharacters(loadedCharacters)
        console.log('✅ 加载了', loadedCharacters.length, '个角色')
      } catch (error) {
        console.error('❌ 加载数据失败:', error)
      } finally {
        setLoading(false)
      }
    }

    if (workId) {
      loadData()
    }
  }, [workId])

  // 过滤角色（只按搜索词过滤）
  const filteredCharacters = characters.filter((char) => {
    return char.name.toLowerCase().includes(searchQuery.toLowerCase())
  })

  // 按分类分组
  const groupedCharacters = categories.map((category) => ({
    ...category,
    characters: filteredCharacters.filter((char) => char.categoryId === category.id),
  }))

  // 处理新建分类
  const handleCreateCategory = async () => {
    try {
      // 调用API创建分类
      const { createCategory } = await import('@/api/character.api')
      const result = await createCategory({
        name: '新分类',
        work_id: workId,
        order: categories.length + 1,
      })

      // 添加到本地列表
      const newCategory: CharacterCategory = {
        id: result.id,
        name: result.name,
        order: result.order,
      }
      setCategories([...categories, newCategory])
      setEditingCategoryId(newCategory.id)
      setEditingCategoryName(newCategory.name)

      console.log('✅ 分类创建成功:', result)
    } catch (error) {
      const { getErrorMessage } = await import('@/utils/errorHandler')
      const errorMsg = getErrorMessage(error)
      console.error('创建分类失败:', errorMsg, error)
      alert(`创建分类失败: ${errorMsg}`)
    }
  }

  // 处理编辑分类名称
  const handleEditCategoryName = (categoryId: string, currentName: string) => {
    setEditingCategoryId(categoryId)
    setEditingCategoryName(currentName)
  }

  // 处理保存分类名称
  const handleSaveCategoryName = async () => {
    if (editingCategoryId && editingCategoryName.trim()) {
      try {
        const { updateCategory } = await import('@/api/character.api')
        await updateCategory(editingCategoryId, editingCategoryName.trim())

        setCategories(
          categories.map((cat) =>
            cat.id === editingCategoryId ? { ...cat, name: editingCategoryName.trim() } : cat
          )
        )
        console.log('✅ 分类名称更新成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('更新分类名称失败:', errorMsg, error)
        alert(`更新分类名称失败: ${errorMsg}`)
      }
    }
    setEditingCategoryId(null)
    setEditingCategoryName('')
  }

  // 处理删除分类
  const handleDeleteCategory = async (categoryId: string) => {
    // 检查分类下是否有角色
    const categoryCharacters = characters.filter((char) => char.categoryId === categoryId)
    if (categoryCharacters.length > 0) {
      alert(`该分类下还有 ${categoryCharacters.length} 个角色，无法删除`)
      return
    }

    const category = categories.find((cat) => cat.id === categoryId)
    if (window.confirm(`确定要删除分类「${category?.name}」吗？`)) {
      try {
        const { deleteCategory } = await import('@/api/character.api')
        await deleteCategory(categoryId)

        setCategories(categories.filter((cat) => cat.id !== categoryId))
        console.log('✅ 分类删除成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('删除分类失败:', errorMsg, error)
        alert(`删除分类失败: ${errorMsg}`)
      }
    }
  }

  // 处理新建角色
  const handleCreateCharacter = async (categoryId: string) => {
    try {
      // 调用API创建角色
      const { createCharacter } = await import('@/api/character.api')
      const result = await createCharacter({
        name: '新角色',
        work_id: workId,
        category_id: categoryId,
      })

      // 添加到本地列表
      const newCharacter: Character = {
        id: result.id,
        name: result.name,
        categoryId,
      }
      setCharacters([...characters, newCharacter])
      setSelectedCharacter(newCharacter)

      // 如果有当前打开的章节，刷新以更新角色列表（触发高亮）
      const { currentChapter, setCurrentChapter } = useNovelStore.getState()
      if (currentChapter) {
        const { projectApi } = await import('@/api/project.api')
        try {
          const response = await projectApi.getChapter(currentChapter.id)
          if (response.success && response.chapter) {
            setCurrentChapter({
              ...currentChapter,
              content: response.chapter.content || currentChapter.content,
            })
            console.log('✅ 已刷新章节，新角色高亮将自动应用')
          }
        } catch (error) {
          console.warn('刷新章节失败:', error)
        }
      }

      console.log('✅ 角色创建成功:', result)
    } catch (error) {
      const { getErrorMessage } = await import('@/utils/errorHandler')
      const errorMsg = getErrorMessage(error)
      console.error('创建角色失败:', errorMsg, error)
      alert(`创建角色失败: ${errorMsg}`)
    }
  }

  // 处理删除角色
  const handleDeleteCharacter = async (character: Character) => {
    if (window.confirm(`确定要删除角色「${character.name}」吗？`)) {
      try {
        const { deleteCharacter } = await import('@/api/character.api')
        await deleteCharacter(character.id)

        setCharacters(characters.filter((char) => char.id !== character.id))
        if (selectedCharacter?.id === character.id) {
          setSelectedCharacter(null)
        }

        // 前端动态高亮方案：删除角色后，重新加载章节会自动不显示该角色的高亮
        // 如果有当前打开的章节，刷新以更新角色列表
        const { currentChapter, setCurrentChapter } = useNovelStore.getState()
        if (currentChapter) {
          const { projectApi } = await import('@/api/project.api')
          try {
            const response = await projectApi.getChapter(currentChapter.id)
            if (response.success && response.chapter) {
              setCurrentChapter({
                ...currentChapter,
                content: response.chapter.content || currentChapter.content,
              })
              console.log('✅ 已刷新章节，角色高亮将自动更新')
            }
          } catch (error) {
            console.warn('刷新章节失败:', error)
          }
        }

        console.log('✅ 角色删除成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('删除角色失败:', errorMsg, error)
        alert(`删除角色失败: ${errorMsg}`)
      }
    }
  }

  // 处理选择角色（加载详情）
  const handleSelectCharacter = async (character: Character) => {
    try {
      const { getCharacter } = await import('@/api/character.api')
      const details = await getCharacter(character.id)

      // 合并详情数据
      const fullCharacter: Character = {
        ...character,
        description: details.description,
        personality: details.personality,
        background: details.background,
        appearance: details.appearance,
        other: details.other,
        relationship: details.relationship,
        status: details.status,
        chapterIds: details.chapter_ids || [],
      }

      setSelectedCharacter(fullCharacter)
      console.log('✅ 加载角色详情:', fullCharacter)
    } catch (error) {
      console.error('加载角色详情失败:', error)
      // 失败时仍然选中，但只有基本信息
      setSelectedCharacter(character)
    }
  }

  // 处理保存角色
  const handleSaveCharacter = (updatedCharacter: Character) => {
    setCharacters(
      characters.map((char) => (char.id === updatedCharacter.id ? updatedCharacter : char))
    )
  }

  // 处理字段自动保存
  const handleFieldChange = async (characterId: string, field: string, value: string) => {
    try {
      // 字段名映射：前端 -> 后端
      const fieldMapping: Record<string, string> = {
        relationship: 'character_relationship',
        status: 'character_status',
      }

      const backendField = fieldMapping[field] || field

      // 调用API更新字段
      const { updateCharacterField } = await import('@/api/character.api')
      await updateCharacterField(characterId, backendField, value)

      // 更新本地状态
      setCharacters(
        characters.map((char) => (char.id === characterId ? { ...char, [field]: value } : char))
      )

      console.log(`✅ 字段 ${field} 已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  return (
    <PanelShell
      title="角色"
      icon={<Users className="w-4 h-4" />}
      actions={
        <Button
          size="sm"
          variant="ghost"
          className="h-7 w-7 p-0"
          onClick={handleCreateCategory}
          title="新建分类"
        >
          <FolderPlus className="w-4 h-4" />
        </Button>
      }
      contentClassName="p-0 space-y-0 h-full"
    >
      <div className="flex w-full h-full min-h-0">
        {/* 角色编辑面板 - 有选中角色时显示 */}
        {selectedCharacter && (
          <CharacterEditPanel
            character={selectedCharacter}
            characters={characters}
            workId={workId}
            onClose={() => setSelectedCharacter(null)}
            onSave={handleSaveCharacter}
            onFieldChange={handleFieldChange}
          />
        )}

        {/* 角色列表面板 - 始终显示（固定宽度） */}
        <div className="w-[162px] bg-white dark:bg-[#1c1c1e] border-l border-line-1 flex flex-col h-full flex-shrink-0">
          {/* 头部 */}
          <div className="flex-none p-3 border-b border-line-1">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-[13px] font-semibold text-ink-primary">角色</h2>
            </div>

            {/* 搜索框 */}
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-tertiary" />
              <Input
                placeholder="搜索角色..."
                value={searchQuery}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                  setSearchQuery(e.target.value)
                }
                className="pl-9 h-8 text-xs"
              />
            </div>
          </div>

          {/* 角色列表 */}
          <ScrollArea className="flex-1">
            <div className="p-2 space-y-3">
              {loading ? (
                <div className="flex items-center justify-center py-8">
                  <div className="text-xs text-ink-secondary">加载中...</div>
                </div>
              ) : (
                groupedCharacters.map((category) => (
                  <div key={category.id} className="space-y-2">
                    {/* 分类标题 */}
                    <div
                      className="flex items-center justify-between px-2 py-2 cursor-pointer hover:bg-surface-2 rounded-md transition-colors"
                      onContextMenu={(e) => {
                        e.preventDefault()
                        setContextMenu({
                          x: e.clientX,
                          y: e.clientY,
                          type: 'category',
                          data: category,
                        })
                      }}
                    >
                      {editingCategoryId === category.id ? (
                        // 编辑模式
                        <Input
                          value={editingCategoryName}
                          onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                            setEditingCategoryName(e.target.value)
                          }
                          onBlur={handleSaveCategoryName}
                          onKeyDown={(e: React.KeyboardEvent<HTMLInputElement>) => {
                            // IME 组合态按 Enter 是上屏候选词，不触发保存
                            if (e.key === 'Enter' && !e.nativeEvent.isComposing)
                              handleSaveCategoryName()
                            if (e.key === 'Escape') {
                              setEditingCategoryId(null)
                              setEditingCategoryName('')
                            }
                          }}
                          autoFocus
                          className="h-6 text-xs px-2"
                          onClick={(e: React.MouseEvent) => e.stopPropagation()}
                        />
                      ) : (
                        // 显示模式
                        <div className="flex items-center gap-1.5 flex-1 min-h-[24px]">
                          <h3 className="text-xs font-medium text-ink-secondary">
                            {category.name}
                          </h3>
                          <span className="text-xs text-ink-tertiary">
                            ({category.characters.length})
                          </span>
                        </div>
                      )}
                    </div>

                    {/* 角色卡片 */}
                    <div className="space-y-1">
                      {category.characters.map((character) => (
                        <div
                          key={character.id}
                          className="flex items-center justify-between px-3 py-2 rounded-md hover:bg-surface-2 transition-colors cursor-pointer"
                          onClick={() => handleSelectCharacter(character)}
                          onContextMenu={(e) => {
                            e.preventDefault()
                            e.stopPropagation()
                            setContextMenu({
                              x: e.clientX,
                              y: e.clientY,
                              type: 'character',
                              data: character,
                            })
                          }}
                        >
                          {/* 角色名称 */}
                          <span className="text-xs text-ink-primary truncate">
                            {character.name}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}

              {/* 空状态 */}
              {filteredCharacters.length === 0 && (
                <div className="text-center py-8 px-4">
                  <User className="w-10 h-10 text-ink-tertiary mx-auto mb-2" />
                  <p className="text-xs text-ink-secondary mb-3">
                    {searchQuery ? '没有找到匹配的角色' : '还没有创建角色'}
                  </p>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={async () => {
                      if (categories.length === 0) {
                        // 没有分组时先创建默认分组
                        try {
                          const { createCategory } = await import('@/api/character.api')
                          const result = await createCategory({
                            name: '默认分组',
                            work_id: workId,
                            order: 1,
                          })
                          const newCategory: CharacterCategory = {
                            id: result.id,
                            name: result.name,
                            order: result.order,
                          }
                          setCategories([newCategory])
                          // 创建角色
                          handleCreateCharacter(newCategory.id)
                        } catch (error) {
                          console.error('创建默认分组失败:', error)
                        }
                      } else {
                        handleCreateCharacter(categories[0].id)
                      }
                    }}
                  >
                    <UserPlus className="w-3 h-3 mr-1" />
                    创建角色
                  </Button>
                </div>
              )}
            </div>
          </ScrollArea>

          {/* 底部提示 */}
          <div className="flex-none p-3 border-t border-line-1 bg-surface-2">
            <p className="text-xs text-ink-secondary text-center flex items-center justify-center gap-1">
              <Lightbulb className="h-3 w-3" />
              右键菜单管理分类和角色
            </p>
          </div>
        </div>

        {/* 右键菜单 */}
        {contextMenu && (
          <ContextMenu
            x={contextMenu.x}
            y={contextMenu.y}
            items={
              contextMenu.type === 'category'
                ? [
                    {
                      label: '重命名',
                      icon: <Pencil className="w-4 h-4" />,
                      onClick: () => {
                        const cat = contextMenu.data as CharacterCategory
                        handleEditCategoryName(cat.id, cat.name)
                      },
                    },
                    {
                      label: '新建角色',
                      icon: <UserPlus className="w-4 h-4" />,
                      onClick: () => {
                        const cat = contextMenu.data as CharacterCategory
                        handleCreateCharacter(cat.id)
                      },
                    },
                    {
                      label: '删除分类',
                      icon: <Trash2 className="w-4 h-4" />,
                      danger: true,
                      onClick: () => {
                        const cat = contextMenu.data as CharacterCategory
                        handleDeleteCategory(cat.id)
                      },
                    },
                  ]
                : [
                    {
                      label: '编辑',
                      icon: <Edit className="w-4 h-4" />,
                      onClick: () => {
                        const char = contextMenu.data as Character
                        setSelectedCharacter(char)
                      },
                    },
                    {
                      label: '删除',
                      icon: <Trash2 className="w-4 h-4" />,
                      danger: true,
                      onClick: () => {
                        const char = contextMenu.data as Character
                        handleDeleteCharacter(char)
                      },
                    },
                  ]
            }
            onClose={() => setContextMenu(null)}
          />
        )}
      </div>
    </PanelShell>
  )
}
