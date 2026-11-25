/**
 * 界面上的那一个输入框（上线清单 L0-2 b2）：作者第一次打开应用，一分钟内能走完的那条路。
 *
 * 一屏之内说清四件事，顺序就是作者读下去的顺序：**要什么 → 去哪儿拿 → 大概花多少 → 现在怎么样了**。
 * 少了任何一件，他都会在这里停下来去做一件不需要做的事（去查 `base_url`、去猜要不要点"验证"）。
 *
 * 四个刻意的形状：
 * ① 只问一把 key。`base_url`、厂商模型 id、`context_length`、`aliases`、`pricing` 这些字段
 *    后端给了，但这个窗口一个都不画——让用户能改一份他看不懂的数据，比不给他改更糟；
 *    而且它们内置、不可编辑，画出来也只是把"改不了的东西"摆在他面前。
 * ② 没有"要不要验证"这个开关。后端 `PUT` 一次调用就把保存与验真做完了，界面只把结果说给他听。
 * ③ 验真的那句话**逐字显示后端给的 `message`**。这里不 `switch(reason)` 生成第二套字：
 *    八档各说各的话是 `model_verification.classify_failure` 的判据，重述一遍就有两套答案
 *    （后端 `test_the_eight_reasons_say_eight_different_things` 防的正是这个）。
 *    只有语气（绿/红）跟着 `ok` 走——那是样式，不是内容。`verification.detail`（厂商原文）不进界面。
 * ④ 明文只在"按下保存"那一刻存在：请求一出去就把输入框与 state 里的原文抹掉，此后屏上只有掩码。
 *    代价是网络失败时他要重粘一次——换的是"屏幕上、state 里不留一份看不见的凭据"。
 *
 * 卡片由 `providers` 数组渲染，不硬编码只画第一张：现在只有 DeepSeek 有用，
 * 但内置表里加一家，这个窗口就该自己长出第二张卡片。
 */
import { useCallback, useEffect, useState } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { modelConfigApi, type CustomProviderPayload } from '@/api/model-config.api'
import { useModelKeyDialogStore } from '@/stores/modelKeyDialog.store'
import { cn } from '@/lib/utils'
import { confirmDialog } from '@/components/ui/feedback'
import { CustomProviderForm } from '@/components/dialogs/CustomProviderForm'
import { StorageSection } from '@/components/dialogs/StorageSection'
import {
  apiFailureText,
  cardStateOf,
  costPreviewLine,
  keyPageLabel,
  maskedKeyLine,
  problemLine,
  storageLine,
  verificationText,
  verificationTone,
  type ProviderCard,
  type Verification,
} from '@/lib/modelKeySetup'

/** 一张卡片自己的临时状态（草稿、在飞、上一句失败、上一次验真）。 */
interface CardUI {
  draft: string
  busy: boolean
  error: string
  verification: Verification | null
  /** 已配置那张被点开"重新粘贴" */
  repasting: boolean
}

const EMPTY_CARD: CardUI = {
  draft: '',
  busy: false,
  error: '',
  verification: null,
  repasting: false,
}

function cardUiOf(ui: Record<string, CardUI>, provider: string): CardUI {
  return ui[provider] ?? EMPTY_CARD
}

/**
 * 外链走主进程的 `shell.openExternal`（`electron/preload.js` 的 `openExternal`），
 * 与 `LoginDialog` 同一写法、同一个理由：渲染进程不该在应用里开第二个窗口。
 * 非 Electron 环境（浏览器里跑 vite）桥不存在，才退回 `window.open`。
 */
async function openExternalUrl(url: string): Promise<void> {
  const bridge = window.electronAPI
  if (bridge?.openExternal) {
    await bridge.openExternal(url)
    return
  }
  window.open(url, '_blank')
}

interface ProviderCardBlockProps {
  card: ProviderCard
  ui: CardUI
  onDraftChange: (provider: string, value: string) => void
  onSave: (provider: string) => void
  onRepaste: (provider: string) => void
  onCancelRepaste: (provider: string) => void
  onClear: (provider: string) => void
  onReverify: (provider: string) => void
  /** 只有自定义 provider 才有：编辑定义与整条删除 */
  onEdit?: (card: ProviderCard) => void
  onRemove?: (card: ProviderCard) => void
}

/** 一张 provider 卡片。放在模块级而不是组件函数里定义：内联定义会每次渲染重挂一次，输入框会失焦。 */
function ProviderCardBlock({
  card,
  ui,
  onDraftChange,
  onSave,
  onRepaste,
  onCancelRepaste,
  onClear,
  onReverify,
  onEdit,
  onRemove,
}: ProviderCardBlockProps) {
  const configured = cardStateOf(card) === 'configured'
  // 已配置但被点开重粘时，画的是输入框；其余时候按 configured 决定画哪一副
  const showInput = !configured || ui.repasting
  const tone = ui.verification ? verificationTone(ui.verification) : null

  return (
    <div className="rounded-lg border border-line-1 bg-surface-2 p-4 space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[13px] font-semibold text-ink-primary">{card.display_name}</span>
        {card.key_page_url && (
          <button
            onClick={() => void openExternalUrl(card.key_page_url)}
            className="inline-flex items-center gap-1 text-[11px] text-brand hover:underline"
            title={card.key_page_url}
          >
            <ExternalLink className="h-3 w-3" />
            {keyPageLabel(card)}
          </button>
        )}
      </div>

      {/* 已配置那行只有掩码：这个窗口从头到尾没拿到过原文，也就没有"忘了脱敏"这种失败。
          重粘时这行仍然留在上面——他得看得见"要换掉的是哪一把"。 */}
      {configured && (
        <div className="flex items-center justify-between gap-3">
          <span className="text-[12px] text-ink-secondary font-mono">{maskedKeyLine(card)}</span>
          <span className="flex items-center gap-1">
            {!ui.repasting && (
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2 text-[11px]"
                onClick={() => onRepaste(card.provider)}
              >
                重新粘贴
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-[11px] text-error hover:bg-error/10"
              disabled={ui.busy}
              onClick={() => onClear(card.provider)}
            >
              <Trash2 className="mr-1 h-3 w-3" />
              清除
            </Button>
          </span>
        </div>
      )}

      {showInput && (
        <div className="space-y-2">
          <div className="text-[11px] text-ink-tertiary">
            在官网建一把 API key，整串粘进来就行。
          </div>
          <Input
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={ui.draft}
            placeholder="sk-……"
            disabled={ui.busy}
            onChange={(e) => onDraftChange(card.provider, e.target.value)}
            onKeyDown={(e) => {
              // IME 组合态按 Enter 是上屏候选词，不提交（与 feedback.tsx 同一条）
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                onSave(card.provider)
              }
            }}
          />
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              className="h-7 bg-brand-gradient px-3 text-[12px] text-on-brand"
              disabled={ui.busy}
              onClick={() => onSave(card.provider)}
            >
              {ui.busy && <Loader2 className="mr-1.5 h-3 w-3 animate-spin" />}
              {/* 保存即验真：不给"只存不验"这一半，理由见文件头 ②  */}
              {ui.busy ? '正在存下并验证…' : '保存并验证'}
            </Button>
            {configured && ui.repasting && (
              <Button
                variant="ghost"
                size="sm"
                className="h-7 text-[12px]"
                disabled={ui.busy}
                onClick={() => onCancelRepaste(card.provider)}
              >
                不换了
              </Button>
            )}
          </div>
        </div>
      )}

      <div className="text-[11px] leading-snug text-ink-tertiary">
        {costPreviewLine(card.cost_preview)}
      </div>

      {ui.error && (
        <div className="flex items-start gap-1.5 text-[11px] leading-snug text-error">
          <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
          <span>{ui.error}</span>
        </div>
      )}

      {ui.verification && (
        <div
          className={cn(
            'flex items-start gap-1.5 rounded-md border p-2.5',
            tone === 'success'
              ? 'border-success/30 bg-success/10 text-success'
              : 'border-error/30 bg-error/10 text-error'
          )}
        >
          {tone === 'success' ? (
            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          ) : (
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          )}
          {/* 这句话是后端按档写好的，逐字显示；连"再试一次"的动作都只在这句说不通时才补 */}
          <span className="text-[12px] leading-relaxed">{verificationText(ui.verification)}</span>
        </div>
      )}

      {ui.verification && !ui.verification.ok && configured && !showInput && (
        <Button
          variant="outline"
          size="sm"
          className="h-7 text-[12px]"
          disabled={ui.busy}
          onClick={() => onReverify(card.provider)}
        >
          <RefreshCw className="mr-1.5 h-3 w-3" />
          {ui.busy ? '正在再验一次…' : '再验一次'}
        </Button>
      )}

      {card.custom && (
        <div className="space-y-1.5 border-t border-line-1 pt-2">
          <div className="text-[11px] text-ink-tertiary font-mono break-all">{card.base_url}</div>
          {card.transport_note && (
            <div className="flex items-start gap-1.5 text-[11px] leading-snug text-warning">
              <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
              <span>{card.transport_note}</span>
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-tertiary">
              {card.models.length} 个模型：
              {card.models.map((model) => model.label || model.id).join('、')}
            </span>
            <span className="flex items-center gap-1">
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2 text-[11px]"
                disabled={ui.busy}
                onClick={() => onEdit?.(card)}
              >
                编辑
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2 text-[11px] text-error hover:bg-error/10"
                disabled={ui.busy}
                onClick={() => onRemove?.(card)}
              >
                删除这家
              </Button>
            </span>
          </div>
        </div>
      )}
    </div>
  )
}

/** 弹窗本体：开关住在 `modelKeyDialog.store`，所以它挂在 App 上、由任何一处唤起。 */
export function ModelKeyDialog() {
  const open = useModelKeyDialogStore((s) => s.open)
  const hide = useModelKeyDialogStore((s) => s.hide)

  // null = 还没问到；配置内容本身不缓存到 store（那份文件与 GET 才是产地）
  const [providers, setProviders] = useState<ProviderCard[] | null>(null)
  const [problem, setProblem] = useState('')
  const [configPath, setConfigPath] = useState('')
  const [loadError, setLoadError] = useState('')
  const [loading, setLoading] = useState(false)
  const [ui, setUi] = useState<Record<string, CardUI>>({})
  // 默认模型下拉：`selected` 是用户选过的（空 = 没选过，用内置默认），`default` 是当前生效的那个
  const [defaultModel, setDefaultModel] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  // 自定义 provider 表单（null = 关闭；editing 非空 = 编辑已存在的那一家）
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<ProviderCard | null>(null)
  const [formBusy, setFormBusy] = useState(false)
  const [formError, setFormError] = useState('')
  const [formNotice, setFormNotice] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const answer = await modelConfigApi.getConfig()
      setProviders(answer.providers)
      setProblem(answer.problem)
      setConfigPath(answer.config_path)
      setDefaultModel(answer.default)
      setSelectedModel(answer.selected)
      setLoadError('')
    } catch (error) {
      setLoadError(apiFailureText(error))
    } finally {
      setLoading(false)
    }
  }, [])

  // 每次打开都重新问一次：作者可能在另一个窗口改过那把 key，
  // 而"这个窗口里看到的是不是最新的"不该靠记住上次读到过什么来保证。
  useEffect(() => {
    if (!open) return
    setUi({})
    setFormOpen(false)
    setEditing(null)
    setFormError('')
    setFormNotice('')
    void load()
  }, [open, load])

  const patch = useCallback((provider: string, changes: Partial<CardUI>) => {
    setUi((prev) => ({ ...prev, [provider]: { ...cardUiOf(prev, provider), ...changes } }))
  }, [])

  const onDraftChange = useCallback(
    (provider: string, value: string) => patch(provider, { draft: value, error: '' }),
    [patch]
  )

  const onSave = useCallback(
    async (provider: string) => {
      const draft = cardUiOf(ui, provider).draft
      // 原文在这里就没了：请求发出去之后，界面上只剩后端给的掩码（文件头 ④）
      patch(provider, { draft: '', busy: true, error: '', verification: null, repasting: false })
      try {
        const answer = await modelConfigApi.saveKey(provider, draft)
        setProviders(answer.providers)
        setProblem('')
        patch(provider, { busy: false, verification: answer.verification })
      } catch (error) {
        patch(provider, { busy: false, error: apiFailureText(error) })
      }
    },
    [patch, ui]
  )

  const onRepaste = useCallback((provider: string) => {
    // 整格重置：上一句验真的话讲的是**那把旧 key**，重粘之后它不属于这里了
    setUi((prev) => ({ ...prev, [provider]: { ...EMPTY_CARD, repasting: true } }))
  }, [])

  const onCancelRepaste = useCallback((provider: string) => {
    setUi((prev) => ({ ...prev, [provider]: EMPTY_CARD }))
  }, [])

  const onClear = useCallback(async (provider: string) => {
    try {
      const answer = await modelConfigApi.clearKey(provider)
      setProviders(answer.providers)
      // 撤掉之后这张卡该回到"还没配"那副样子，上一句验真的话也不再是它的话
      setUi((prev) => ({ ...prev, [provider]: EMPTY_CARD }))
    } catch (error) {
      setUi((prev) => ({
        ...prev,
        [provider]: { ...cardUiOf(prev, provider), error: apiFailureText(error) },
      }))
    }
  }, [])

  const onReverify = useCallback(
    async (provider: string) => {
      patch(provider, { busy: true, error: '' })
      try {
        const answer = await modelConfigApi.verifyKey(provider)
        patch(provider, { busy: false, verification: answer.verification })
      } catch (error) {
        patch(provider, { busy: false, error: apiFailureText(error) })
      }
    },
    [patch]
  )

  /** 选定默认模型。下拉里只会出现"已配置"的别名，所以这里不做可用性猜测。 */
  const onSelectDefault = useCallback(async (alias: string) => {
    try {
      const answer = await modelConfigApi.setDefaultModel(alias)
      setDefaultModel(answer.default)
      setSelectedModel(answer.selected)
      setLoadError('')
    } catch (error) {
      setLoadError(apiFailureText(error))
    }
  }, [])

  /** 保存自定义端点。没填 key 时后端不验真，`verification` 是 null 而不是"验失败"。 */
  const onSubmitProvider = useCallback(
    async (payload: CustomProviderPayload) => {
      setFormBusy(true)
      setFormError('')
      setFormNotice('')
      try {
        const answer = await modelConfigApi.saveProvider(payload)
        setProviders(answer.providers)
        setProblem('')
        setFormOpen(false)
        setEditing(null)
        if (answer.verification && !answer.verification.ok) {
          // 存下了但厂商不认：与内置 provider 同一句话术，不在前端另起一句
          setFormNotice(answer.verification.message)
        }
        await load()
      } catch (error) {
        setFormError(apiFailureText(error))
      } finally {
        setFormBusy(false)
      }
    },
    [load]
  )

  const onRemoveProvider = useCallback(
    async (card: ProviderCard) => {
      const go = await confirmDialog({
        title: `删除「${card.display_name}」`,
        message:
          '这家模型服务的地址、模型列表与 key 会一起删掉，不能恢复。' +
          '如果只是想换一把 key，点卡片上的「清除」就够了。',
        danger: true,
        confirmText: '删除这家',
        cancelText: '保留',
      })
      if (!go) return
      try {
        const answer = await modelConfigApi.removeProvider(card.provider)
        setProviders(answer.providers)
        setFormNotice('')
        await load()
      } catch (error) {
        setLoadError(apiFailureText(error))
      }
    },
    [load]
  )

  // 下拉里只放"已配置"的别名：未配置的选进去，第一次生成才会撞 MissingModelKey
  const modelOptions = (providers ?? []).flatMap((card) =>
    card.configured
      ? card.aliases.map((alias) => ({ alias, label: `${card.display_name} · ${alias}` }))
      : []
  )
  const currentModel = selectedModel || defaultModel
  const currentInOptions = modelOptions.some((option) => option.alias === currentModel)
  // 选过的那一项现在发不出去了。两档要分两句话说，因为后端给的答案不一样：
  // · **那一家没了** → `get_default_model()` 认不出这个别名，退回内置默认，
  //   此时 `default` 与 `selected` 是两个不同的串，"实际用的是 X"是真话；
  // · **provider 还在、key 被撤** → 别名照样认得（`get_model_static` 不看凭据），
  //   于是 `default === selected`。这时念"实际用的是「同一个别名」"就是句废话，
  //   而真相是"下一次生成会当场失败在这一家"。
  const chosenGone = !!selectedModel && !currentInOptions
  const keyPulled = chosenGone && selectedModel === defaultModel
  const goneText = keyPulled
    ? `你选的是「${selectedModel}」，可这一家的 key 已经撤掉了：现在让 AI 写作会当场失败。重新配一把 key，或换一个还能用的。`
    : `你选过的是「${selectedModel}」，那一家现在发不出去（已删掉或 key 被撤）；` +
      `AI 写作实际用的是「${defaultModel}」。换一个还能用的，或把那一家重新配好。`

  const problemText = problemLine(problem)

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) hide()
      }}
    >
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>设置</DialogTitle>
          <DialogDescription>
            用你自己的 API key：应用不代付，也不把它传到哪里去。也可以接入任何 OpenAI
            兼容的服务（Kimi、GLM、OpenRouter、本机的 Ollama 等）。没配 key
            之前，本地稿子照常能写能看。
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 max-h-[60vh] overflow-y-auto">
          {problemText && (
            <div className="flex items-start gap-1.5 rounded-md border border-warning/30 bg-warning/10 p-2.5 text-[12px] leading-snug text-warning">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{problemText}</span>
            </div>
          )}

          {modelOptions.length > 0 && (
            <label className="flex items-center justify-between gap-2 rounded-md border border-line-1 bg-surface-1 px-2.5 py-2">
              <span className="text-[12px] text-ink-secondary">AI 写作使用</span>
              <select
                className="h-8 max-w-[70%] rounded border border-line-1 bg-surface-1 px-2 text-[12px]"
                value={currentModel}
                disabled={loading}
                onChange={(event) => void onSelectDefault(event.target.value)}
              >
                {!currentInOptions && (
                  <option value={currentModel}>
                    {chosenGone ? `${currentModel}（现在发不出去）` : currentModel}
                  </option>
                )}
                {modelOptions.map((option) => (
                  <option key={option.alias} value={option.alias}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          )}

          {chosenGone && (
            <div className="flex items-start gap-1.5 rounded-md border border-warning/30 bg-warning/10 p-2.5 text-[12px] leading-snug text-warning">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{goneText}</span>
            </div>
          )}

          {formNotice && (
            <div className="flex items-start gap-1.5 rounded-md border border-warning/30 bg-warning/10 p-2.5 text-[12px] leading-snug text-warning">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{formNotice}</span>
            </div>
          )}

          {loading && providers === null && (
            <div className="flex items-center gap-2 text-[12px] text-ink-tertiary">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              正在读本机配置…
            </div>
          )}

          {loadError && (
            <div className="flex items-start gap-1.5 rounded-md border border-error/30 bg-error/10 p-2.5 text-[12px] leading-snug text-error">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{loadError}</span>
            </div>
          )}

          {providers !== null && providers.length === 0 && !loading && (
            // 后端答了却一张卡片都不给：这是契约破了，不许画成一个"看起来正常"的空窗口
            <div className="text-[12px] text-warning">
              本机后端没给出任何模型 provider，这个窗口没有可填的那一项。
            </div>
          )}

          {providers?.map((card) => (
            <ProviderCardBlock
              key={card.provider}
              card={card}
              ui={cardUiOf(ui, card.provider)}
              onDraftChange={onDraftChange}
              onSave={(provider) => void onSave(provider)}
              onRepaste={onRepaste}
              onCancelRepaste={onCancelRepaste}
              onClear={(provider) => void onClear(provider)}
              onReverify={(provider) => void onReverify(provider)}
              onEdit={(target) => {
                setEditing(target)
                setFormError('')
                setFormNotice('')
                setFormOpen(true)
              }}
              onRemove={(target) => void onRemoveProvider(target)}
            />
          ))}

          {formOpen ? (
            <CustomProviderForm
              initial={editing}
              busy={formBusy}
              error={formError}
              onSubmit={(payload) => void onSubmitProvider(payload)}
              onCancel={() => {
                setFormOpen(false)
                setEditing(null)
                setFormError('')
              }}
            />
          ) : (
            <Button
              variant="outline"
              size="sm"
              className="h-8 w-full text-[12px]"
              disabled={loading}
              onClick={() => {
                setEditing(null)
                setFormError('')
                setFormOpen(true)
              }}
            >
              <Plus className="mr-1.5 h-3.5 w-3.5" />
              添加模型服务（Kimi / GLM / 本地模型…）
            </Button>
          )}

          {configPath && (
            <div className="text-[11px] leading-snug text-ink-tertiary">
              {storageLine(configPath)}
            </div>
          )}

          <StorageSection />
        </div>
      </DialogContent>
    </Dialog>
  )
}
