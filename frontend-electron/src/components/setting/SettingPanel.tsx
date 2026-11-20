/**
 * 设定管理面板
 * 显示在编辑器右侧，包含设定分组和设定列表
 */

import { useState, useEffect, useRef } from 'react'
import {
  BookOpen,
  FilePlus,
  Search,
  FileText,
  FolderPlus,
  Trash2,
  Pencil,
  ChevronRight,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { SettingEditPanel } from './SettingEditPanel'
import { AdoptionRowMark, ProposalRowBadge } from '@/components/bible/AdoptionMark'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'
import { ContextMenu } from '@/components/ui/context-menu'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'
import type { SettingDetail } from '@/api/setting.api'

// 设定分类数据类型
export interface SettingCategory {
  id: string
  name: string
  order: number
}

// 设定数据类型
export interface Setting {
  id: string
  name: string
  categoryId: string
  content?: string
  source_chapters?: number[]
  importance?: number
  // 采纳态：判据与措辞在 `lib/entryAdoption`。⚠️ 这一格在 API 那边叫 `worldbuilding`
  // （后端 `assets.ASSET_LABELS` 给它起的名字是「设定」），打标时要按那个键送。
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：判据与措辞同样只住 `lib/entryAdoption`；键名逐字跟后端那一格
  proposed_edit?: ProposalSlot
}

interface SettingPanelProps {
  workId?: string // 保留向后兼容，但不再使用
}

/**
 * 详情读数 → 面板那一行要跟着磁盘换掉的那几格（`proposed_edit` 也在其中）。
 *
 * 只有一个产地：`handleSelectSetting` 与 `reloadSetting` 搬的是同一批格子，各写一遍
 * 就会有一处漏（`adoption` 当年在手写投影里漏过一次，同一个形状）。
 */
function detailCells(details: SettingDetail): Partial<Setting> {
  return {
    content: details.content,
    source_chapters: details.source_chapters,
    importance: details.importance,
    adoption: details.adoption,
    proposed_edit: details.proposed_edit,
  }
}

export function SettingPanel(_props: SettingPanelProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedSetting, setSelectedSetting] = useState<Setting | null>(null)
  const [editingCategoryId, setEditingCategoryId] = useState<string | null>(null)
  const [editingCategoryName, setEditingCategoryName] = useState('')

  // 右键菜单状态
  const [contextMenu, setContextMenu] = useState<{
    x: number
    y: number
    type: 'category' | 'setting'
    data: SettingCategory | Setting
  } | null>(null)

  // 分类列表
  const [categories, setCategories] = useState<SettingCategory[]>([])

  // 设定列表
  const [settings, setSettings] = useState<Setting[]>([])
  const [loading, setLoading] = useState(true)
  const [collapsedCategories, setCollapsedCategories] = useState<Set<string>>(new Set())

  // 加载完成后默认折叠所有分类
  useEffect(() => {
    if (categories.length > 0) {
      setCollapsedCategories(new Set(categories.map((c) => c.id)))
    }
  }, [categories.length])

  // 组件卸载时清除选中的设定
  useEffect(() => {
    return () => {
      setSelectedSetting(null)
    }
  }, [])

  // 加载分类和设定数据
  // 采纳 L1 候选后要重新拉列表：loadData 定义在 effect 里，用 ref 指向最新那份
  const reloadRef = useRef<() => Promise<void>>(async () => {})
  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true)

        // 1. 加载分类列表（后端会自动创建默认分类）
        const { getSettingCategories } = await import('@/api/setting.api')
        const categoriesResult = await getSettingCategories()

        const loadedCategories: SettingCategory[] = categoriesResult.map((cat: any) => ({
          id: cat.id,
          name: cat.name,
          order: cat.order,
        }))
        setCategories(loadedCategories)
        console.log('✅ 加载了', loadedCategories.length, '个设定分类')

        // 2. 获取设定列表
        const { getSettings } = await import('@/api/setting.api')
        const result = await getSettings()

        console.log('📋 设定列表数据:', result)

        // 转换数据格式
        const loadedSettings: Setting[] = result.items.map((setting: any) => ({
          id: setting.id,
          name: setting.name,
          categoryId: setting.category_id || loadedCategories[0]?.id,
          parentName: setting.parent_name,
          content: setting.content,
          // 后端 `/api/settings/list` 交出这一格之前，面板上永远不会有待批标记
          adoption: setting.adoption,
          // 手写投影：这一格不一起搬过去，行上那枚「待采纳改法」就永远画不出来
          proposed_edit: setting.proposed_edit,
        }))

        setSettings(loadedSettings)
        console.log('✅ 加载了', loadedSettings.length, '个设定')
      } catch (error) {
        console.error('❌ 加载数据失败:', error)
      } finally {
        setLoading(false)
      }
    }

    reloadRef.current = loadData
    loadData()
  }, [])

  // 过滤设定（只按搜索词过滤）
  const filteredSettings = settings.filter((setting) => {
    return setting.name.toLowerCase().includes(searchQuery.toLowerCase())
  })

  // 按分类分组
  /** 打完标只回写那一条的 `adoption` 那一格（列表与详情共用同一份 settings 状态） */
  const applyAdoption = (id: string, next: EntryAdoption) => {
    setSettings((prev) => prev.map((s) => (s.id === id ? { ...s, adoption: next } : s)))
    setSelectedSetting((cur) => (cur && cur.id === id ? { ...cur, adoption: next } : cur))
  }

  /**
   * 处置完一条改法之后**重读这一条**（与上面那两行本地回写不是一回事）。
   *
   * 采纳会把设定那几格真的换成 AI 提的那一版，丢弃只清掉 `proposed_edit`：只在前端把那一格
   * 置空而留着旧的格子内容显示在屏幕上，屏幕与磁盘就各有一份稿子 —— 而这一格带自动保存，
   * 作者下一次改动会把屏幕上那份旧版本**写回盘上**。
   * 设定有单条读路（`setting.api.getSetting`），所以重读那一条、不重拉整张列表。
   */
  const reloadSetting = async (id: string) => {
    try {
      const { getSetting } = await import('@/api/setting.api')
      const cells = detailCells(await getSetting(id))
      setSettings((prev) => prev.map((s) => (s.id === id ? { ...s, ...cells } : s)))
      setSelectedSetting((cur) => (cur && cur.id === id ? { ...cur, ...cells } : cur))
    } catch (error) {
      console.error('重读设定失败:', error)
    }
  }

  const groupedSettings = categories.map((category) => ({
    ...category,
    settings: filteredSettings.filter((setting) => setting.categoryId === category.id),
  }))

  // 处理新建分类
  const handleCreateCategory = async () => {
    try {
      const { createSettingCategory } = await import('@/api/setting.api')
      const result = await createSettingCategory({
        name: '新分类',
        order: categories.length + 1,
      })

      const newCategory: SettingCategory = {
        id: result.id,
        name: result.name,
        order: result.order,
      }
      setCategories([...categories, newCategory])
      setEditingCategoryId(newCategory.id)
      setEditingCategoryName(newCategory.name)

      console.log('✅ 设定分类创建成功:', result)
    } catch (error) {
      const { getErrorMessage } = await import('@/utils/errorHandler')
      const errorMsg = getErrorMessage(error)
      console.error('创建设定分类失败:', errorMsg, error)
      toast.error(`创建设定分类失败: ${errorMsg}`)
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
        const { updateSettingCategory } = await import('@/api/setting.api')
        await updateSettingCategory(editingCategoryId, editingCategoryName.trim())

        setCategories(
          categories.map((cat) =>
            cat.id === editingCategoryId ? { ...cat, name: editingCategoryName.trim() } : cat
          )
        )
        console.log('✅ 设定分类名称更新成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('更新设定分类名称失败:', errorMsg, error)
        toast.error(`更新设定分类名称失败: ${errorMsg}`)
      }
    }
    setEditingCategoryId(null)
    setEditingCategoryName('')
  }

  // 处理删除分类
  const handleDeleteCategory = async (categoryId: string) => {
    const categorySettings = settings.filter((setting) => setting.categoryId === categoryId)
    if (categorySettings.length > 0) {
      toast.warning(`该分类下还有 ${categorySettings.length} 个设定，无法删除`)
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
        const { deleteSettingCategory } = await import('@/api/setting.api')
        await deleteSettingCategory(categoryId)

        setCategories(categories.filter((cat) => cat.id !== categoryId))
        console.log('✅ 设定分类删除成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('删除设定分类失败:', errorMsg, error)
        toast.error(`删除设定分类失败: ${errorMsg}`)
      }
    }
  }

  // 处理新建设定
  const handleCreateSetting = async (categoryId: string) => {
    try {
      const { createSetting } = await import('@/api/setting.api')
      const result = await createSetting({
        name: '新设定',
        category_id: categoryId,
      })

      const newSetting: Setting = {
        id: result.id,
        name: result.name,
        categoryId,
      }
      setSettings([...settings, newSetting])
      setSelectedSetting(newSetting)

      console.log('✅ 设定创建成功:', result)
    } catch (error) {
      const { getErrorMessage } = await import('@/utils/errorHandler')
      const errorMsg = getErrorMessage(error)
      console.error('创建设定失败:', errorMsg, error)
      toast.error(`创建设定失败: ${errorMsg}`)
    }
  }

  // 处理删除设定
  const handleDeleteSetting = async (setting: Setting) => {
    if (
      await confirmDialog({
        title: '删除设定',
        message: `确定要删除设定「${setting.name}」吗？`,
        danger: true,
      })
    ) {
      try {
        const { deleteSetting } = await import('@/api/setting.api')
        await deleteSetting(setting.id)

        setSettings(settings.filter((s) => s.id !== setting.id))
        if (selectedSetting?.id === setting.id) {
          setSelectedSetting(null)
        }

        console.log('✅ 设定删除成功')
      } catch (error) {
        const { getErrorMessage } = await import('@/utils/errorHandler')
        const errorMsg = getErrorMessage(error)
        console.error('删除设定失败:', errorMsg, error)
        toast.error(`删除设定失败: ${errorMsg}`)
      }
    }
  }

  // 处理选择设定（加载详情）
  const handleSelectSetting = async (setting: Setting) => {
    try {
      const { getSetting } = await import('@/api/setting.api')
      const details = await getSetting(setting.id)

      // 合并详情数据（要搬哪几格只有一个产地：`detailCells`）
      const fullSetting: Setting = { ...setting, ...detailCells(details) }

      setSelectedSetting(fullSetting)
      console.log('✅ 加载设定详情:', fullSetting)
    } catch (error) {
      console.error('加载设定详情失败:', error)
      setSelectedSetting(setting)
    }
  }

  // 处理字段自动保存
  const handleFieldChange = async (settingId: string, field: string, value: string) => {
    try {
      const { updateSettingField } = await import('@/api/setting.api')
      await updateSettingField(settingId, field, value)

      setSettings(settings.map((s) => (s.id === settingId ? { ...s, [field]: value } : s)))

      console.log(`✅ 字段 ${field} 已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  return (
    <PanelShell
      title="设定"
      icon={<BookOpen className="w-4 h-4" />}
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
      contentClassName="p-0 h-full"
    >
      {/* 列表 ↔ 详情切换（单栏全宽，避免分栏挤压）：
          选中设定 → 全宽编辑详情；返回 → 全宽设定列表 */}
      {selectedSetting ? (
        <SettingEditPanel
          setting={selectedSetting}
          onClose={() => setSelectedSetting(null)}
          onFieldChange={handleFieldChange}
          onAdoptionFlipped={(next) => applyAdoption(selectedSetting.id, next)}
          onProposalResolved={() => reloadSetting(selectedSetting.id)}
        />
      ) : (
        <div className="w-full bg-paper-card flex flex-col h-full">
          {/* 搜索框 + L1 候选 */}
          <div className="flex-none p-3 border-b border-line-1 space-y-2">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-tertiary" />
              <Input
                placeholder="搜索设定..."
                value={searchQuery}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                  setSearchQuery(e.target.value)
                }
                className="pl-9 h-8 text-xs"
              />
            </div>
            <BibleCandidates kind="concepts" onAdopted={() => reloadRef.current()} />
          </div>

          {/* 设定列表 */}
          <ScrollArea className="flex-1">
            <div className="p-2 space-y-3">
              {loading ? (
                <div className="flex items-center justify-center py-8">
                  <div className="text-xs text-ink-tertiary">加载中...</div>
                </div>
              ) : (
                groupedSettings.map((category) => (
                  <div key={category.id} className="space-y-2">
                    {/* 分类标题 */}
                    <div
                      className="flex items-center justify-between px-2 py-2 cursor-pointer hover:bg-surface-2 rounded-md transition-colors"
                      onClick={() => {
                        setCollapsedCategories((prev) => {
                          const next = new Set(prev)
                          if (next.has(category.id)) {
                            next.delete(category.id)
                          } else {
                            next.add(category.id)
                          }
                          return next
                        })
                      }}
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
                        <div className="flex items-center gap-1.5 flex-1 min-h-[24px]">
                          <ChevronRight
                            className={`w-3 h-3 text-ink-tertiary transition-transform ${!collapsedCategories.has(category.id) ? 'rotate-90' : ''}`}
                          />
                          <h3 className="text-xs font-semibold text-ink-secondary">
                            {category.name}
                          </h3>
                          <span className="text-xs text-ink-tertiary">
                            ({category.settings.length})
                          </span>
                        </div>
                      )}
                    </div>

                    {/* 设定卡片 - 只在展开时显示 */}
                    {!collapsedCategories.has(category.id) && (
                      <div className="space-y-1 pl-2">
                        {category.settings.map((setting) => (
                          <div
                            key={setting.id}
                            className="flex items-center justify-between px-3 py-2 rounded-md hover:bg-surface-2 transition-colors cursor-pointer"
                            onClick={() => handleSelectSetting(setting)}
                            onContextMenu={(e) => {
                              e.preventDefault()
                              e.stopPropagation()
                              setContextMenu({
                                x: e.clientX,
                                y: e.clientY,
                                type: 'setting',
                                data: setting,
                              })
                            }}
                          >
                            <span className="text-[13px] font-medium text-ink-primary truncate">
                              {setting.name}
                            </span>
                            <div className="flex items-center gap-1.5 shrink-0">
                              {/* 行上只画徽标：这一行放不下"改哪一格、改成什么"，
                                  定夺的动作住在详情里那一块（`ProposalDecision`） */}
                              <ProposalRowBadge
                                grid="worldbuilding"
                                proposal={setting.proposed_edit}
                              />
                              <AdoptionRowMark
                                grid="worldbuilding"
                                entryId={setting.id}
                                adoption={setting.adoption}
                                onFlipped={(next) => applyAdoption(setting.id, next)}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}

              {/* 空状态 */}
              {filteredSettings.length === 0 && !loading && (
                <div className="text-center py-8 px-4">
                  <FileText className="w-10 h-10 text-ink-tertiary opacity-30 mx-auto mb-2" />
                  <p className="text-xs text-ink-secondary mb-3">
                    {searchQuery ? '没有找到匹配的设定' : '还没有创建设定'}
                  </p>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={() => {
                      console.log('🔘 点击创建设定按钮, categories:', categories)
                      // 后端保证至少有默认分类，直接在第一个分类下创建设定
                      if (categories.length > 0) {
                        console.log('✅ 在分类下创建设定:', categories[0])
                        handleCreateSetting(categories[0].id)
                      } else {
                        console.error('❌ 没有可用的分类')
                        toast.error('加载分类失败，请刷新页面重试')
                      }
                    }}
                  >
                    <FilePlus className="w-3 h-3 mr-1" />
                    创建设定
                  </Button>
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
                      const cat = contextMenu.data as SettingCategory
                      handleEditCategoryName(cat.id, cat.name)
                    },
                  },
                  {
                    label: '新建设定',
                    icon: <FilePlus className="w-4 h-4" />,
                    onClick: () => {
                      const cat = contextMenu.data as SettingCategory
                      handleCreateSetting(cat.id)
                    },
                  },
                  {
                    label: '删除分类',
                    icon: <Trash2 className="w-4 h-4" />,
                    danger: true,
                    onClick: () => {
                      const cat = contextMenu.data as SettingCategory
                      handleDeleteCategory(cat.id)
                    },
                  },
                ]
              : [
                  {
                    label: '删除',
                    icon: <Trash2 className="w-4 h-4" />,
                    danger: true,
                    onClick: () => {
                      const setting = contextMenu.data as Setting
                      handleDeleteSetting(setting)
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
