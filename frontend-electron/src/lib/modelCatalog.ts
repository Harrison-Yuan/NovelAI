/**
 * 模型清单怎么画（L0-2 3b + 第 6 格那一半）：把后端那份答案翻成界面能用的三样东西。
 *
 * 这里曾有第二个产地：`chat.store` 写死的 `'deepseek' | 'gpt-4o'` 两个选项，与后端别名表、
 * 与平台真正配了 key 的那几个**没有任何同步机制**——后端加一个模型、前端就少一个可选项，
 * 而后端下架一个模型、前端还会把它当可用项发出去（第一次调用就 500）。3b 换边之后，
 * "哪个模型能用"的事实源在网关（3a），本机那张表不再是答案，前端也不再自己列表。
 *
 * 所以这个模块**只做搬运与措辞**，一条判据都不写：
 * 分级（fresh / stale / 不可用）与原因分档都住在后端 `services/model_inventory.py`，
 * 在这儿重述一遍就会有两套"多久算旧"。
 */

export type Availability = 'fresh' | 'stale' | 'unavailable'

export type InventoryReason =
  | 'ok'
  | 'never'
  | 'no_gateway_url'
  | 'no_credential'
  | 'network'
  | 'gateway_status'
  | 'bad_payload'

export interface ModelEntry {
  alias: string
  provider: string
  context_length: number
  max_output_tokens: number
}

export interface InventoryAnswer {
  availability: Availability
  reason: InventoryReason
  detail: string
  models: ModelEntry[]
  default: string | null
  age_seconds: number | null
  stale_after_seconds: number
}

export interface ModelPicker {
  /** 可选项。`unavailable` 时是空的——"我们不知道哪个能用"不画成"照旧能用" */
  options: ModelEntry[]
  /** 当前该选中谁：只采纳平台给的 `default`，前端不自造默认项 */
  selected: string | null
  /** 能不能发这一轮：没有可选项、或有清单但没选，都不许发 */
  canSend: boolean
  /** 那一行说明（第 6 格：断网/不可用必须写到界面上，不许静默降级） */
  notice: string
}

const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

/** 把"上次成功是什么时候"说成作者能读的话。刻意不精确到秒——那一行是给人看的。 */
export function humanAge(seconds: number | null): string {
  if (seconds === null || seconds < 0) return '从未成功过'
  if (seconds < MINUTE) return '刚刚'
  if (seconds < HOUR) return `${Math.floor(seconds / MINUTE)} 分钟前`
  if (seconds < DAY) return `${Math.floor(seconds / HOUR)} 小时前`
  return `${Math.floor(seconds / DAY)} 天前`
}

/** 把时长说成"2 小时 / 3 天"。窗口值来自后端（`stale_after_seconds`），措辞在这里。 */
function humanDuration(seconds: number): string {
  if (seconds < HOUR) return `${Math.max(1, Math.round(seconds / MINUTE))} 分钟`
  if (seconds < DAY) return `${Math.round(seconds / HOUR)} 小时`
  return `${Math.round(seconds / DAY)} 天`
}

/** 拿到清单时那句"它有点旧"。窗口内继续用，但必须让作者知道它是旧的。 */
function staleNotice(answer: InventoryAnswer): string {
  return (
    `⚠️ 模型清单是 ${humanAge(answer.age_seconds)}问到的，这次没能重新确认（` +
    `${reasonPhrase(answer)}）——仍按它显示，超过 ${humanDuration(answer.stale_after_seconds)} ` +
    '就要联网重拉。'
  )
}

/** 原因分档各说各的话：一句笼统的"获取失败"会让人去查错的那个旋钮。 */
function reasonPhrase(answer: InventoryAnswer): string {
  switch (answer.reason) {
    case 'no_gateway_url':
      return '本机没有配置推理网关地址'
    case 'no_credential':
      return '本机后端这次没有登录凭据'
    case 'network':
      return '连不上平台'
    case 'gateway_status':
      return `平台答了 ${answer.detail || '一个错误'}`
    case 'bad_payload':
      return '平台答回来的清单不成形'
    case 'never':
      return '还没成功拉到过'
    default:
      return '原因未注明'
  }
}

/** 不可用时给作者的那句话：发生了什么 + 做什么能好 + 本地稿不受影响。 */
function unavailableNotice(answer: InventoryAnswer | null): string {
  if (!answer) {
    // 这一句在"刚点开、还没答"与"本机后端压根没答上"两种情况下都得是真话，
    // 所以它只陈述"还没有答复"这一件确定的事，不去猜原因。
    return '⚠️ 还没有关于模型可用性的答复（本机后端没答上，或应用还在启动）——本地稿子照常能写能看。'
  }
  if (answer.reason === 'no_credential') {
    return '🌐 未登录时问不到平台清单，模型不可用——登录后自动恢复。本地稿子照常能写能看。'
  }
  if (answer.reason === 'no_gateway_url') {
    return '🌐 本机没有配置推理网关地址，模型不可用。本地稿子照常能写能看。'
  }
  const prefix =
    answer.reason === 'gateway_status' || answer.reason === 'bad_payload'
      ? `🌐 平台这次没能给出模型清单（${reasonPhrase(answer)}）`
      : `🌐 拿不到平台的模型清单（上次成功：${humanAge(answer.age_seconds)}）`
  return `${prefix}，无法确认哪个模型能用——联网后会自己恢复。本地稿子照常能写能看。`
}

/**
 * 唯一的组装点。
 *
 * `selectedModel` 传进来的是**作者上一次选的**：它还在清单里就保留，不在了就退回平台给的
 * `default`（可能是 null——平台没配默认项时不许前端挑一个顶替，那会长出第二个默认模型产地，
 * 而界面会把顶替那项当成默认可用项，第一次调用就撞 500）。
 */
export function pickerFor(
  answer: InventoryAnswer | null,
  selectedModel: string | null
): ModelPicker {
  if (!answer) {
    return { options: [], selected: null, canSend: false, notice: unavailableNotice(null) }
  }

  if (answer.availability === 'unavailable') {
    return { options: [], selected: null, canSend: false, notice: unavailableNotice(answer) }
  }

  if (answer.models.length === 0) {
    // 问到了，但平台一个模型都没配 key：这是平台的答复，不是"我们没问到"
    return {
      options: [],
      selected: null,
      canSend: false,
      notice: '🌐 平台当前没有可服务的模型（清单是刚问到的，不是没连上）。本地稿子照常能写能看。',
    }
  }

  const picked =
    answer.models.find((model) => model.alias === selectedModel)?.alias ?? answer.default

  return {
    options: answer.models,
    selected: picked,
    canSend: picked !== null,
    notice:
      answer.availability === 'stale'
        ? staleNotice(answer)
        : picked === null
          ? '平台没有给出默认模型，请先选一个再发送。'
          : '',
  }
}
