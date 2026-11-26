/**
 * 角色管理面板
 * 显示在编辑器右侧，包含四个角色分类
 */

import { useState, useEffect, useRef } from 'react'
import { UserPlus, Search, User, FolderPlus, Edit, Trash2, Pencil, Users } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { AdoptionRowMark, ProposalRowBadge } from '@/components/bible/AdoptionMark'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'
import { CharacterEditPanel } from './CharacterEditPanel'
import type { CharacterDetail } from '@/api/character.api'
import { ContextMenu } from '@/components/ui/context-menu'
import { useNovelStore } from '@/stores/novel.store'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'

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
  /** 角色身份：主角 / 主要 / 配角 / 龙套；空 = 未标注 */
  role?: string
  status?: string // 当前状态（盘上统一存 active / dead / missing / inactive）
  // 采纳态：判据与措辞在 `lib/entryAdoption`（后端那条是 `models.is_adopted`）
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：判据与措辞同样只住 `lib/entryAdoption`；键名逐字跟后端那一格
  proposed_edit?: ProposalSlot
}

/**
 * 详情读数 → 面板那一行要跟着磁盘换掉的那几格。
 *
 * 只有一个产地：`handleSelectCharacter` 与 `reloadCharacter` 都要搬同一批格子，
 * 各写一遍就会有一处漏掉 `proposed_edit`（`adoption` 当年在手写投影里漏过一次，同一个形状）。
 */
function detailCells(details: CharacterDetail): Partial<Character> {
  return {
    description: details.description,
    personality: details.personality,
    background: details.background,
    appearance: details.appearance,
    other: details.other,
    role: details.role,
    status: details.status,
    adoption: details.adoption,
    proposed_edit: details.proposed_edit,
  }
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
  // 非空 = 那份角色文件我们**读不出来**。它与"还没有创建角色"是两件事，
  // 以前只有后者这一句话，于是坏文件在面板上长得和一本新书一模一样。
  const [unreadable, setUnreadable] = useState('')

  // 组件卸载时清除选中的角色
  useEffect(() => {
    return () => {
      setSelectedCharacter(null)
    }
  }, [])

  // 加载分类和角色数据
  // 采纳 L1 候选之后要把列表拉回来：loadData 定义在 effect 里，
  // 用一个 ref 指向最新那份，候选区就能直接触发重载（不必把整段搬出 effect）
  const reloadRef = useRef<() => Promise<void>>(async () => {})
  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true)

        // 1. 加载分类列表。默认分类与"合并同名重复"由后端保证（GET 读时自愈）——
        //    前端不再自己补种：在**读数据的副作用**里写盘，StrictMode 双挂载就会各写一份，
        //    重复还会被永久留存。这就是"老是出现重复的主要角色/次要角色"的成因。
        //    同类判据见 DESIGN_STANDARD.md §10.5 与后端 characters_new._ensure_default_categories。
        const { getCategories } = await import('@/api/character.api')
        const categoriesResult = await getCategories()

        const loadedCategories: CharacterCategory[] = categoriesResult.map((cat) => ({
          id: cat.id,
          name: cat.name,
          order: cat.order,
        }))
        setCategories(loadedCategories)
        console.log('✅ 加载了', loadedCategories.length, '个分类')

        // 2. 使用统一 API 获取角色列表
        const { getCharacters } = await import('@/api/character.api')
        const result = await getCharacters()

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
          role: char.role,
          status: char.character_status,
          adoption: char.adoption,
          // 手写投影：这一格不一起搬过去，行上那枚「待采纳改法」就永远画不出来
          proposed_edit: char.proposed_edit,
        }))

        setCharacters(loadedCharacters)
        setUnreadable(result.unreadable)
        console.log('✅ 加载了', loadedCharacters.length, '个角色')
      } catch (error) {
        // 只 console 的话，作者看到的是一片空白的"还没有创建角色"——
        // 那正是这一格要避免的第二种假话（加载失败 ≠ 没有角色）。
        console.error('❌ 加载数据失败:', error)
        const { toast } = await import('@/stores/toast.store')
        const { getErrorMessage } = await import('@/utils/errorHandler')
        toast.error(`角色列表没能加载出来：${getErrorMessage(error)}`)
      } finally {
        setLoading(false)
      }
    }

    reloadRef.current = loadData
    if (workId) {
      loadData()
    }
  }, [workId])

  // 过滤角色（只按搜索词过滤）
  const filteredCharacters = characters.filter((char) => {
    return char.name.toLowerCase().includes(searchQuery.toLowerCase())
  })

  // 按分类分组
  /** 打完标只回写那一条的 `adoption` 那一格（列表与详情共用同一份 characters 状态） */
  const applyAdoption = (id: string, next: EntryAdoption) => {
    setCharacters((prev) => prev.map((c) => (c.id === id ? { ...c, adoption: next } : c)))
    setSelectedCharacter((cur) => (cur && cur.id === id ? { ...cur, adoption: next } : cur))
  }

  /**
   * 处置完一条改法之后**重读这一条**（与上面那两行本地回写不是一回事）。
   *
   * 采纳会把角色那几格真的换成 AI 提的那一版，丢弃只清掉 `proposed_edit`：
   * 若在前端本地把那一格置空而留着旧的格子内容显示在屏幕上，屏幕与磁盘就各有一份稿子
   * （作者接下来那一次自动保存会把他正看着的旧版**写回盘上**）。
   * 角色有单条读路（`character.api.getCharacter` = 后端 `_char_to_detail`，内容与 `proposed_edit` 都交），
   * 所以这里重读那一条、不重拉整张列表。
   */
  const reloadCharacter = async (id: string) => {
    try {
      const { getCharacter } = await import('@/api/character.api')
      const cells = detailCells(await getCharacter(id))
      setCharacters((prev) => prev.map((c) => (c.id === id ? { ...c, ...cells } : c)))
      setSelectedCharacter((cur) => (cur && cur.id === id ? { ...cur, ...cells } : cur))
    } catch (error) {
      console.error('重读角色失败:', error)
    }
  }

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
      toast.error(`创建分类失败: ${errorMsg}`)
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
        toast.error(`更新分类名称失败: ${errorMsg}`)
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
      toast.warning(`该分类下还有 ${categoryCharacters.length} 个角色，无法删除`)
      return
    }

    const category = categories.find((cat) => cat.id === categoryId)
    if (
      await confirmDialog({
        title: '删除分类',
        message: `确定要删除分类「${category?.name}」吗？`,
        danger: true,
      })
    ) {
      try {
        const { deleteCategory } = await import('@/api/character.api')
        await deleteCategory(categoryId)

        setCategories(categories.filter((cat) => cat.id !== categoryId))
        console.log('✅ 分类删除成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('删除分类失败:', errorMsg, error)
        toast.error(`删除分类失败: ${errorMsg}`)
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
      toast.error(`创建角色失败: ${errorMsg}`)
    }
  }

  // 处理删除角色
  const handleDeleteCharacter = async (character: Character) => {
    if (
      await confirmDialog({
        title: '删除角色',
        message: `确定要删除角色「${character.name}」吗？`,
        danger: true,
      })
    ) {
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
        toast.error(`删除角色失败: ${errorMsg}`)
      }
    }
  }

  // 处理选择角色（加载详情）
  const handleSelectCharacter = async (character: Character) => {
    try {
      const { getCharacter } = await import('@/api/character.api')
      const details = await getCharacter(character.id)

      // 合并详情数据（要搬哪几格只有一个产地：`detailCells`）
      const fullCharacter: Character = { ...character, ...detailCells(details) }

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
        status: 'character_status',
      }

      const backendField = fieldMapping[field] || field

      // 调用API更新字段
      const { updateCharacterField } = await import('@/api/character.api')
      const result = await updateCharacterField(characterId, backendField, value)

      // 更新本地状态
      setCharacters(
        characters.map((char) => (char.id === characterId ? { ...char, [field]: value } : char))
      )

      // 标主角会把原来那个主角降成「主要」（后端保证唯一）：那一行也得跟着换，
      // 否则列表上会同时亮两个「主角」徽标。
      if (field === 'role') await reloadRef.current()

      // 手改即表态（`models.adopt_on_author_edit`）：这一条刚从 pending 翻成 approved，
      // 徽标得跟着磁盘走。这里重读那一条而不是本地改那一格 —— 详情里那份草稿的其它格子
      // 是进面板时读的旧值，本地只补 adoption 会让 `CharacterEditPanel` 拿旧内容重置草稿。
      if (result.flipped) await reloadCharacter(characterId)

      // 改名留下的是**别人那一页**的旧名字：这里不替作者改（指代不确定），但必须说出来，
      // 否则他要等到某次 `read_relationships` 查不到人才发现关系还在、人没了。
      if (result.notice) toast.warning(result.notice)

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
          variant="outline"
          className="h-7 text-xs gap-1 px-2"
          onClick={handleCreateCategory}
          title="新建分类"
        >
          <FolderPlus className="w-3.5 h-3.5" />
          新建分类
        </Button>
      }
      contentClassName="p-0 space-y-0 h-full"
    >
      {/* 列表 ↔ 详情切换（单栏全宽，避免分栏挤压）：
          选中角色 → 全宽编辑详情；返回 → 全宽角色列表 */}
      {selectedCharacter ? (
        <CharacterEditPanel
          character={selectedCharacter}
          characters={characters}
          onClose={() => setSelectedCharacter(null)}
          onSave={handleSaveCharacter}
          onFieldChange={handleFieldChange}
          onAdoptionFlipped={(next) => applyAdoption(selectedCharacter.id, next)}
          onProposalResolved={() => reloadCharacter(selectedCharacter.id)}
        />
      ) : (
        <div className="w-full bg-paper-card flex flex-col h-full">
          {/* 搜索框 + L1 候选 */}
          <div className="flex-none p-3 border-b border-line-1 space-y-2">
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
            <BibleCandidates kind="characters" onAdopted={() => reloadRef.current()} />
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
                          <h3 className="text-xs font-semibold text-ink-secondary">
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
                          {/* 角色名称（主角带一枚徽标：一本书只该有一个） */}
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className="text-[13px] font-medium text-ink-primary truncate">
                              {character.name}
                            </span>
                            {character.role === '主角' && (
                              <span className="text-[10px] leading-none px-1.5 py-0.5 rounded-sm bg-brand-300/40 text-brand-500 shrink-0">
                                主角
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {/* 行上只画徽标：这一行放不下"改哪一格、改成什么"，
                                定夺的动作住在详情里那一块（`ProposalDecision`） */}
                            <ProposalRowBadge
                              grid="characters"
                              proposal={character.proposed_edit}
                            />
                            <AdoptionRowMark
                              grid="characters"
                              entryId={character.id}
                              adoption={character.adoption}
                              onFlipped={(next) => applyAdoption(character.id, next)}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}

              {/* 空状态分三档，前两档过去被合成一句话。
                  "还没有创建角色"在角色文件坏掉时同样是屏幕上唯一的字，
                  作者据此得出的是"我的角色没了"，而真相是"我们对不上它的形状"
                  （`core/exceptions.py::AuthorAssetUnreadable` 记的那次实测的第二层）。 */}
              {filteredCharacters.length === 0 && (
                <div className="text-center py-8 px-4">
                  <User className="w-10 h-10 text-ink-tertiary opacity-30 mx-auto mb-2" />
                  <p
                    className={`text-xs mb-3 whitespace-pre-line ${
                      unreadable ? 'text-amber-500' : 'text-ink-secondary'
                    }`}
                  >
                    {unreadable
                      ? `角色文件读不懂（${unreadable}），所以这里看着是空的。\n` +
                        '文件一个字没动，角色没有丢 —— 是系统对不上它的形状。'
                      : searchQuery
                        ? '没有找到匹配的角色'
                        : '还没有创建角色'}
                  </p>
                  {/* 读不懂时不递这把按钮：新建会走到 save_module，而它正拦着这次写
                      （manager.py:266）—— 给了就是一句兑现不了的邀请。 */}
                  {!unreadable && (
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs"
                      onClick={() => {
                        // 后端保证至少两条默认分类（GET 读时自愈），这里直接挂到第一个分类下
                        if (categories[0]) handleCreateCharacter(categories[0].id)
                      }}
                    >
                      <UserPlus className="w-3 h-3 mr-1" />
                      创建角色
                    </Button>
                  )}
                </div>
              )}
            </div>
          </ScrollArea>
        </div>
      )}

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
    </PanelShell>
  )
}
