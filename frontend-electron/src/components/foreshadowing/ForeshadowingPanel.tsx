/**
 * 伏笔管理面板（全新模块 - 使用世界圣经 API）
 *
 * 功能：
 * 1. 伏笔列表展示
 * 2. 伏笔创建/编辑/删除
 * 3. 埋下伏笔（章节、上下文）
 * 4. 提示/线索管理
 * 5. 伏笔状态管理
 * 6. 重要性标记
 *
 * 设计：对齐官网统一设计 tokens（DESIGN_STANDARD.md）——PanelShell 统一骨架 /
 * brand / ink / surface / line 色板，紧凑高密度信息布局。
 */

import { useState, useEffect } from 'react'
import {
  Plus,
  Search,
  Lightbulb,
  Clock,
  Trash2,
  CheckCircle,
  XCircle,
  GitBranch,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { foreshadowingApi } from '@/api/world-bible.api'
import { ForeshadowingEditor } from './ForeshadowingEditor'
import { AdoptionRowMark, ProposalRowBadge } from '@/components/bible/AdoptionMark'
import { chapterRef } from '@/lib/chapterRef'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'
import { useNovelStore } from '@/stores/novel.store'
import { cn } from '@/lib/utils'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'

// ==================== 类型定义 ====================

export interface Foreshadowing {
  id: string
  title: string
  description: string
  // 埋下那一章的**身份号**（`chapter_no`，删过章就有空洞），不是作者眼里的"第几章"。
  // 要念给作者看一律走 `lib/chapterRef`，不许就地拼"第N章"
  planted_at: number
  planted_context: string
  status: 'active' | 'resolved' | 'abandoned'
  importance: number
  hints: Array<{
    chapter: number
    content: string
  }>
  resolution?: string
  resolved_at?: number
  source: 'user' | 'l1_extracted' | 'agent'
  // 采纳态：与 `source` 是两条正交的轴（那说的是"这条哪来的"），判据在 lib/entryAdoption
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：判据与措辞同样只住 lib/entryAdoption；键名逐字跟后端那一格
  proposed_edit?: ProposalSlot
  created_at: string
  updated_at: string
}

interface ForeshadowingPanelProps {
  projectPath: string
}

// ==================== 常量与工具 ====================

// 状态筛选 Tab（面板内筛选）
const STATUS_FILTERS: { value: string; label: string }[] = [
  { value: '', label: '全部' },
  { value: 'active', label: '活跃' },
  { value: 'resolved', label: '已解决' },
]

// 获取状态标签
function getStatusLabel(status: string) {
  const labels: Record<string, string> = {
    active: '活跃',
    resolved: '已解决',
    abandoned: '已放弃',
  }
  return labels[status] || status
}

// 获取状态颜色（DESIGN_STANDARD.md 2.5 语义色 tokens）
const getStatusColor = (status: string) => {
  const colors: Record<string, string> = {
    active: 'bg-warning/10 text-warning', // warning：待处理/进行中
    resolved: 'bg-success/10 text-success', // success：已解决
    abandoned: 'bg-info/10 text-info', // info：已放弃
  }
  return colors[status] || 'bg-surface-3 text-ink-secondary'
}

// 获取状态图标
const getStatusIcon = (status: string) => {
  switch (status) {
    case 'active':
      return <Lightbulb className="h-4 w-4 text-warning" />
    case 'resolved':
      return <CheckCircle className="h-4 w-4 text-success" />
    case 'abandoned':
      return <XCircle className="h-4 w-4 text-info" />
    default:
      return <Lightbulb className="h-4 w-4 text-ink-tertiary" />
  }
}

// ==================== 主组件 ====================

export function ForeshadowingPanel({ projectPath }: ForeshadowingPanelProps) {
  const [foreshadowing, setForeshadowing] = useState<Foreshadowing[]>([])
  const [selectedForeshadowing, setSelectedForeshadowing] = useState<Foreshadowing | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [loading, setLoading] = useState(true)
  // 行上那句"第几章"要把身份号换算成 order，清单从 store 现取（不为此新发请求）
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)

  // 加载伏笔列表（交回那一份读数：处置完一条改法之后要靠它把选中的那一条换成新的那份）
  const loadForeshadowing = async (): Promise<Foreshadowing[]> => {
    try {
      setLoading(true)
      const response = await foreshadowingApi.getForeshadowing(
        projectPath,
        statusFilter || undefined
      )
      const items: Foreshadowing[] = response.data.foreshadowing || []
      setForeshadowing(items)

      // 不自动选中第一条：详情只在作者点选后出现，与角色/设定/矛盾同一个「列表优先」的开法
      // （见 DESIGN_STANDARD.md §10.5）。原先这里会把首条直接推进详情，四个面板里只有它和矛盾这样。

      console.log('✅ 加载了', items.length, '个伏笔')
      return items
    } catch (error) {
      console.error('❌ 加载伏笔列表失败:', error)
      return []
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadForeshadowing()
    }
  }, [projectPath, statusFilter])

  // 过滤伏笔
  const filteredForeshadowing: Foreshadowing[] = foreshadowing.filter(
    (item) =>
      item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.description?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  /** 打完标只回写那一条的 `adoption` 那一格（列表与详情共用同一份 foreshadowing 状态） */
  const applyAdoption = (id: string, next: EntryAdoption) => {
    setForeshadowing((prev) => prev.map((f) => (f.id === id ? { ...f, adoption: next } : f)))
    setSelectedForeshadowing((cur) => (cur && cur.id === id ? { ...cur, adoption: next } : cur))
  }

  /**
   * 处置完一条改法之后**重读这一条**（与上面那两行本地回写不是一回事）。
   *
   * 采纳会把伏笔那几格真的换成 AI 提的那一版，丢弃只清掉 `proposed_edit`：只在前端把那一格
   * 置空而留着旧的格子内容显示在屏幕上，屏幕与磁盘就各有一份稿子 —— 而这块编辑器带自动保存，
   * 作者下一次改动就把屏幕上那份旧稿写回盘上。
   * 伏笔这一格面板只有列表那一条读路（`foreshadowingApi` 没有单条 getter），
   * 所以照面板既有的路子重拉列表，再把选中的那一条换成列表里新的那份。
   */
  const reloadForeshadowing = async (id: string) => {
    const fresh = (await loadForeshadowing()).find((f) => f.id === id)
    if (!fresh) {
      // 重拉的是**当前筛选那一档**的列表，被选中的那条可能不在里面（作者筛着"已解决"看"活跃"那条）。
      // 这时屏幕上那份就是旧的：不本地置空、也不假装读到了 —— 说一句读不到，比演一个成功的样子诚实。
      console.warn(`重读伏笔 ${id} 没读到（它不在当前筛选那一档的列表里），屏幕上这一条还是旧读数`)
      return
    }
    setSelectedForeshadowing((cur) => (cur && cur.id === id ? fresh : cur))
  }

  // 处理创建伏笔
  const handleCreateForeshadowing = async () => {
    try {
      const response = await foreshadowingApi.createForeshadowing(projectPath, {
        title: '新伏笔',
        description: '',
        planted_at: 1,
        planted_context: '',
        importance: 5,
      })

      const newForeshadowing = response.data
      setForeshadowing([...foreshadowing, newForeshadowing])
      setSelectedForeshadowing(newForeshadowing)

      console.log('✅ 伏笔创建成功')
    } catch (error) {
      console.error('创建伏笔失败:', error)
      toast.error(`创建伏笔失败: ${error}`)
    }
  }

  // 处理删除伏笔
  const handleDeleteForeshadowing = async (item: Foreshadowing) => {
    const ok = await confirmDialog({
      title: '删除伏笔',
      message: `确定要删除伏笔「${item.title}」吗？删除后不可恢复。`,
      danger: true,
      confirmText: '删除',
    })
    if (!ok) return
    try {
      await foreshadowingApi.deleteForeshadowing(projectPath, item.id)

      setForeshadowing(foreshadowing.filter((f) => f.id !== item.id))
      if (selectedForeshadowing?.id === item.id) {
        setSelectedForeshadowing(null)
      }

      console.log('✅ 伏笔删除成功')
    } catch (error) {
      console.error('删除伏笔失败:', error)
      toast.error(`删除伏笔失败: ${error}`)
    }
  }

  // 处理字段更新
  const handleFieldChange = async (foreshadowingId: string, updates: Partial<Foreshadowing>) => {
    try {
      await foreshadowingApi.updateForeshadowing(projectPath, foreshadowingId, updates as any)

      // 更新本地状态
      setForeshadowing(
        foreshadowing.map((f) => (f.id === foreshadowingId ? { ...f, ...updates } : f))
      )

      if (selectedForeshadowing?.id === foreshadowingId) {
        setSelectedForeshadowing({ ...selectedForeshadowing, ...updates })
      }

      console.log(`✅ 伏笔已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  // 渲染重要性条
  const renderImportanceBar = (importance: number) => {
    const filled = Math.round((importance / 10) * 10)
    return (
      <div className="flex items-center gap-1">
        {Array.from({ length: 10 }).map((_, i) => (
          <div
            key={i}
            className={`w-1 h-3 rounded ${i < filled ? 'bg-warning' : 'bg-surface-3'}`}
          />
        ))}
        <span className="text-[11px] text-ink-tertiary ml-1">{importance}</span>
      </div>
    )
  }

  // 渲染伏笔列表（列表 ↔ 详情切换的列表视图，全宽铺满）
  const renderList = () => (
    <div className="w-full bg-paper-card flex flex-col h-full">
      {/* 搜索框 */}
      <div className="flex-none p-3 border-b border-line-1 space-y-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-ink-tertiary" />
          <Input
            type="text"
            placeholder="搜索伏笔..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 h-8 text-xs"
          />
        </div>
        <BibleCandidates kind="foreshadowing" onAdopted={loadForeshadowing} />
      </div>

      {/* 伏笔列表 */}
      <ScrollArea className="flex-1">
        {loading ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">加载中...</div>
        ) : filteredForeshadowing.length === 0 ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">暂无伏笔</div>
        ) : (
          <div className="p-2">
            {filteredForeshadowing.map((item: Foreshadowing) => (
              <div
                key={item.id}
                className={cn(
                  'group p-3 mb-2 rounded-lg cursor-pointer transition-colors border',
                  selectedForeshadowing?.id === item.id
                    ? 'bg-brand-300/20 border-brand-400'
                    : 'bg-paper-raised border-line-1 hover:bg-surface-2'
                )}
                onClick={() => setSelectedForeshadowing(item)}
              >
                {/* 伏笔标题 */}
                <div className="flex items-start justify-between mb-2">
                  <div className="flex items-center gap-2 flex-1 min-w-0">
                    {getStatusIcon(item.status)}
                    <h3 className="text-[13px] font-medium text-ink-primary truncate flex-1">
                      {item.title}
                    </h3>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-6 w-6 p-0 text-ink-tertiary hover:text-error opacity-0 group-hover:opacity-100"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleDeleteForeshadowing(item)
                    }}
                  >
                    <Trash2 className="h-3 w-3" />
                  </Button>
                </div>

                {/* 状态徽章 + 章节 */}
                <div className="flex items-center gap-2 mb-2">
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded-md font-medium ${getStatusColor(item.status)}`}
                  >
                    {getStatusLabel(item.status)}
                  </span>
                  <span className="text-[11px] text-ink-secondary">
                    {chapterRef(item.planted_at, chapters)}
                  </span>
                  <div className="ml-auto flex items-center gap-1.5">
                    {/* 行上只画徽标：这一行放不下"改哪一格、改成什么"，
                        定夺的动作住在详情里那一块（`ProposalDecision`） */}
                    <ProposalRowBadge grid="foreshadowing" proposal={item.proposed_edit} />
                    <AdoptionRowMark
                      grid="foreshadowing"
                      entryId={item.id}
                      adoption={item.adoption}
                      onFlipped={(next) => applyAdoption(item.id, next)}
                    />
                  </div>
                </div>

                {/* 重要性条 */}
                <div className="mb-2">{renderImportanceBar(item.importance)}</div>

                {/* 提示数量 */}
                <div className="flex items-center gap-1 text-[11px] text-ink-tertiary">
                  <Clock className="h-3 w-3" />
                  <span>{item.hints?.length || 0} 个提示</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </ScrollArea>
    </div>
  )

  return (
    <PanelShell
      title="伏笔"
      icon={<GitBranch className="w-4 h-4" />}
      actions={
        <Button
          size="sm"
          variant="outline"
          className="h-7 text-xs gap-1 px-2"
          onClick={handleCreateForeshadowing}
        >
          <Plus className="w-3.5 h-3.5" />
          新建
        </Button>
      }
      tabs={
        <div className="flex items-center gap-0.5">
          {STATUS_FILTERS.map((tab) => (
            <button
              key={tab.value || 'all'}
              onClick={() => setStatusFilter(tab.value)}
              className={cn(
                'px-2 py-1 text-[11px] rounded-md transition-colors',
                statusFilter === tab.value
                  ? 'text-brand-500 bg-brand-300/20 font-medium'
                  : 'text-ink-tertiary hover:text-ink-secondary'
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
      }
      contentClassName="p-0 space-y-0 h-full"
    >
      {/* 列表 ↔ 详情切换（单栏全宽，避免分栏挤压）：
          选中伏笔 → 全宽编辑详情；返回 → 全宽伏笔列表 */}
      {selectedForeshadowing ? (
        <ForeshadowingEditor
          foreshadowing={selectedForeshadowing}
          onClose={() => setSelectedForeshadowing(null)}
          onFieldChange={handleFieldChange}
          onAdoptionFlipped={(next) => applyAdoption(selectedForeshadowing.id, next)}
          onProposalResolved={() => reloadForeshadowing(selectedForeshadowing.id)}
        />
      ) : (
        renderList()
      )}
    </PanelShell>
  )
}
