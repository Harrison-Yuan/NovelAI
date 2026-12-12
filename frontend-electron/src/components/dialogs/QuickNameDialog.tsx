/**
 * 快速取名对话框
 *
 * 配置驱动（`QuickNameDialog.config.ts`）：分类、字段、词库都在那边，这里只画与接线。
 *
 * 2026-11-26 这一口修掉的四类形状（都在"界面替系统说了假话"这一族）：
 * ① **示例不许演成结果**：旧版把 18 个词重复四遍铺成"75 个名字"，且生成失败时
 *    静默把硬编码示例塞回列表 —— 作者以为那 30 个是按他的灵感生成的。
 *    现在列表**自带出身**（`sample` = 本地示例、`ai` = 刚生成的），头部一句话写明；
 *    失败**不动列表**，红话留在原地并给重试。
 * ② **过期响应不许落地**：生成中切分类，旧请求的回复会盖掉新分类的列表。
 *    每个请求带序号，落地前先对号（切分类也让号作废）。
 * ③ **姓氏的三处说法要一致**：placeholder 说"仅支持汉字"却不拦、计数写 `/ 8`
 *    而 maxLength 是 20 —— 现在按位置定上限（中国 2 字：单姓 1、复姓 2；其余 8），
 *    输入即过滤非汉字，后端的校验与它逐字同规（`name_generator.py`）。
 * ④ **名字必须是按钮**：旧版是 `<span onClick>` —— Tab 到不了、Enter 按不动，
 *    键盘作者一个名字都选不了。
 */

import { useCallback, useRef, useState } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { nameApi } from '@/api/name.api'
import {
  CATEGORY_CONFIGS,
  COMMON_OPTIONS,
  getCategoryConfig,
  getRandomSuffixOptions,
  getSampleNames,
  type CategoryId,
} from './QuickNameDialog.config'

interface QuickNameDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onSelectName: (name: string) => void
}

/** 右侧列表的**出身**：`sample` 是本地词库拼的示例，`ai` 是刚生成的结果。界面上要说清是哪一种。
 *  列表**不需要记分类** —— 切分类那一次事件里就换成了新分类的示例，在飞的旧回复又被序号挡掉。 */
type NameList = { kind: 'sample' | 'ai'; names: string[] }

/** 姓氏上限按位置定：中国单姓 1 字、复姓 2 字；西方/日本的姓氏库最长 7 字（音译），给到 8。 */
const SURNAME_LIMIT: Record<string, number> = { 中国: 2, 西方: 8, 日本: 8 }

function apiDetail(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' && detail ? detail : fallback
}

export function QuickNameDialog({ open, onOpenChange, onSelectName }: QuickNameDialogProps) {
  const [selectedCategory, setSelectedCategory] = useState<CategoryId>('character')

  const initialConfig = getCategoryConfig('character')
  const [fieldValues, setFieldValues] = useState({
    location: '中国',
    gender: '不限',
    wordCount: '不限',
    surname: '',
    suffix: initialConfig.suffixField?.defaultValue || '',
    type: initialConfig.typeField?.defaultValue || '',
  })
  const [requirement, setRequirement] = useState('')
  const [list, setList] = useState<NameList>({
    kind: 'sample',
    names: getSampleNames('character'),
  })
  const [isGenerating, setIsGenerating] = useState(false)
  // 失败那句要**留在屏幕上**直到下一次动作：一闪而过的 toast 会被作者当成"没失败"
  const [failure, setFailure] = useState('')
  /** 请求序号：切分类、再点生成都会让它前进；慢回来的旧回复对不上号就丢弃。 */
  const requestSeq = useRef(0)

  const currentConfig = getCategoryConfig(selectedCategory)

  const updateField = (field: string, value: string) => {
    setFieldValues((prev) => ({ ...prev, [field]: value }))
  }

  const handleCategoryChange = (categoryId: CategoryId) => {
    setSelectedCategory(categoryId)
    const config = getCategoryConfig(categoryId)

    // 切换分类时重置所有字段为默认值，避免参数相互影响
    setFieldValues({
      location: '中国',
      gender: '不限',
      wordCount: '不限',
      surname: '',
      suffix: config.suffixField?.defaultValue || '',
      type: config.typeField?.defaultValue || '',
    })
    setRequirement('')
    setFailure('')
    // 在飞的生成作废（回复落地时序号对不上会被丢掉），并立刻给这一分类的示例
    requestSeq.current += 1
    setIsGenerating(false)
    setList({ kind: 'sample', names: getSampleNames(categoryId) })
  }

  /** 换位置：姓氏按新位置的上限当场收口。否则界面写着「最多 2 字」而框里躺着 4 字，
   *  作者要点一次生成才会撞回后端的 422 —— 那是把一句说假话的状态留在屏幕上。 */
  const handleLocationChange = (location: string) => {
    const limit = SURNAME_LIMIT[location] ?? 8
    setFieldValues((prev) => ({ ...prev, location, surname: prev.surname.slice(0, limit) }))
    setFailure('')
  }

  const handleRandomSurname = async (surnameType: 'single' | 'double') => {
    setFailure('')
    try {
      const surname = await nameApi.getRandomSurname({
        location: fieldValues.location,
        surname_type: surnameType,
      })
      updateField('surname', surname)
    } catch (error) {
      // 这一格失败只影响姓氏：念出来，别演成"按了没反应"
      setFailure(
        `随机姓氏没取到：${apiDetail(error, '后端没答上来')}。姓氏框保持原样，可以再按一次。`
      )
    }
  }

  const handleRandomSuffix = () => {
    const options = getRandomSuffixOptions(currentConfig, fieldValues.type)
    if (options.length > 0) {
      const randomSuffix = options[Math.floor(Math.random() * options.length)]
      updateField('suffix', randomSuffix)
    }
  }

  const handleGenerateName = useCallback(async () => {
    const seq = ++requestSeq.current
    const category = selectedCategory
    setIsGenerating(true)
    setFailure('')
    try {
      const names = await nameApi.generateNames({
        category,
        location: fieldValues.location,
        gender: fieldValues.gender,
        word_count: fieldValues.wordCount,
        surname: fieldValues.surname,
        suffix: fieldValues.suffix,
        skill_type: category === 'skill' ? fieldValues.type : undefined,
        equipment_type: category === 'equipment' ? fieldValues.type : undefined,
        monster_type: category === 'monster' ? fieldValues.type : undefined,
        item_type: category === 'item' ? fieldValues.type : undefined,
        requirement,
      })
      if (seq !== requestSeq.current) return // 过期回复：已经切了分类或又点了一次
      setList({ kind: 'ai', names })
    } catch (error) {
      if (seq !== requestSeq.current) return
      // ⚠️ 不许拿示例顶替失败：旧版这里 `setGeneratedNames(示例)`，
      // 作者把硬编码词库当成了按他灵感生成的结果，还以为是"生成得不好"。
      // 失败就明说，**列表保持原样**（上面那行出身话因此还是真的）。
      setFailure(
        `这一次没生成出来：${apiDetail(error, '后端没答上来')}。` +
          '下面还是之前的列表 —— 它不是这一次的结果。'
      )
    } finally {
      if (seq === requestSeq.current) setIsGenerating(false)
    }
  }, [selectedCategory, fieldValues, requirement])

  // 姓氏：按位置过滤与限长（与后端 name_generator.py 的校验同规）
  const surnameLimit = SURNAME_LIMIT[fieldValues.location] ?? 8
  const handleSurnameChange = (raw: string) => {
    // 词库里的姓氏全是汉字（西方也是音译汉字），非汉字输入只会换来一批对不上的名字
    updateField('surname', raw.replace(/[^\u4e00-\u9fff]/g, '').slice(0, surnameLimit))
  }

  // ⚠️ 这里**不判**"列表的分类 == 当前分类"：`handleCategoryChange` 里两个 state 是同一次
  // 事件里设的（React 批量更新），旧 AI 回复又被序号挡着 —— 那个条件恒真。
  // 上一版在渲染里现调 `getSampleNames()` 兜"不匹配"，等于**每敲一个字重洗一次示例**。

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[900px] max-h-[80vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle>快速取名</DialogTitle>
        </DialogHeader>

        <div className="flex gap-6 flex-1 overflow-hidden">
          {/* 分类列 */}
          <div className="w-[200px] flex-none space-y-2 overflow-y-auto">
            {CATEGORY_CONFIGS.map((config) => (
              <button
                key={config.id}
                onClick={() => handleCategoryChange(config.id)}
                aria-pressed={selectedCategory === config.id}
                className={`w-full px-4 h-[32px] text-left rounded-lg transition-colors ${
                  selectedCategory === config.id
                    ? 'bg-brand/10 text-brand font-medium'
                    : 'hover:bg-surface-2'
                }`}
              >
                {config.name}
              </button>
            ))}
          </div>

          {/* 表单列 */}
          <div className="flex-1 space-y-6 overflow-y-auto">
            {currentConfig.typeField && (
              <div className="space-y-2">
                <label className="text-[13px] font-medium">{currentConfig.typeField.label}</label>
                <div className="flex flex-wrap gap-2">
                  {currentConfig.typeField.options.map((option) => (
                    <button
                      key={option}
                      onClick={() => updateField('type', option)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        fieldValues.type === option
                          ? 'border-brand bg-brand/10 text-brand'
                          : 'border-line-1 hover:border-line-2'
                      }`}
                    >
                      {option}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {currentConfig.hasLocation && (
              <div className="space-y-2">
                <label className="text-[13px] font-medium">位置</label>
                <div className="flex gap-2">
                  {COMMON_OPTIONS.locations.map((loc) => (
                    <button
                      key={loc}
                      onClick={() => handleLocationChange(loc)}
                      aria-pressed={fieldValues.location === loc}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        fieldValues.location === loc
                          ? 'border-brand bg-brand/10 text-brand'
                          : 'border-line-1 hover:border-line-2'
                      }`}
                    >
                      {loc}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {currentConfig.hasGender && (
              <div className="space-y-2">
                <label className="text-[13px] font-medium">性别</label>
                <div className="flex gap-2">
                  {COMMON_OPTIONS.genders.map((gender) => (
                    <button
                      key={gender}
                      onClick={() => updateField('gender', gender)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        fieldValues.gender === gender
                          ? 'border-brand bg-brand/10 text-brand'
                          : 'border-line-1 hover:border-line-2'
                      }`}
                    >
                      {gender}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {currentConfig.hasWordCount && (
              <div className="space-y-2">
                <label className="text-[13px] font-medium">字数</label>
                <div className="flex gap-2">
                  {COMMON_OPTIONS.wordCounts.map((count) => (
                    <button
                      key={count}
                      onClick={() => updateField('wordCount', count)}
                      className={`px-4 h-[32px] rounded-lg border transition-colors ${
                        fieldValues.wordCount === count
                          ? 'border-brand bg-brand/10 text-brand'
                          : 'border-line-1 hover:border-line-2'
                      }`}
                    >
                      {count}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {currentConfig.hasSurname && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-[13px] font-medium">姓氏</label>
                  <div className="flex gap-2 text-xs">
                    {fieldValues.location === '中国' ? (
                      <>
                        <button
                          onClick={() => void handleRandomSurname('single')}
                          className="text-brand hover:underline"
                        >
                          单姓
                        </button>
                        <button
                          onClick={() => void handleRandomSurname('double')}
                          className="text-brand hover:underline"
                        >
                          复姓
                        </button>
                      </>
                    ) : (
                      <button
                        onClick={() => void handleRandomSurname('single')}
                        className="text-brand hover:underline"
                      >
                        随机姓氏
                      </button>
                    )}
                  </div>
                </div>
                <input
                  type="text"
                  placeholder="选填，仅支持汉字"
                  value={fieldValues.surname}
                  onChange={(e) => handleSurnameChange(e.target.value)}
                  maxLength={surnameLimit}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-brand/40"
                />
                <p className="text-xs text-ink-secondary">
                  {fieldValues.surname.length} / {surnameLimit}
                  {fieldValues.location === '中国' && '（单姓 1 字、复姓 2 字）'}
                </p>
              </div>
            )}

            {currentConfig.suffixField && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-[13px] font-medium">
                    {currentConfig.suffixField.label}
                  </label>
                  <button
                    onClick={handleRandomSuffix}
                    className="text-xs text-brand hover:underline"
                  >
                    随机
                  </button>
                </div>
                <input
                  type="text"
                  placeholder={currentConfig.suffixField.placeholder}
                  value={fieldValues.suffix}
                  onChange={(e) => updateField('suffix', e.target.value)}
                  maxLength={currentConfig.suffixField.maxLength}
                  className="w-full h-[32px] px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-brand/40"
                />
                <p className="text-xs text-ink-secondary">
                  {fieldValues.suffix.length} / {currentConfig.suffixField.maxLength}
                </p>
              </div>
            )}

            <div className="space-y-2">
              <label className="text-[13px] font-medium">取名灵感</label>
              <textarea
                placeholder="选填，写一句具体要求（如：清冷、带雪字、像江湖绰号），这一类的名字会照它生成"
                value={requirement}
                onChange={(e) => setRequirement(e.target.value)}
                maxLength={150}
                rows={3}
                className="w-full px-3 py-2 border border-line-1 rounded-lg focus:outline-none focus:border-brand resize-none"
              />
              <p className="text-xs text-ink-secondary">
                输入内容仅用于这一次生成，不用于任何模型训练。
              </p>
              <p className="text-xs text-ink-secondary">{requirement.length} / 150</p>
            </div>

            <Button
              onClick={() => void handleGenerateName()}
              disabled={isGenerating}
              className="w-full h-[32px] gap-2"
            >
              <RefreshCw className={`h-4 w-4 ${isGenerating ? 'animate-spin' : ''}`} />
              {isGenerating ? '生成中...' : list.kind === 'ai' ? '换一批' : '随机取名'}
            </Button>
          </div>

          {/* 名字列表列：出身写明白，失败留在原地 */}
          <div className="w-[280px] flex-none flex flex-col overflow-hidden">
            <p className="px-4 pt-2 pb-1 text-[11px] text-ink-tertiary shrink-0" aria-live="polite">
              {isGenerating
                ? 'AI 正在按上面的条件生成…'
                : list.kind === 'sample'
                  ? '本地示例 · 按词库拼的，不是 AI 生成的；点「随机取名」换真结果'
                  : `AI 生成 · ${list.names.length} 个 · 点一个就填进名字框`}
            </p>
            {failure && (
              <div className="mx-4 mt-1 flex items-start gap-1.5 text-[11px] leading-relaxed text-warning bg-warning/5 rounded p-2">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-px" />
                <span>{failure}</span>
              </div>
            )}
            <div className="flex-1 overflow-y-auto px-4 py-2">
              <div className="flex flex-wrap gap-x-6 gap-y-3">
                {list.names.map((name) => (
                  <button
                    key={name}
                    type="button"
                    onClick={() => onSelectName(name)}
                    title="用这个名字"
                    className="text-left cursor-pointer hover:text-brand hover:underline transition-colors whitespace-nowrap text-[15px] leading-relaxed"
                  >
                    {name}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
