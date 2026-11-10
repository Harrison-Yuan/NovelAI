/**
 * 矛盾管理面板（世界圣经版）
 * 显示在编辑器右侧
 *
 * 与角色/设定/伏笔同为「圣经列表↔详情」：单栏切换（选中看详情，返回回列表），
 * 顶部按「状态」筛选。形态判据见 `lib/rightPanel.ts`，四面板统一规格见
 * `DESIGN_STANDARD.md` §10.5。
 *
 * 只有"列表 + 详情"一件事：矛盾条目来自圣经（用户手填或采纳 L1 候选），
 * 关系网与因果链是图谱投影的活儿（见关系图谱弹窗），这里不重复摆两个空壳页签。
 */

import { useState, useEffect } from 'react'
import { Search, Zap } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { AdoptionRowMark, ProposalRowBadge } from '@/components/bible/AdoptionMark'
import { getConflicts } from '@/api/conflict.api'
import { useNovelStore } from '@/stores/novel.store'
import type { Conflict } from '@/types/conflict.types'
import type { EntryAdoption } from '@/lib/entryAdoption'
import { ConflictDetail } from './ConflictDetail'
import { cn } from '@/lib/utils'

interface ConflictPanelProps {
  workId: string
}

// 状态筛选 Tab。与伏笔面板同一套：凡有「状态」字段的圣经面板都提供顶部筛选，
// 没有该字段的（角色/设定）就不摆 —— 这是内容驱动的差异，不是不统一。
const STATUS_FILTERS: { value: string; label: string }[] = [
  { value: '', label: '全部' },
  { value: 'planning', label: '计划中' },
  { value: 'ongoing', label: '进行中' },
  { value: 'escalating', label: '升级中' },
  { value: 'resolved', label: '已解决' },
]

// 获取矛盾类型标签
function getTypeLabel(type: string) {
  const labels: Record<string, string> = {
    internal: '内在矛盾',
    external: '外在矛盾',
    person_vs_person: '人与人的矛盾',
    person_vs_society: '人与社会的矛盾',
    person_vs_nature: '人与自然的矛盾',
    person_vs_self: '人与自我的矛盾',
  }
  return labels[type] || type
}

// 获取矛盾状态标签
function getStatusLabel(status: string) {
  const labels: Record<string, string> = {
    planning: '计划中',
    ongoing: '进行中',
    escalating: '升级中',
    resolved: '已解决',
  }
  return labels[status] || status
}

// 获取矛盾状态颜色（DESIGN_STANDARD.md 2.5 语义色 tokens）
function getStatusColor(status: string) {
  const colors: Record<string, string> = {
    planning: 'bg-surface-3 text-ink-secondary',
    ongoing: 'bg-brand-300/20 text-brand-500',
    escalating: 'bg-warning/10 text-warning',
    resolved: 'bg-success/10 text-success',
  }
  return colors[status] || 'bg-surface-3 text-ink-secondary'
}

export function ConflictPanel({ workId: _workId }: ConflictPanelProps) {
  const { lastOpenedProjectPath } = useNovelStore()
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [selectedConflict, setSelectedConflict] = useState<Conflict | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)

  const projectPath = lastOpenedProjectPath || ''

  // 加载矛盾列表（交回那一份读数：处置完一条改法之后要靠它把选中的那一条换成新的那份）
  const loadConflicts = async (): Promise<Conflict[]> => {
    if (!projectPath) return []
    try {
      setLoading(true)
      const result = await getConflicts(projectPath)
      const items = result.items || []
      setConflicts(items)
      return items
    } catch (error) {
      console.error('加载矛盾列表失败:', error)
      return []
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadConflicts()
    }
  }, [projectPath])

  // 过滤矛盾（搜索词 + 状态）
  const filteredConflicts = conflicts.filter((conflict) => {
    const q = searchQuery.toLowerCase()
    const matchSearch =
      conflict.name.toLowerCase().includes(q) || conflict.description?.toLowerCase().includes(q)
    return matchSearch && (!statusFilter || conflict.status === statusFilter)
  })

  /**
   * 打完标只回写那一条的 `adoption` 那一格（列表与详情都改：两处说的是同一个数）。
   * 不重拉整张列表 —— 后端一次一条，改的就是眼前这一格；重拉会把作者正在看的滚动位置弄丢。
   */
  const applyAdoption = (id: string, next: EntryAdoption) => {
    setConflicts((prev) => prev.map((c) => (c.id === id ? { ...c, adoption: next } : c)))
    setSelectedConflict((cur) => (cur && cur.id === id ? { ...cur, adoption: next } : cur))
  }

  /**
   * 处置完一条改法之后**重读这一条**（与上面那两行本地回写不是一回事）。
   *
   * 采纳会把矛盾那几格真的换成 AI 提的那一版，丢弃只清掉 `proposed_edit`：只在前端把那一格
   * 置空而留着旧的格子内容显示在屏幕上，屏幕与磁盘就各有一份稿子。
   * 矛盾这一格面板只有一条读路（`getConflicts` 那一张列表；`conflict.api.getConflict`
   * 这条单条读路面板从来没用过，这里不给它新开一个调用点），所以照面板既有的路子重拉列表，
   * 再把选中的那一条换成列表里新的那份。
   */
  const reloadConflict = async (id: string) => {
    const fresh = (await loadConflicts()).find((c) => c.id === id)
    if (!fresh) return
    setSelectedConflict((cur) => (cur && cur.id === id ? fresh : cur))
  }

  // 列表视图（单栏全宽；选中某条后由详情视图替换，与角色/设定/伏笔同一套）
  const renderList = () => (
    <div className="w-full bg-paper-card flex flex-col h-full">
      {/* 搜索框 + L1 候选 */}
      <div className="flex-none p-3 border-b border-line-1 space-y-2">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-tertiary" />
          <Input
            placeholder="搜索矛盾..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 h-8 text-xs"
          />
        </div>
        <BibleCandidates kind="conflicts" onAdopted={loadConflicts} />
      </div>

      {/* 矛盾列表 */}
      <ScrollArea className="flex-1">
        {loading ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">加载中...</div>
        ) : filteredConflicts.length === 0 ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">
            {searchQuery || statusFilter
              ? '未找到匹配的矛盾'
              : '还没有矛盾：在上方采纳 L1 候选即可建档'}
          </div>
        ) : (
          <div className="p-2 space-y-2">
            {filteredConflicts.map((conflict) => (
              <div
                key={conflict.id}
                className={cn(
                  'p-3 rounded-lg cursor-pointer transition-colors border',
                  selectedConflict?.id === conflict.id
                    ? 'bg-brand-300/20 border-brand-400'
                    : 'bg-paper-raised border-line-1 hover:bg-surface-2'
                )}
                onClick={() => setSelectedConflict(conflict)}
              >
                <div className="flex items-start justify-between gap-2 mb-2">
                  <h3 className="text-[13px] font-medium text-ink-primary truncate flex-1">
                    {conflict.name}
                  </h3>
                  <span className="text-[11px] px-1.5 py-0.5 bg-surface-3 text-ink-secondary rounded shrink-0">
                    {getTypeLabel(conflict.type)}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-[11px]">
                  <span
                    className={cn(
                      'px-1.5 py-0.5 rounded-md font-medium',
                      getStatusColor(conflict.status)
                    )}
                  >
                    {getStatusLabel(conflict.status)}
                  </span>
                  <span className="flex items-center gap-1 text-ink-tertiary">
                    <Zap className="w-3 h-3" />
                    {conflict.intensity}/10
                  </span>
                  {/* 行上只画徽标：这一行放不下"改哪一格、改成什么"，
                      定夺的动作住在详情里那一块（`ProposalDecision`） */}
                  <ProposalRowBadge grid="conflicts" proposal={conflict.proposed_edit} />
                  <AdoptionRowMark
                    grid="conflicts"
                    entryId={conflict.id}
                    adoption={conflict.adoption}
                    onFlipped={(next) => applyAdoption(conflict.id, next)}
                  />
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
      title="矛盾体系"
      icon={<Zap className="w-4 h-4" />}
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
          选中矛盾 → 全宽详情；返回 → 全宽矛盾列表 */}
      {selectedConflict ? (
        <ConflictDetail
          projectPath={projectPath}
          conflict={selectedConflict}
          onClose={() => setSelectedConflict(null)}
          onAdoptionFlipped={(next) => applyAdoption(selectedConflict.id, next)}
          onProposalResolved={() => reloadConflict(selectedConflict.id)}
          onDelete={() => {
            loadConflicts()
            setSelectedConflict(null)
          }}
        />
      ) : (
        renderList()
      )}
    </PanelShell>
  )
}
