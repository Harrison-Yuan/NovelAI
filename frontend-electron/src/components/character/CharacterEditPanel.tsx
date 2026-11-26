/**
 * 角色编辑面板
 * 显示在角色列表左侧，用于编辑角色详细信息
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Lightbulb, ChevronLeft, Sparkles } from 'lucide-react'
import type { Character } from './CharacterPanel'
import { getCharacterChapters, type MentionedChapter } from '@/api/character.api'
import { CharacterRelationshipsSection } from './CharacterRelationshipsSection'
import { QuickNameDialog } from '@/components/dialogs/QuickNameDialog'
import { confirmDialog } from '@/components/ui/feedback'
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
} from '@/components/bible/AdoptionMark'
import type { EntryAdoption } from '@/lib/entryAdoption'

/**
 * 旧文件里存过的 Alive / Deceased / Missing 与现在盘上的 active / dead / missing 对齐。
 * 两套词汇并存时，同一个角色会在下拉里显示成"未选"—— 作者会以为状态丢了。
 */
const STATUS_ALIASES: Record<string, string> = {
  Alive: 'active',
  alive: 'active',
  Deceased: 'dead',
  deceased: 'dead',
  Missing: 'missing',
  missing: 'missing',
}

function canonicalStatus(value?: string): string {
  if (!value) return ''
  return STATUS_ALIASES[value] ?? value
}

interface CharacterEditPanelProps {
  character: Character
  characters: Character[] // 所有角色列表，用于关系表里「对方」一栏的名字提示
  onClose?: () => void
  onSave: (character: Character) => void
  onFieldChange?: (characterId: string, field: string, value: string) => void
  /** 打完标回写这一条那一个字段（走 `POST /bible/entry/adoption`，与内容那条自动保存无关） */
  onAdoptionFlipped: (next: EntryAdoption) => void
  /**
   * 处置完一条改法之后**重读这一条**（走 `POST /bible/entry/proposal`）。
   * 这里不许由详情自己把 `proposed_edit` 本地置空：采纳换掉的是内容那几格，
   * 屏幕不跟着磁盘走，作者下一次自动保存就把旧版本写回盘上了。
   */
  onProposalResolved: () => void
}

export function CharacterEditPanel({
  character,
  characters,
  onClose,
  onFieldChange,
  onAdoptionFlipped,
  onProposalResolved,
}: CharacterEditPanelProps) {
  const [editedCharacter, setEditedCharacter] = useState<Character>(character)
  const [activeTab, setActiveTab] = useState<'info' | 'chapters' | 'relationships'>('info')
  const [mentionedChapters, setMentionedChapters] = useState<MentionedChapter[]>([])
  const [loadingChapters, setLoadingChapters] = useState(false)
  const [savingStatus, setSavingStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [showNameDialog, setShowNameDialog] = useState(false)
  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的character变化时，更新本地状态
  useEffect(() => {
    setEditedCharacter(character)
  }, [character])

  // 当切换到提及章节tab时，加载章节列表
  useEffect(() => {
    if (activeTab === 'chapters' && character.id) {
      loadMentionedChapters()
    }
  }, [activeTab, character.id])

  const loadMentionedChapters = async () => {
    console.log('开始加载提及章节, character.id:', character.id)
    setLoadingChapters(true)
    try {
      const result = await getCharacterChapters(character.id)
      console.log('API响应数据:', result)
      setMentionedChapters(result.items || [])
    } catch (error) {
      console.error('加载提及章节失败:', error)
      setMentionedChapters([])
    } finally {
      setLoadingChapters(false)
      console.log('加载完成')
    }
  }

  // 清理定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach((timer) => clearTimeout(timer))
    }
  }, [])

  // 实际保存函数
  const saveField = useCallback(
    async (field: string, value: string) => {
      if (!onFieldChange || !character.id) return

      try {
        setSavingStatus('saving')
        await onFieldChange(character.id, field, value)
        setSavingStatus('saved')

        // 2秒后恢复idle状态
        setTimeout(() => setSavingStatus('idle'), 2000)
      } catch (error) {
        console.error('保存失败:', error)
        setSavingStatus('idle')
      }
    },
    [character.id, onFieldChange]
  )

  // 防抖保存函数（输入时触发）
  const handleFieldChange = useCallback(
    (field: string, value: string) => {
      setEditedCharacter((prev) => ({ ...prev, [field]: value }))

      // 清除该字段的旧定时器
      if (debounceTimers.current[field]) {
        clearTimeout(debounceTimers.current[field])
      }

      // 设置新的防抖定时器（1.5秒后保存）
      debounceTimers.current[field] = setTimeout(() => {
        saveField(field, value)
      }, 1500)
    },
    [saveField]
  )

  // 失焦保存函数（立即保存）
  const handleFieldBlur = useCallback(
    (field: string, value: string) => {
      // 清除防抖定时器
      if (debounceTimers.current[field]) {
        clearTimeout(debounceTimers.current[field])
        delete debounceTimers.current[field]
      }

      // 立即保存
      saveField(field, value)
    },
    [saveField]
  )

  /**
   * 取名器选中：先关弹窗，再把名字填进名称输入框并**立刻落盘**。
   *
   * 不靠输入框的 blur：弹窗是从按钮打开的，作者选完名字不会再触发一次失焦；
   * 也不留防抖 —— 若之前正在改名，那条旧定时器会把选中的名字覆盖掉，先清掉它。
   */
  const handlePickName = useCallback(
    (name: string) => {
      setShowNameDialog(false)
      if (debounceTimers.current['name']) {
        clearTimeout(debounceTimers.current['name'])
        delete debounceTimers.current['name']
      }
      setEditedCharacter((prev) => ({ ...prev, name }))
      void saveField('name', name)
    },
    [saveField]
  )

  /**
   * 角色身份：点一枚就立刻落盘（它不是边打字边改的文本）。
   *
   * 标「主角」会把原来那位降成「主要」（后端保证一本书只有一个），
   * 所以换人之前先问一句 —— 否则作者会在列表里发现另一个人的主角徽标自己没了。
   */
  const chooseRole = useCallback(
    async (next: string) => {
      if ((editedCharacter.role ?? '') === next) return
      if (next === '主角') {
        const current = characters.find((item) => item.id !== character.id && item.role === '主角')
        if (current) {
          const ok = await confirmDialog({
            title: '换一个主角？',
            message: `《${current.name}》现在是主角。把《${editedCharacter.name}》标成主角之后，ta 会降为「主要」。`,
            confirmText: '换成 ta',
          })
          if (!ok) return
        }
      }
      setEditedCharacter((prev) => ({ ...prev, role: next }))
      void saveField('role', next)
    },
    [characters, character.id, editedCharacter.name, editedCharacter.role, saveField]
  )

  return (
    <div className="flex-1 min-w-0 bg-paper-card border-r border-line-1 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none border-b border-line-1">
        <div className="h-12 px-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            {onClose && (
              <button
                onClick={onClose}
                className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
                title="返回列表"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            )}
            <h2 className="text-[13px] font-semibold text-ink-primary truncate">编辑角色</h2>
            {/* 保存状态提示 */}
            {savingStatus === 'saving' && (
              <span className="text-xs text-brand-500 flex items-center gap-1 shrink-0">
                <span className="inline-block w-3 h-3 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
                保存中...
              </span>
            )}
            {savingStatus === 'saved' && (
              <span className="text-xs text-success flex items-center gap-1 shrink-0">
                <span>✓</span>
                已保存
              </span>
            )}
          </div>
          {/* 这一条现在 agent 读不读得到：判据与措辞在 lib/entryAdoption，这里只摆出来 */}
          <div className="flex items-center gap-1 shrink-0">
            <AdoptionFlipButton
              grid="characters"
              entryId={character.id}
              adoption={character.adoption}
              onFlipped={onAdoptionFlipped}
            />
          </div>
        </div>

        {/* Tab 切换 */}
        <div className="flex border-t border-line-1">
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'info'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('info')}
          >
            角色信息
          </button>
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'chapters'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('chapters')}
          >
            提及章节
          </button>
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'relationships'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('relationships')}
          >
            关系
          </button>
        </div>
      </div>

      {/* 编辑表单 */}
      <div className="flex-1 overflow-auto p-4 space-y-4">
        {activeTab === 'info' ? (
          <>
            {/* 角色名称 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">角色名称</label>
              <div className="flex items-center gap-2">
                <Input
                  className="flex-1"
                  value={editedCharacter.name}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                    handleFieldChange('name', e.target.value)
                  }
                  onBlur={(e: React.FocusEvent<HTMLInputElement>) =>
                    handleFieldBlur('name', e.target.value)
                  }
                  placeholder="输入角色名称"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="shrink-0 gap-1 text-xs"
                  onClick={() => setShowNameDialog(true)}
                  title="打开取名器，选中即填入"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  取名
                </Button>
              </div>
              {/* 「会自动更新提及关系」是一句吹了没兑现的话（原名如此）：
                  提及章节读的是条目上的 `origin_chapters`（章号，与名字无关，本来就不用更新），
                  而别人关系表里的 `target` 存的是**名字字符串** —— 改名既不更新它，
                  也不该更新（旧名字在别人嘴里指谁，全链没有一处能确定）。
                  真会发生的是：旧名字当场变成一个没档案的 ghost。那一句由后端在改名回执里
                  数出来（`characters_new.update_character_field` 的 `notice`），这里不重述。 */}
              <p className="text-xs text-ink-secondary mt-1 flex items-center gap-1">
                <Lightbulb className="h-3 w-3" />
                改名不动章节正文，也不动别人写给 ta 的关系
              </p>
              {/* 这一条现在 agent 读不读得到：判据与措辞在 lib/entryAdoption，这里只摆出来 */}
              <p className="text-[11px] mt-1">
                <AdoptionStateLine adoption={character.adoption} />
              </p>
              {/* 这一条上挂着的改法：先说改哪几格、改成什么、为什么，然后才是那两枚按钮 */}
              <div className="mt-1.5">
                <ProposalDecision
                  grid="characters"
                  entryId={character.id}
                  proposal={character.proposed_edit}
                  onResolved={onProposalResolved}
                />
              </div>
            </div>

            {/* 一句话定位：界面上的主输入，落 description 那一格 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">
                一句话定位
              </label>
              <textarea
                value={editedCharacter.description || ''}
                onChange={(e) => handleFieldChange('description', e.target.value)}
                onBlur={(e) => handleFieldBlur('description', e.target.value)}
                placeholder="ta 是谁、想要什么、和谁绑在一起（一句话就够）"
                className="w-full min-h-[64px] rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40 resize-none"
              />
            </div>

            {/* 角色身份：一本书只能有一个主角，后端会把原来那个降成「主要」 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">角色身份</label>
              <div className="flex flex-wrap gap-1.5">
                {['主角', '主要', '配角', '龙套'].map((role) => {
                  const on = (editedCharacter.role ?? '') === role
                  return (
                    <button
                      key={role}
                      type="button"
                      onClick={() => void chooseRole(on ? '' : role)}
                      className={`px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                        on
                          ? 'border-brand-500 bg-brand-300/30 text-brand-500'
                          : 'border-line-1 bg-surface-1 text-ink-secondary hover:text-ink-primary'
                      }`}
                      title={on ? '再点一次取消标注' : `标成「${role}」`}
                    >
                      {role}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* 当前状态：盘上统一 active / dead / missing / inactive，这里只换显示的词 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">当前状态</label>
              <select
                value={canonicalStatus(editedCharacter.status)}
                onChange={(e) => {
                  setEditedCharacter((prev) => ({ ...prev, status: e.target.value }))
                  void saveField('status', e.target.value)
                }}
                className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
              >
                <option value="">未选</option>
                <option value="active">在世</option>
                <option value="dead">已故</option>
                <option value="missing">失踪</option>
                <option value="inactive">未定</option>
              </select>
            </div>

            {/* 细节默认收起：首屏只留"这人是谁"，写小角色时不必先看见四口空井 */}
            <details className="rounded-lg border border-line-1 bg-surface-1">
              <summary className="cursor-pointer select-none px-3 py-2 text-xs font-medium text-ink-secondary hover:text-ink-primary">
                外貌、性格、背景（可以留空）
              </summary>
              <div className="space-y-3 px-3 pb-3">
                <div>
                  <label className="block text-xs font-medium text-ink-primary mb-1.5">外貌</label>
                  <textarea
                    value={editedCharacter.appearance || ''}
                    onChange={(e) => handleFieldChange('appearance', e.target.value)}
                    onBlur={(e) => handleFieldBlur('appearance', e.target.value)}
                    placeholder="长相、穿着、说话方式、标志性动作"
                    className="w-full min-h-[72px] rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40 resize-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-primary mb-1.5">性格</label>
                  <textarea
                    value={editedCharacter.personality || ''}
                    onChange={(e) => handleFieldChange('personality', e.target.value)}
                    onBlur={(e) => handleFieldBlur('personality', e.target.value)}
                    placeholder="性格特点、行为习惯、遇事怎么选"
                    className="w-full min-h-[72px] rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40 resize-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-primary mb-1.5">背景</label>
                  <textarea
                    value={editedCharacter.background || ''}
                    onChange={(e) => handleFieldChange('background', e.target.value)}
                    onBlur={(e) => handleFieldBlur('background', e.target.value)}
                    placeholder="来历、经历、动机、藏着什么秘密"
                    className="w-full min-h-[72px] rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40 resize-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink-primary mb-1.5">其他</label>
                  <textarea
                    value={editedCharacter.other || ''}
                    onChange={(e) => handleFieldChange('other', e.target.value)}
                    onBlur={(e) => handleFieldBlur('other', e.target.value)}
                    placeholder="其他补充信息"
                    className="w-full min-h-[72px] rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40 resize-none"
                  />
                </div>
              </div>
            </details>
          </>
        ) : activeTab === 'chapters' ? (
          <div className="space-y-2">
            <p className="text-xs text-ink-secondary mb-3">该角色出现的章节列表（自动检测）</p>

            {loadingChapters ? (
              <div className="text-xs text-ink-tertiary text-center py-8">加载中...</div>
            ) : mentionedChapters.length === 0 ? (
              <div className="text-xs text-ink-tertiary text-center py-8">暂无提及章节</div>
            ) : (
              <div className="space-y-1">
                {mentionedChapters.map((chapter) => (
                  <div
                    key={chapter.id}
                    className="px-3 py-2 text-xs bg-surface-2 hover:bg-surface-3 rounded cursor-pointer transition-colors"
                  >
                    <div className="font-medium text-ink-primary">{chapter.title}</div>
                    <div className="text-ink-secondary mt-0.5">第 {chapter.order} 章</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <CharacterRelationshipsSection
            characterId={character.id}
            knownNames={characters.map((c) => c.name)}
            protagonistName={characters.find((c) => c.role === '主角')?.name}
            selfIsProtagonist={(editedCharacter.role ?? '') === '主角'}
            // 关系表把 pending 翻成 approved 之后要做的，与"处置完一条改法"是同一件事：
            // 重读这一条（父给的那枚回调就是它，见 CharacterPanel 的 `reloadCharacter`）。
            // 不在这里本地补那一格：详情草稿的其它格子还是进面板时读的旧值。
            onAdoptionFlipped={onProposalResolved}
          />
        )}
      </div>

      {/* 取名器：选中即关窗并填进上面的「角色名称」 */}
      <QuickNameDialog
        open={showNameDialog}
        onOpenChange={setShowNameDialog}
        onSelectName={handlePickName}
      />
    </div>
  )
}
