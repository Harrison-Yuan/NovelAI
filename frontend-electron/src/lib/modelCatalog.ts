/**
 * 模型清单怎么画（L0-2 b1 的前端那一半）：把后端那份答案翻成界面能用的三样东西。
 *
 * 3b 那一份的产地在网关（对面），所以要分级（fresh / stale / 不可用）、要窗口、要"上次成功是
 * 什么时候"。BYOK 之后清单的产地就是**本机这份配置**：不存在"对面改了而我还不知道"，
 * 于是"清单旧了"这个概念整块消失，留下的只有两种状态——**能用**，与**还没配 key**
 * （外加一种要单独说的：配过但那份文件读不出来）。
 *
 * 这个模块**只做搬运与措辞**，一条判据都不写：
 * "哪个别名现在能发请求"由后端 `llm_config.desktop_aliases` 回答（与真调用同一个判据），
 * 状态与原因码由 `api/endpoints/model_catalog.py` 给出。在这儿重述一遍就会有两套答案。
 */

export type Availability = 'ready' | 'unconfigured'

export type InventoryReason =
  | 'ok'
  /** 本机没有任何 provider 配了 key：要做的只有一件事——粘一次 key */
  | 'no_model_key'
  /** 配过，但那份文件读不出来：让他重粘一次，而不是叫他"去配" */
  | 'config_unreadable'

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
  /** 已经配上 key 的那些 provider（界面上的"已配置"标记读这个，不自己猜） */
  providers_configured: string[]
}

export interface ModelPicker {
  /** 可选项。`unconfigured` 时是空的——"没配 key"不画成"照旧能用" */
  options: ModelEntry[]
  /** 当前该选中谁：只采纳后端给的 `default`，前端不自造默认项 */
  selected: string | null
  /** 能不能发这一轮：没有可选项、或有清单但没选，都不许发 */
  canSend: boolean
  /** 那一行说明（第 6 格：不可用必须写到界面上，不许静默降级） */
  notice: string
}

/** 原因分档各说各的话：一句笼统的"模型不可用"会让人去做两件不同的事里的错那一件。 */
function reasonPhrase(answer: InventoryAnswer): string {
  switch (answer.reason) {
    case 'no_model_key':
      return '还没有配置模型 key'
    case 'config_unreadable':
      return `模型配置读不出来（${answer.detail || '文件不成形'}）`
    default:
      return '原因未注明'
  }
}

/** 不可用时给作者的那句话：发生了什么 + 做什么能好 + 本地稿不受影响。 */
function unconfiguredNotice(answer: InventoryAnswer | null): string {
  if (!answer) {
    // 这一句在"刚点开、还没答"与"本机后端压根没答上"两种情况下都得是真话，
    // 所以它只陈述"还没有答复"这一件确定的事，不去猜原因。
    return '⚠️ 还没有关于模型可用性的答复（本机后端没答上，或应用还在启动）——本地稿子照常能写能看。'
  }
  if (answer.reason === 'no_model_key') {
    return (
      '🔑 还没有配置模型 key。在设置里粘贴你的 DeepSeek API key 就能开始用 AI。' +
      '本地稿子照常能写能看。'
    )
  }
  if (answer.reason === 'config_unreadable') {
    return (
      `🔑 ${reasonPhrase(answer)}，先按"没配"处理——在设置里重新粘贴一次 key 就能恢复。` +
      '本地稿子照常能写能看。'
    )
  }
  return `🔑 现在用不了 AI（${reasonPhrase(answer)}）。本地稿子照常能写能看。`
}

/**
 * 唯一的组装点。
 *
 * `selectedModel` 传进来的是**作者上一次选的**：它还在清单里就保留，不在了就退回后端给的
 * `default`（可能是 null——后端没给默认项时不许前端挑一个顶替，那会长出第二个默认模型产地，
 * 而界面会把顶替那项当成默认可用项，第一次调用就撞墙）。
 */
export function pickerFor(
  answer: InventoryAnswer | null,
  selectedModel: string | null
): ModelPicker {
  if (!answer) {
    return { options: [], selected: null, canSend: false, notice: unconfiguredNotice(null) }
  }

  if (answer.availability === 'unconfigured') {
    return { options: [], selected: null, canSend: false, notice: unconfiguredNotice(answer) }
  }

  if (answer.models.length === 0) {
    // 后端说 ready 却给不出任何一项：契约破了。这里不许猜一个"能用的"顶上。
    return {
      options: [],
      selected: null,
      canSend: false,
      notice: '⚠️ 本机配置说模型可用，却列不出任何一项（后端答得不成形）——本地稿子照常能写能看。',
    }
  }

  const picked =
    answer.models.find((model) => model.alias === selectedModel)?.alias ?? answer.default

  return {
    options: answer.models,
    selected: picked,
    canSend: picked !== null,
    notice: picked === null ? '本机配置没有给出默认模型，请先选一个再发送。' : '',
  }
}

/**
 * 该不该在提示那一行旁边给一个「去配置」的下一步（L0-2 b2）。
 *
 * 判据跟着后端那个原因码走，这里不重述"为什么不可用"：`no_model_key` 与 `config_unreadable`
 * 要做的**是同一件事**（粘一次 key），所以两档都给那个入口；而"后端还没答"与
 * "ready 却列不出项"不是缺 key，给按钮等于叫他去改一份没坏的东西。
 *
 * 它住在 `modelCatalog.ts` 而不是组件里：与上面那句 notice 是同一张原因码表的两个出口
 * （一句措辞、一个动作）。拆成两处各枚举一遍原因码，加档时迟早有一处漏。
 */
export function needsModelKeySetup(answer: InventoryAnswer | null): boolean {
  if (!answer) return false
  return answer.reason === 'no_model_key' || answer.reason === 'config_unreadable'
}
