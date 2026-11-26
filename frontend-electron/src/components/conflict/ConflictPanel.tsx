/**
 * 矛盾管理面板（世界圣经版）
 * 显示在工具工作台里
 *
 * 与角色/设定/伏笔同为「圣经列表↔详情」：单栏切换（选中看详情，返回回列表），
 * 顶部按「状态」筛选。去处判据见 `lib/toolPanel.ts`，四面板统一规格见
 * `DESIGN_STANDARD.md` §10.5。
 *
 * v1.33 起这三扇门都开着：**建**（右上角「新建」→ 一张四格表单）、
 * **改**（详情里那五格，落盘手势与伏笔共用 `lib/useFieldAutosave`）、
 * **删**（行上与详情头部两枚垃圾桶 → `lib/conflictDelete` 那一个实现）。
 * 类型、状态、强度的取值表与措辞也只有一个产地 `lib/conflictFields.ts`：
 * 这一族以前在面板与详情各有一份表，而且两份已经不一样（同一条矛盾在两块屏幕上叫两个名字）。
 *
 * 只有"列表 + 详情"一件事：关系网与因果链归 `read_relationships` 工具与投影管，
 * 这里不重复摆两个空壳页签。
 */

import { useState, useEffect } from 'react'
import { Search, Trash2, Zap, Plus } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { AdoptionRowMark, ProposalRowBadge } from '@/components/bible/AdoptionMark'
import { createConflict, getConflicts, updateConflict } from '@/api/conflict.api'
import { confirmAndDeleteConflict } from '@/lib/conflictDelete'
import {
  CONFLICT_STATUS_FILTERS,
  conflictStatusLabel,
  conflictStatusColor,
  conflictTypeLabel,
} from '@/lib/conflictFields'
import { useNovelStore } from '@/stores/novel.store'
import type { Conflict } from '@/types/conflict.types'
import type { CreateConflictRequest, UpdateConflictRequest } from '@/types/conflict.types'
import type { EntryAdoption } from '@/lib/entryAdoption'
import { ConflictCreateForm } from './ConflictCreateForm'
import { ConflictDetail } from './ConflictDetail'
import { cn } from '@/lib/utils'

interface ConflictPanelProps {
  workId: string
}

export function ConflictPanel({ workId: _workId }: ConflictPanelProps) {
  const { lastOpenedProjectPath } = useNovelStore()
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [selectedConflict, setSelectedConflict] = useState<Conflict | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  // 「新建」那张表单：一条空条目不该因为作者开了这扇门就落在盘上，所以表单不发请求、
  // 只有他按下「创建」才送那四格出去。
  const [creating, setCreating] = useState(false)
  // 候选区那句「N 条已收录」是它自己挂载时算的一次读数。它与"圣经里有没有同名"是现算的，
  // 所以**删掉、新建、改名**三件事都得让它重拉一次 —— 不跟着动就对着一个空位说假话。
  const [candidatesReload, setCandidatesReload] = useState(0)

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

  /**
   * 建一条矛盾。建成之后切进详情让作者接着改其余格子（名字这一格他已经填过了）。
   *
   * 返回 `false` 时表单留在原地（同名被拒时他要改的就是那个名字），
   * 后端那句原话由响应拦截器 toast 出来，这里不再叠一句。
   */
  const handleCreate = async (draft: CreateConflictRequest): Promise<boolean> => {
    try {
      const made = await createConflict(projectPath, draft)
      setConflicts((prev) => [...prev, made])
      setSelectedConflict(made)
      setCreating(false)
      // 新建同样会让候选区那句「已收录」当场变真（同名即已收录，它是现算的）
      setCandidatesReload((n) => n + 1)
      return true
    } catch (error) {
      console.error('创建矛盾失败:', error)
      return false
    }
  }

  /**
   * 改一格就落一格（`PUT /api/conflicts/{id}`，五格之外后端不接）。
   *
   * ⚠️ 本地那两行合并只在**保存成功之后**才做：失败时一个字段都不许多改，
   * 否则屏幕说"存好了"而盘上还是旧的那一条（拦截器已经把后端原话说出去了）。
   * ⚠️ `adoption` 只能从回执里拿：后端「手改即表态」会把它从 pending 翻成 approved，
   *   那是后端的一次动作，前端猜不出来、也不该猜（判据本体 `models.adopt_on_author_edit`）。
   */
  const handleFieldChange = async (id: string, updates: UpdateConflictRequest) => {
    const before = conflicts.find((c) => c.id === id)
    try {
      const fresh = await updateConflict(projectPath, id, updates)
      setConflicts((prev) => prev.map((c) => (c.id === id ? { ...c, ...updates } : c)))
      setSelectedConflict((cur) => (cur && cur.id === id ? { ...cur, ...updates } : cur))
      if (fresh && fresh.adoption !== undefined) applyAdoption(id, fresh.adoption ?? null)
      if (before && updates.name !== undefined && updates.name !== before.name) {
        // 改名会让候选区那句「已收录」跟着过期（它按名字现算），与删除同一个理由
        setCandidatesReload((n) => n + 1)
      }
    } catch (error) {
      console.error('保存矛盾失败:', error)
    }
  }

  /**
   * 删除那一条。确认框、那句「候选会回来」、失败都不改本地状态 —— 全部住在一个产地：
   * `lib/conflictDelete`（详情头部那枚走的是同一处，见 `ConflictDetail`）。
   *
   * 成功后**本地摘掉**而不是重拉整张列表：与 `applyAdoption` 同一个理由（重拉会把作者
   * 正在看的滚动位置弄丢），而"这一条没了"是这次动作唯一确定的事实。
   * 候选区那一格必须一起刷新 —— 它是另一份读数，不跟着动就会对着空位说「已收录」。
   */
  const handleDelete = async (conflict: Conflict) => {
    if (!(await confirmAndDeleteConflict(projectPath, conflict))) return
    setConflicts((prev) => prev.filter((c) => c.id !== conflict.id))
    setSelectedConflict((cur) => (cur && cur.id === conflict.id ? null : cur))
    setCandidatesReload((n) => n + 1)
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
        <BibleCandidates kind="conflicts" onAdopted={loadConflicts} reloadKey={candidatesReload} />
      </div>

      {/* 矛盾列表 */}
      <ScrollArea className="flex-1">
        {loading ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">加载中...</div>
        ) : filteredConflicts.length === 0 ? (
          <div className="p-4 text-center text-xs text-ink-tertiary">
            {searchQuery || statusFilter
              ? '未找到匹配的矛盾'
              : '还没有矛盾：点右上角「新建」自己写一条，或在上方采纳 L1 候选建档'}
          </div>
        ) : (
          <div className="p-2 space-y-2">
            {filteredConflicts.map((conflict) => (
              <div
                key={conflict.id}
                className={cn(
                  'group p-3 rounded-lg cursor-pointer transition-colors border',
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
                  <div className="flex items-center gap-1 shrink-0">
                    <span className="text-[11px] px-1.5 py-0.5 bg-surface-3 text-ink-secondary rounded shrink-0">
                      {conflictTypeLabel(conflict.type)}
                    </span>
                    {/* 就近删除（与伏笔面板同一形状：悬停才显形，不占行上的静默空间）。
                        确认与那句「候选会回来」不住在这里，住 `lib/conflictDelete` ——
                        详情头部那枚按钮弹的是同一句话，两份措辞迟早分家。 */}
                    <Button
                      variant="ghost"
                      size="sm"
                      title="删除矛盾"
                      className="h-6 w-6 p-0 text-ink-tertiary hover:text-error opacity-0 group-hover:opacity-100"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleDelete(conflict)
                      }}
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-[11px]">
                  <span
                    className={cn(
                      'px-1.5 py-0.5 rounded-md font-medium',
                      conflictStatusColor(conflict.status)
                    )}
                  >
                    {conflictStatusLabel(conflict.status)}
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
      actions={
        <Button
          size="sm"
          variant="outline"
          className="h-7 text-xs gap-1 px-2"
          onClick={() => {
            setSelectedConflict(null)
            setCreating(true)
          }}
        >
          <Plus className="w-3.5 h-3.5" />
          新建
        </Button>
      }
      tabs={
        <div className="flex items-center gap-0.5">
          {CONFLICT_STATUS_FILTERS.map((tab) => (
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
      {/* 列表 ↔ 详情 ↔ 新建（单栏全宽，避免分栏挤压）：与伏笔面板同一套切换 */}
      {selectedConflict ? (
        <ConflictDetail
          conflict={selectedConflict}
          onClose={() => setSelectedConflict(null)}
          onFieldChange={(updates) => handleFieldChange(selectedConflict.id, updates)}
          onAdoptionFlipped={(next) => applyAdoption(selectedConflict.id, next)}
          onProposalResolved={() => reloadConflict(selectedConflict.id)}
          onRequestDelete={() => handleDelete(selectedConflict)}
        />
      ) : creating ? (
        <ConflictCreateForm onClose={() => setCreating(false)} onCreate={handleCreate} />
      ) : (
        renderList()
      )}
    </PanelShell>
  )
}
