/**
 * `modelKeySetup.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"搬运搬错了"那几种形状，每种都有具体的坏法：
 * · 前端自己算钱 → 定价表一调它就漂，而漂的方向是"显示得比实际便宜"（账单对不上时作者
 *   只会更怀疑）；
 * · 按 `reason` 重述一套话 → 两档说了同一句话，作者就照着做错的那件事（后端
 *   `test_the_eight_reasons_say_eight_different_things` 是同一件事的另一半）；
 * · 把 key 原文刷上屏 → 泄的是作者的钱和信任；
 * · 拿掩码当"配没配"的判据 → 界面上多出一个"配置状态"的产地，它会与那份文件各说一套。
 *
 * 判据本身一处都不住这里：分档在 `model_verification.classify_failure`、
 * 掩码在 `model_config.mask`、成本在 `LLMConfig.estimate_cost_rmb`。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  apiFailureText,
  cardStateOf,
  cardTextLines,
  costPreviewLine,
  keyPageLabel,
  maskedKeyLine,
  problemLine,
  storageLine,
  verificationText,
  verificationTone,
  type CostPreview,
  type ProviderCard,
  type Verification,
  type VerificationReason,
} from './modelKeySetup.ts'

/** 一把**真 key 的形状**。它一旦出现在任何渲染文本里，就是泄露。 */
const REAL_KEY = 'sk-abcdefghij1234567890'

const PREVIEW: CostPreview = {
  known: true,
  output_chars: 3000,
  approx_output_tokens: 4500,
  approx_cost_rmb: 0.009,
  scope: '只按输出估，不含输入上下文（那部分随书与轮次变）',
}

function card(overrides: Partial<ProviderCard> = {}): ProviderCard {
  return {
    provider: 'deepseek',
    display_name: 'DeepSeek',
    key_page_url: 'https://platform.deepseek.com/api_keys',
    configured: true,
    masked_key: 'sk-…c2c4',
    aliases: ['deepseek', 'deepseek-v4-flash', 'deepseek-v4-pro'],
    pricing: { cache_hit_input: 0.02, input: 1.0, output: 2.0 },
    cost_preview: PREVIEW,
    custom: false,
    base_url: '',
    transport_note: '',
    models: [],
    ...overrides,
  }
}

function verdict(overrides: Partial<Verification> = {}): Verification {
  return {
    ok: false,
    reason: 'key_rejected',
    message: '这把 key 被 DeepSeek 拒了。',
    detail: 'HTTP 401',
    ...overrides,
  }
}

describe('成本预告那一行', () => {
  test('数字与口径全部照抄后端：0.009 就印 ¥0.009，不取整不补零', () => {
    const line = costPreviewLine(PREVIEW)
    assert.ok(line.includes('3000'), 'output_chars 没原样搬过来')
    assert.ok(line.includes('¥0.009'), 'approx_cost_rmb 被改写了')
    assert.ok(line.includes(PREVIEW.scope), 'scope 没搬过来：作者会把这句当下限以外的东西')
  })

  test('0.0089 与 0.1 各印各的，说明这里没有"保留两位"这种再加工', () => {
    assert.ok(costPreviewLine({ ...PREVIEW, approx_cost_rmb: 0.0089 }).includes('0.0089'))
    assert.ok(costPreviewLine({ ...PREVIEW, approx_cost_rmb: 0.1 }).includes('¥0.1（'))
  })

  test('token 数翻倍而钱没变，那句话一个字都不变——证明没有前端自己的乘法', () => {
    assert.equal(costPreviewLine({ ...PREVIEW, approx_output_tokens: 99_000 }), costPreviewLine(PREVIEW))
    assert.equal(costPreviewLine({ ...PREVIEW, output_chars: 100_000 }), `写出 100000 字 ≈ ¥0.009（${PREVIEW.scope}）`)
  })

  test('后端说"不知道价格"时，这一行里不许出现任何带货币符号的数字', () => {
    // 上一版的形状是让没定价的厂商落到 0，界面照搬就成了「写出 3000 字 ≈ ¥0」——
    // 在 BYOK 里"显示得比实际便宜"是最伤信任的错法：作者是在收到账单那一刻发现我们说过谎的。
    const unknown: CostPreview = {
      known: false,
      output_chars: 3000,
      approx_output_tokens: null,
      approx_cost_rmb: null,
      scope: '这一家还没有可靠的定价数据，这里不猜价格（不代表免费）',
    }

    const line = costPreviewLine(unknown)

    assert.ok(!line.includes('¥'), `那一行里出现了钱数：${line}`)
    assert.ok(!line.includes('0'), `那一行里出现了 0（会被读成免费）：${line}`)
    assert.match(line, /不知道/)
    assert.match(line, /不代表免费/, '后端那句"不代表免费"必须搬过来，它正是这一格最容易的误读')
  })

  test('后端说 known 却不给数字（契约破了）时，也不许印出一个数', () => {
    // `known` 是后端写的，`approx_cost_rmb` 的类型是 `number | null`：两个字段各说一套时
    // 只认后者——印出 `¥null` 会让作者以为"这个窗口坏了"，而真相是我们不知道价格。
    const line = costPreviewLine({ ...PREVIEW, known: true, approx_cost_rmb: null })
    assert.match(line, /不知道/)
    assert.ok(!line.includes('¥'), `那一行里出现了钱数：${line}`)
    assert.ok(!line.includes('null'), `null 被印成了字面量：${line}`)
  })

  test('后端换口径时这句话跟着换，而不是留着界面上写死的那句', () => {
    assert.match(
      costPreviewLine({ ...PREVIEW, scope: '含输入上下文' }),
      /含输入上下文/,
      'scope 被前端写死了就是第二个口径产地'
    )
  })
})

describe('卡片该画哪一副', () => {
  test('只看后端的 configured', () => {
    assert.equal(cardStateOf(card({ configured: true })), 'configured')
    assert.equal(cardStateOf(card({ configured: false })), 'unconfigured')
  })

  test('掩码为空也不改判：那格该由后端解释，不由界面猜', () => {
    assert.equal(cardStateOf(card({ configured: true, masked_key: '' })), 'configured')
  })

  test('后端说没配时，掩码再像"配过"也不算配过', () => {
    assert.equal(cardStateOf(card({ configured: false, masked_key: 'sk-…zzzz' })), 'unconfigured')
    assert.equal(maskedKeyLine(card({ configured: false })), '', '未配置那格不硬凑一句"已配置"')
  })

  test('已配置那一行逐字带上后端给的掩码', () => {
    assert.equal(maskedKeyLine(card()), '已配置：sk-…c2c4')
  })

  test('厂商名跟着 display_name 走，不写死 DeepSeek', () => {
    assert.equal(keyPageLabel(card()), '去 DeepSeek 官网拿一把 key')
    assert.match(keyPageLabel(card({ display_name: 'Kimi' })), /Kimi/)
  })
})

describe('key 只能以掩码出现', () => {
  test('整张卡片的文本里没有 key 原文，即便后端多给了一个 api_key 字段', () => {
    const polluted = { ...card(), api_key: REAL_KEY } as ProviderCard
    assert.ok(!cardTextLines(polluted).join('\n').includes(REAL_KEY), '渲染层读了凭据字段')
  })

  test('未配置那张卡片同样带不出原文', () => {
    const polluted = { ...card({ configured: false }), api_key: REAL_KEY } as ProviderCard
    assert.ok(!cardTextLines(polluted).join('\n').includes(REAL_KEY))
  })

  test('这一屏不画别名，也不画原始定价表（那些是后端算成本用的）', () => {
    const text = cardTextLines(card()).join('\n')
    assert.ok(!text.includes('deepseek-v4-flash'), '别名上了配 key 这一屏：作者要多认一组名字')
    assert.ok(!text.includes('0.02'), '原始定价表被印上去了')
  })
})

describe('验真结果：内容照搬，只有语气归前端', () => {
  /** 八档各给一句后端那样的话（句子是随便造的，重点是**它们互不相同**）。
   *  这份名单与后端 `model_verification.py` 的 `REASON_*` 由后端那条跨仓封条对账，
   *  这里漏一个就红——加一档时"前端契约没跟着改"是最容易悄悄发生的一种漂。 */
  const EIGHT: Array<[VerificationReason, string]> = [
    ['ok', '能用了。厂商认这把 key。'],
    ['key_rejected', '这把 key 被 DeepSeek 拒了。'],
    ['insufficient_balance', 'DeepSeek 说这个账户余额不足。'],
    ['rate_limited', 'DeepSeek 暂时限流（429）。'],
    ['model_unavailable', '这把 key 用不了那个模型。'],
    ['network', '连不上 DeepSeek（不是配置被拒）。'],
    ['timeout', 'DeepSeek 在 25 秒内没回话（key 已经存下来了）。'],
    ['no_local_key', '本机还没有这一家的 key（重新粘一次就行）。'],
  ]

  test('每档输出的就是后端那句，一个字不多一个字不少', () => {
    for (const [reason, message] of EIGHT) {
      assert.equal(verificationText(verdict({ reason, message, ok: reason === 'ok' })), message)
    }
  })

  test('八档经过界面之后仍然各说各的话（不许有两档并成一句）', () => {
    const shown = EIGHT.map(([reason, message]) =>
      verificationText(verdict({ reason, message, ok: reason === 'ok' }))
    )
    assert.equal(new Set(shown).size, EIGHT.length, '有两档说了同一句话')
  })

  test('语气只看 ok，不看 reason——按 reason 分色就是又起一套分档', () => {
    assert.equal(verificationTone(verdict({ ok: true, reason: 'network' })), 'success')
    assert.equal(verificationTone(verdict({ ok: false, reason: 'ok' })), 'danger')
    assert.equal(verificationTone(verdict({ ok: false, reason: 'rate_limited' })), 'danger')
  })

  test('厂商原文不进界面：那一行里没有 detail', () => {
    const v = verdict({ detail: 'Error code: 401 - {"error":{"message":"Authentication Fails"}}' })
    assert.ok(!verificationText(v).includes('Error code'))
  })
})

describe('那两句安心话与那句故障话', () => {
  test('配置位置用后端给的路径，不硬编码目录', () => {
    const path = '/tmp/隔离夹具/model_config.json'
    assert.ok(storageLine(path).includes(path))
    // 换一条路径，那句话就跟着换——写死 `~/.novelai` 的实现做不到这件事
    assert.ok(!storageLine(path).includes('~/.novelai'))
  })

  test('没问题时不占位', () => {
    assert.equal(problemLine(''), '')
    assert.equal(problemLine('   '), '')
  })

  test('那份配置读不出来时，原样带上后端那句原因', () => {
    const problem = '不是合法的 JSON（JSONDecodeError）'
    assert.ok(problemLine(problem).includes(problem))
    assert.match(problemLine(problem), /重新粘贴/)
  })
})

describe('请求失败那一行', () => {
  /** 本仓的真实信封：`HTTPException` 被 exceptions.py 重塑成 `{success, code, message, data}` */
  test('400 那句中文在 `message` 里也要拿得到（只认 detail 会把它咽掉）', () => {
    const text = apiFailureText({
      response: {
        data: { success: false, code: 400, message: 'deepseek 的 key 是空的：要撤掉请用清除', data: null },
      },
      message: 'Request failed with status code 400',
    })
    assert.equal(text, 'deepseek 的 key 是空的：要撤掉请用清除')
  })

  test('有 `detail` 时按 client.ts 的顺序先认它', () => {
    const text = apiFailureText({
      response: { data: { detail: '不认识模型 provider「mistral」', message: '别的' } },
    })
    assert.equal(text, '不认识模型 provider「mistral」')
  })

  test('axios 自己那句 "Request failed with status code 400" 不算人话，不许直接上屏', () => {
    const text = apiFailureText({ message: 'Request failed with status code 400' })
    assert.doesNotMatch(text, /Request failed/)
    assert.match(text, /没做成/)
  })

  test('axios 那三句英文都不许上屏（timeout / Network Error / Request failed）', () => {
    // 原判据（本格子第一版）写的是"超时那句保留原话：那至少说清了是没连上"。
    // 换尺子之后这条被推翻：作者读不懂 `timeout of 30000ms exceeded`，
    // 而它出现的那一刻**后端多半已经把 key 存下了**（验真自带 25 秒上限）——
    // 一句英文让他以为整步失败，于是再粘一次。那句中文兜底说的是同一件事，但他能照做。
    for (const own of [
      'timeout of 30000ms exceeded',
      'Network Error',
      'Request failed with status code 400',
    ]) {
      const text = apiFailureText({ message: own })
      assert.doesNotMatch(text, /timeout of|Network Error|Request failed/, `${own} 被原样印上去了`)
      assert.match(text, /没做成/, `${own} 没有换成人话`)
    }
  })

  test('什么都没有时给一句兜底，不许露出 undefined 或异常类名', () => {
    for (const bad of [null, undefined, {}, new Error('')]) {
      const text = apiFailureText(bad)
      assert.ok(text.trim().length > 0, '空行：作者会以为按钮坏了')
      assert.doesNotMatch(text, /undefined|\[object|Error/)
    }
  })

  test('detail 不是字符串时不许把对象印上去', () => {
    const text = apiFailureText({
      response: { data: { detail: { code: 'x' }, message: { nested: 1 } } },
      message: 'Network Error',
    })
    assert.doesNotMatch(text, /\[object|code|nested/, '对象被模板字符串拼上屏了')
    assert.match(text, /没做成/)
  })
})
