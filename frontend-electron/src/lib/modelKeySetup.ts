/**
 * "配置模型 key" 那个弹窗里能脱离 React 验的那部分（上线清单 L0-2 b2）。
 *
 * 这个文件只做**搬运**：掩码、数字、那句话，全部原样取自后端的字段，一个算术都不做、
 * 一个字都不改写。两条理由都不是洁癖：
 *
 * ① 成本预告一旦在这里自己乘一遍，定价表任何一次调整都会让它漂开，而漂的方向是
 *    "显示得比实际便宜"——BYOK 最伤信任的一种错法（后端 `test_model_key_setup.py` 里
 *    钉的就是"算术只许住在后端"）。
 * ② 验真的结果已经按 reason 分成八档各说各的话（`app/services/model_verification.py`），
 *    前端再 `switch(reason)` 一次就有第二套字。所以这里只允许由 `ok` 决定**语气**，
 *    内容一律照后端那句话显示。
 *
 * 唯一显示出来的厂商侧文字是 `message`（后端写的中文）。`verification.detail` 是厂商原文
 * （常是英文）**不进界面**：作者能看懂的那句已经在 message 里了，把原文一起刷上去
 * 等于替他读错误。相反，400 的 `detail` 是我们自己后端写的一句中文，那个要显示。
 */

/** 验真的分档名：与后端 `model_verification.py` 的常量逐字对齐，是一份契约不是实现细节。 */
export type VerificationReason =
  | 'ok'
  | 'key_rejected'
  | 'insufficient_balance'
  | 'rate_limited'
  | 'model_unavailable'
  | 'network'
  /** 连上了，但厂商在 `VERIFY_TIMEOUT_SECONDS` 秒内没回话——与"连不上"是两件事 */
  | 'timeout'
  /** 本机这一侧：盘上根本没有这一家的 key（与"厂商拒了它"是两件事） */
  | 'no_local_key'
  | 'unexpected'

export interface Verification {
  ok: boolean
  reason: VerificationReason
  /** 后端给的那句人话：界面直接显示它，不改写、不重述、不另起一句 */
  message: string
  /** 厂商原文与状态码（不含 key）。刻意不进界面，见文件头。 */
  detail: string
}

/** 成本预告：数字都由后端算完，这里只印。 */
export interface CostPreview {
  /** false = 这一家没有可靠的定价数据，后端给的是 `null` 而不是 0（见 `costPreviewLine`）。 */
  known: boolean
  output_chars: number
  approx_output_tokens: number | null
  approx_cost_rmb: number | null
  scope: string
}

/** 自定义端点下的一个模型（工具能力与兼容开关是用户声明，见后端 `model_config.ModelEntry`）。 */
export interface ProviderModel {
  id: string
  label: string
  context_length: number
  max_output_tokens: number
  supports_tools: boolean
  compat: Record<string, string>
}

export interface ProviderCard {
  provider: string
  display_name: string
  key_page_url: string
  configured: boolean
  /** `model_config.mask()` 的产物：界面上能出现的只有它 */
  masked_key: string
  /** 内置别名。**卡片上不画它**——作者不需要在配 key 这一屏再认一遍模型名 */
  aliases: string[]
  /** 定价（后端算成本预告时用的那份）。界面不单独显示：显示的是 `cost_preview` 那一句。 */
  pricing: Record<string, number>
  cost_preview: CostPreview
  /** 用户自建的一家：界面上才有"编辑 / 删除"，也才显示 `base_url` 与模型清单 */
  custom: boolean
  base_url: string
  /** 这句非空 = 这个地址会把 key 用明文送出本机。话与判据都在后端一处产（`insecure_transport_verdict`） */
  transport_note: string
  models: ProviderModel[]
}

/** `GET /api/model-config` 的答复 */
export interface ModelConfigAnswer {
  providers: ProviderCard[]
  /** 非空 = 那份文件读不出来（与"还没配"是两件事，后端把它们分开给） */
  problem: string
  config_path: string
  /** 当前生效的默认模型（空串不会出现：后端总会给一个可用的别名） */
  default: string
  /** 用户选过的那个；空串 = 没选过，正在用内置默认 */
  selected: string
}

export type CardState = 'configured' | 'unconfigured'

/**
 * 卡片该画哪一副：只看后端那个布尔，**不拿 `masked_key` 是否为空去猜**。
 * 掩码对短 key 会退化成 `…xy`（`model_config.mask`），拿它当判据就把展示函数
 * 变成了"配没配"的第二个产地，而第一个产地答"配了"。
 */
export function cardStateOf(card: Pick<ProviderCard, 'configured'>): CardState {
  return card.configured ? 'configured' : 'unconfigured'
}

/**
 * 成本预告收成一行。数字照抄，不做换算、不做取整、不补零——
 * `0.009` 显示成 `¥0.009` 就是后端那个值，显示成 `¥0.01` 是前端改了口径。
 *
 * `known === false` 时**一个带货币符号的数字都不许出现**：`¥0` 读起来是"这家免费"，
 * 而 BYOK 里"显示得比实际便宜"是最伤信任的一种错法（作者是在账单到达时才发现我们说过谎）。
 * 这一格由后端给 `null`、这一行把它翻成"还不知道"，不是在猜价格。
 */
export function costPreviewLine(preview: CostPreview): string {
  if (!preview.known || preview.approx_cost_rmb === null) {
    return `价格：还不知道（${preview.scope}）`
  }
  return `写出 ${preview.output_chars} 字 ≈ ¥${preview.approx_cost_rmb}（${preview.scope}）`
}

/** 已配置那一行：**只有掩码**。未配置时返回空串——那格画的是输入框，不替它硬凑一句"没配"。 */
export function maskedKeyLine(card: ProviderCard): string {
  if (cardStateOf(card) !== 'configured') return ''
  return `已配置：${card.masked_key}`
}

/**
 * 一张卡片上会出现的全部纯文本行（渲染层用上面那两个函数各画一行，这里给它们做一次对账：
 * 这些行里出现 key 原文，就是渲染层越权，而不是"某个字段忘了脱敏"）。
 */
export function cardTextLines(card: ProviderCard): string[] {
  const lines: string[] = []
  const keyLine = maskedKeyLine(card)
  if (keyLine) lines.push(keyLine)
  lines.push(costPreviewLine(card.cost_preview))
  return lines
}

/** 外链那句话的文字：厂商名跟着 `display_name` 走，不写死 "DeepSeek"（卡片是数组画出来的）。 */
export function keyPageLabel(card: ProviderCard): string {
  return `去 ${card.display_name} 官网拿一把 key`
}

/**
 * 验真结果用哪一种语气。**只看 `ok`，不看 `reason`**——
 * 按 reason 分支就是在前端再起一套分档判据，而这套判据的产地在 `classify_failure`。
 */
export function verificationTone(verification: Verification): 'success' | 'danger' {
  return verification.ok ? 'success' : 'danger'
}

/** 验真那句话：逐字照抄，不去按 reason 补一句"所以你应该……"。 */
export function verificationText(verification: Verification): string {
  return verification.message
}

/**
 * key 存在哪儿：一句安心话，顺带解释"换一台电脑为什么要重填"。
 * 路径来自后端（`USER_DATA_DIR` 的产地只有那一处），所以这里不许硬编码 `~/.novelai`——
 * 写死了，将来换目录或换平台时界面就开始说谎。
 */
export function storageLine(configPath: string): string {
  return `key 只存在本机的一个文件里（${configPath}），不会跟着作品一起被导出或备份。换一台电脑要重新粘贴一次。`
}

/**
 * 那份配置读不出来时的那一行：`problem` 是后端写的中文，原样搬进来，
 * 只补一个"做什么能好"的动作（重新粘贴一次会覆盖那份文件）。
 * 空串 = 没问题，界面不占位。
 */
export function problemLine(problem: string): string {
  const text = problem.trim()
  if (!text) return ''
  return `这份配置现在读不出来：${text}。重新粘贴一次 key 就会把它覆盖掉。`
}

/**
 * 请求失败时界面上那一行：优先用后端那句人话，其次才是 axios 自己那句英文。
 *
 * ⚠️ 那句人话**不在 `detail` 里**（本仓的 `HTTPException` 被 `app/core/exceptions.py`
 * 统一重塑成 `{success, code, message, data}`，`detail` 换成了 `message`）——
 * 两个键都认，顺序照 `api/client.ts` 里那句 `errorData?.detail || errorData?.message`，
 * 只认 `detail` 的实现会把"deepseek 的 key 是空的"这种话咽掉，剩下一句
 * `Request failed with status code 400`：作者读不懂，也无从知道自己该重粘还是该点清除。
 *
 * 最后一级兜底是给"连信封都没有"的情况（网络断了、后端没起、我们这边等超时了）：
 * **axios 自己的话一律不上屏**。它有三句现成的英文——`Request failed with status code 400`、
 * `timeout of 30000ms exceeded`、`Network Error`——说的都是"我们这边没等到/没连上"，
 * 作者读不懂，而前两句出现的那一刻**后端多半已经把 key 存下了**（验真自带 25 秒上限，
 * 见后端 `VERIFY_TIMEOUT_SECONDS`），一句英文会让他以为整步失败，于是再粘一次。
 * 这一格只留我们自己写的那句中文：它说清了"没答上来"，也给了下一步（再试一次 / 稍后再开）。
 */
export function apiFailureText(error: unknown): string {
  const data = (error as { response?: { data?: { detail?: unknown; message?: unknown } } } | undefined)
    ?.response?.data
  for (const candidate of [data?.detail, data?.message]) {
    if (typeof candidate === 'string' && candidate.trim()) return candidate.trim()
  }
  return '这一步没做成（本机后端没答上来）。可以再试一次，或关掉这个窗口稍后再开。'
}
