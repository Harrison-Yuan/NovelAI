/**
 * `modelCatalog.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"界面会说谎"那几种形状：没配 key 却说成照旧能用、配过但读不出来却叫作者"去配"
 * （他会再粘一次、还是不对）、作者上次选的模型已经不能用了还留着它、后端没给默认项却自己挑一个。
 * 判据本身不住这里（后端 `llm_config.desktop_aliases` + `model_catalog.py`），这里只验搬运与措辞。
 *
 * 3b 那一套"清单多旧 / 24 小时窗口"随 BYOK 一起消失了：配置在本机，不存在"对面改了"这回事。
 * 于是这里也**不再有任何**"窗口长度取自后端"的对拍——留着它就是在给一个不存在的概念写测试。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { pickerFor, type InventoryAnswer, type ModelEntry } from './modelCatalog.ts'

const FLASH: ModelEntry = {
  alias: 'test-flash',
  provider: 'deepseek',
  context_length: 100_000,
  max_output_tokens: 8_000,
}
const PRO: ModelEntry = {
  alias: 'test-pro',
  provider: 'deepseek',
  context_length: 200_000,
  max_output_tokens: 16_000,
}

function answer(overrides: Partial<InventoryAnswer> = {}): InventoryAnswer {
  return {
    availability: 'ready',
    reason: 'ok',
    detail: '',
    models: [FLASH, PRO],
    default: 'test-flash',
    providers_configured: ['deepseek'],
    ...overrides,
  }
}

describe('配了 key 时', () => {
  test('选项就是本机清单给的那几项，默认项采纳它的', () => {
    const picker = pickerFor(answer(), null)
    assert.deepEqual(picker.options.map((m) => m.alias), ['test-flash', 'test-pro'])
    assert.equal(picker.selected, 'test-flash')
    assert.equal(picker.canSend, true)
    assert.equal(picker.notice, '', '一切正常时不该占一行说明')
  })

  test('作者上次选的模型若还在清单里就保留，不被默认项覆盖', () => {
    assert.equal(pickerFor(answer(), 'test-pro').selected, 'test-pro')
  })

  test('作者上次选的模型已经不能用了就退回默认项', () => {
    const picker = pickerFor(answer(), 'gpt-4o')
    assert.equal(picker.selected, 'test-flash', '留着一个不可选项 = 下一次调用必失败')
  })

  test('后端没给默认项时不许前端挑一个顶替', () => {
    const picker = pickerFor(answer({ default: null }), null)
    assert.equal(picker.selected, null)
    assert.equal(picker.canSend, false, '没选过又没有默认项，就该让人先选')
    assert.match(picker.notice, /请先选一个/)
  })

  test('说"可用"却列不出任何一项时，不许猜一个能用的顶上', () => {
    const picker = pickerFor(answer({ models: [], default: null }), null)
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /列不出任何一项/)
    assert.match(picker.notice, /本地稿子照常能写能看/)
  })
})

describe('没配 key 时', () => {
  test('那句话点名"还没有配置模型 key"，并给出做什么能好', () => {
    const picker = pickerFor(
      answer({
        availability: 'unconfigured',
        reason: 'no_model_key',
        models: [],
        default: null,
        providers_configured: [],
      }),
      null
    )
    assert.deepEqual(picker.options, [], '没配 key 不画成"照旧能用"')
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /还没有配置模型 key/)
    assert.match(picker.notice, /粘贴你的 DeepSeek API key/, '要说清去哪儿填')
    assert.match(picker.notice, /本地稿子照常能写能看/, '第 6 格：不能只报坏消息')
  })

  test('缺 key 不等于网络问题——那句话里不许出现"联网/查网络"', () => {
    const picker = pickerFor(
      answer({ availability: 'unconfigured', reason: 'no_model_key', models: [], default: null }),
      null
    )
    assert.doesNotMatch(picker.notice, /网络|联网|代理/, '这台机器的问题是配置，不是连接')
  })

  test('配过但读不出来是另一句话：叫他重新粘贴，而不是叫他"去配"', () => {
    const picker = pickerFor(
      answer({
        availability: 'unconfigured',
        reason: 'config_unreadable',
        detail: '不是合法的 JSON（JSONDecodeError）',
        models: [],
        default: null,
      }),
      null
    )
    assert.match(picker.notice, /读不出来/)
    assert.match(picker.notice, /重新粘贴一次/, '他已经配过了，再说"去配一次"就是让他绕圈')
    assert.doesNotMatch(picker.notice, /还没有配置模型 key/)
  })

  test('原因之外的档位不许静默：给一句说实话的话', () => {
    const picker = pickerFor(
      answer({ availability: 'unconfigured', reason: 'ok', models: [], default: null }),
      null
    )
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /用不了 AI/)
    assert.match(picker.notice, /本地稿子照常能写能看/)
  })

  test('后端还没答时也在说话，不许留一行空白', () => {
    const picker = pickerFor(null, null)
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /还没有关于模型可用性的答复/)
    assert.match(picker.notice, /本地稿子照常能写能看/)
  })
})
