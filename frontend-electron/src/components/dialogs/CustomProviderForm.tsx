/**
 * 自定义模型服务的表单（任何 OpenAI 兼容端点：Kimi / GLM / Qwen / OpenRouter / Ollama / vLLM）。
 *
 * 为什么字段分成"默认可见"与"高级折叠"两档：作者真正必须回答的只有三件事——
 * 叫什么、地址是什么、模型 id 是什么。窗口大小与三个兼容开关属于"网关怪癖"，
 * 摆在同一屏会让第一次接入的人以为这些都得填。
 *
 * 三个兼容开关与 harness 的 `compat` 是同一组，理由也一样：多数自称 OpenAI 兼容的网关
 * 至少会拒绝其中一件（`max_tokens` 字段名、`developer` 角色、思考参数形状）。
 * 这里不猜，让用户声明；声明错了的后果是厂商拒请求，而不是我们这边崩。
 */
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ChevronDown, ChevronRight, Loader2, Plus, Trash2 } from 'lucide-react'
import type { CustomProviderPayload } from '@/api/model-config.api'
import type { ProviderCard, ProviderModel } from '@/lib/modelKeySetup'

interface ModelDraft {
  id: string
  label: string
  context_length: string
  max_output_tokens: string
  supports_tools: boolean
  supports_reasoning: boolean
  max_tokens_field: string
  system_role: string
  thinking_format: string
  advanced: boolean
}

// 默认取内置 DeepSeek V4 的同一档（"默认最高"）：窗口按小算会让压缩比实际更早触发，
// 白白丢掉还能用的前文。思考默认开着，与内置 DeepSeek 的行为一致。
const EMPTY_MODEL: ModelDraft = {
  id: '',
  label: '',
  context_length: '1000000',
  max_output_tokens: '384000',
  supports_tools: true,
  supports_reasoning: true,
  max_tokens_field: 'max_tokens',
  system_role: 'system',
  thinking_format: '',
  advanced: false,
}

function draftOf(model: ProviderModel): ModelDraft {
  return {
    id: model.id,
    label: model.label,
    context_length: String(model.context_length),
    max_output_tokens: String(model.max_output_tokens),
    supports_tools: model.supports_tools,
    supports_reasoning: model.supports_reasoning,
    max_tokens_field: model.compat.max_tokens_field || 'max_tokens',
    system_role: model.compat.system_role || 'system',
    thinking_format: model.compat.thinking_format || '',
    advanced: false,
  }
}

function toNumber(text: string, fallback: number): number {
  const value = Number(text.trim())
  return Number.isFinite(value) && value > 0 ? Math.trunc(value) : fallback
}

interface CustomProviderFormProps {
  /** 非空 = 编辑已存在的那一家（标识不可改，后端说它是永久的）。 */
  initial: ProviderCard | null
  busy: boolean
  error: string
  onSubmit: (payload: CustomProviderPayload) => void
  onCancel: () => void
}

export function CustomProviderForm({
  initial,
  busy,
  error,
  onSubmit,
  onCancel,
}: CustomProviderFormProps) {
  const [provider, setProvider] = useState(initial?.provider ?? '')
  const [label, setLabel] = useState(initial?.display_name ?? '')
  const [baseUrl, setBaseUrl] = useState(initial?.base_url ?? '')
  const [apiKey, setApiKey] = useState('')
  const [models, setModels] = useState<ModelDraft[]>(
    initial && initial.models.length ? initial.models.map(draftOf) : [{ ...EMPTY_MODEL }]
  )
  const [localError, setLocalError] = useState('')

  const patchModel = (index: number, changes: Partial<ModelDraft>) => {
    setModels((prev) => prev.map((item, i) => (i === index ? { ...item, ...changes } : item)))
  }

  const submit = () => {
    if (!provider.trim()) {
      setLocalError('先给这家模型服务起个标识（例如 my-gateway）。')
      return
    }
    if (!/^https?:\/\//.test(baseUrl.trim())) {
      setLocalError(
        '地址要以 http:// 或 https:// 开头（本地模型也是，例如 http://127.0.0.1:11434/v1）。'
      )
      return
    }
    const filled = models.filter((model) => model.id.trim())
    if (filled.length === 0) {
      setLocalError('至少要填一个模型 id（就是厂商文档里那个 model 名）。')
      return
    }
    setLocalError('')
    onSubmit({
      provider: provider.trim(),
      label: label.trim(),
      base_url: baseUrl.trim(),
      api_key: apiKey.trim(),
      models: filled.map((model) => ({
        id: model.id.trim(),
        label: model.label.trim(),
        context_length: toNumber(model.context_length, 1000000),
        max_output_tokens: toNumber(model.max_output_tokens, 384000),
        supports_tools: model.supports_tools,
        supports_reasoning: model.supports_reasoning,
        compat: {
          max_tokens_field: model.max_tokens_field,
          system_role: model.system_role,
          ...(model.thinking_format ? { thinking_format: model.thinking_format } : {}),
        },
      })),
    })
  }

  return (
    <div className="rounded-lg border border-line-1 bg-surface-2 p-4 space-y-3">
      <div className="text-[13px] font-semibold text-ink-primary">
        {initial ? `编辑「${initial.display_name}」` : '添加模型服务'}
      </div>
      <p className="text-[11px] leading-snug text-ink-tertiary">
        支持任何 OpenAI 兼容端点：Kimi、GLM、Qwen、OpenRouter、硅基流动，以及本机的 Ollama / vLLM /
        LM Studio。本地模型能接，但工具调用质量不保证。
      </p>

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-[11px] text-ink-secondary">标识（不可改）</span>
          <Input
            value={provider}
            disabled={busy || Boolean(initial)}
            placeholder="my-gateway"
            onChange={(event) => setProvider(event.target.value)}
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] text-ink-secondary">显示名</span>
          <Input
            value={label}
            disabled={busy}
            placeholder="我的网关"
            onChange={(event) => setLabel(event.target.value)}
          />
        </label>
      </div>

      <label className="space-y-1 block">
        <span className="text-[11px] text-ink-secondary">接口地址</span>
        <Input
          value={baseUrl}
          disabled={busy}
          placeholder="https://gateway.example/v1"
          onChange={(event) => setBaseUrl(event.target.value)}
        />
      </label>

      <label className="space-y-1 block">
        <span className="text-[11px] text-ink-secondary">
          API key{initial ? '（留空 = 不换）' : '（可先留空，之后再填）'}
        </span>
        <Input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={apiKey}
          disabled={busy}
          placeholder="sk-……"
          onChange={(event) => setApiKey(event.target.value)}
        />
      </label>

      <div className="space-y-2">
        <div className="text-[11px] text-ink-secondary">模型</div>
        {models.map((model, index) => (
          <div key={index} className="rounded-md border border-line-1 p-2 space-y-2">
            <div className="flex items-center gap-2">
              <Input
                value={model.id}
                disabled={busy}
                placeholder="模型 id（厂商文档里那个 model 名）"
                onChange={(event) => patchModel(index, { id: event.target.value })}
              />
              <Input
                value={model.label}
                disabled={busy}
                placeholder="显示名（可空）"
                onChange={(event) => patchModel(index, { label: event.target.value })}
              />
              <button
                className="shrink-0 text-ink-tertiary hover:text-ink-secondary"
                title="展开高级设置"
                onClick={() => patchModel(index, { advanced: !model.advanced })}
              >
                {model.advanced ? (
                  <ChevronDown className="h-4 w-4" />
                ) : (
                  <ChevronRight className="h-4 w-4" />
                )}
              </button>
              {models.length > 1 && (
                <button
                  className="shrink-0 text-error hover:opacity-80"
                  title="删掉这一行"
                  onClick={() => setModels((prev) => prev.filter((_, i) => i !== index))}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>

            {model.advanced && (
              <div className="space-y-2 border-t border-line-1 pt-2">
                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1">
                    <span className="text-[11px] text-ink-tertiary">上下文窗口（tokens）</span>
                    <Input
                      value={model.context_length}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { context_length: event.target.value })
                      }
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[11px] text-ink-tertiary">单轮输出上限（tokens）</span>
                    <Input
                      value={model.max_output_tokens}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { max_output_tokens: event.target.value })
                      }
                    />
                  </label>
                </div>

                <div className="flex items-center gap-4 text-[11px] text-ink-secondary">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={model.supports_tools}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { supports_tools: event.target.checked })
                      }
                    />
                    支持工具调用（写稿必需）
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={model.supports_reasoning}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { supports_reasoning: event.target.checked })
                      }
                    />
                    返回思考过程
                  </label>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <label className="space-y-1">
                    <span className="text-[11px] text-ink-tertiary">输出上限字段名</span>
                    <select
                      className="h-8 w-full rounded border border-line-1 bg-surface-1 px-2 text-[12px]"
                      value={model.max_tokens_field}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { max_tokens_field: event.target.value })
                      }
                    >
                      <option value="max_tokens">max_tokens（老网关）</option>
                      <option value="max_completion_tokens">max_completion_tokens（新端点）</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="text-[11px] text-ink-tertiary">系统提示的角色名</span>
                    <select
                      className="h-8 w-full rounded border border-line-1 bg-surface-1 px-2 text-[12px]"
                      value={model.system_role}
                      disabled={busy}
                      onChange={(event) => patchModel(index, { system_role: event.target.value })}
                    >
                      <option value="system">system</option>
                      <option value="developer">developer（思考型模型）</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="text-[11px] text-ink-tertiary">思考参数形状</span>
                    <select
                      className="h-8 w-full rounded border border-line-1 bg-surface-1 px-2 text-[12px]"
                      value={model.thinking_format}
                      disabled={busy}
                      onChange={(event) =>
                        patchModel(index, { thinking_format: event.target.value })
                      }
                    >
                      <option value="">默认（不额外发）</option>
                      <option value="deepseek">DeepSeek 形态（thinking 对象）</option>
                    </select>
                  </label>
                </div>
              </div>
            )}
          </div>
        ))}

        <Button
          variant="ghost"
          size="sm"
          className="h-7 px-2 text-[11px]"
          disabled={busy}
          onClick={() => setModels((prev) => [...prev, { ...EMPTY_MODEL }])}
        >
          <Plus className="mr-1 h-3 w-3" />
          再加一个模型
        </Button>
      </div>

      {(localError || error) && (
        <div className="text-[11px] leading-snug text-error">{localError || error}</div>
      )}

      <div className="flex items-center gap-2">
        <Button
          size="sm"
          className="h-7 bg-brand-gradient px-3 text-[12px] text-on-brand"
          disabled={busy}
          onClick={submit}
        >
          {busy && <Loader2 className="mr-1.5 h-3 w-3 animate-spin" />}
          {busy ? '正在保存并验证…' : '保存并验证'}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 text-[12px]"
          disabled={busy}
          onClick={onCancel}
        >
          取消
        </Button>
      </div>
    </div>
  )
}
