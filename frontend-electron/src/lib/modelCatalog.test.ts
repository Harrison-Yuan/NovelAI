/**
 * `modelCatalog.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"界面会说谎"那几种形状：拿不到清单却说成照旧能用、平台答了空清单却提示去查网络、
 * 作者上次选的模型已被下架还留着它、平台没给默认项却自己挑一个。
 * 分级判据本身不住这里（后端 `services/model_inventory.py`），这里只验搬运与措辞。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { humanAge, pickerFor, type InventoryAnswer, type ModelEntry } from './modelCatalog.ts'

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
    availability: 'fresh',
    reason: 'ok',
    detail: '',
    models: [FLASH, PRO],
    default: 'test-flash',
    age_seconds: 5,
    stale_after_seconds: 86_400,
    ...overrides,
  }
}

describe('清单可用时', () => {
  test('选项就是平台给的那几项，默认项采纳平台的', () => {
    const picker = pickerFor(answer(), null)
    assert.deepEqual(picker.options.map((m) => m.alias), ['test-flash', 'test-pro'])
    assert.equal(picker.selected, 'test-flash')
    assert.equal(picker.canSend, true)
    assert.equal(picker.notice, '', '一切正常时不该占一行说明')
  })

  test('作者上次选的模型若还在清单里就保留，不被默认项覆盖', () => {
    assert.equal(pickerFor(answer(), 'test-pro').selected, 'test-pro')
  })

  test('作者上次选的模型被下架了就退回平台默认项', () => {
    const picker = pickerFor(answer(), 'gpt-4o')
    assert.equal(picker.selected, 'test-flash', '留着一个不可选项 = 下一次调用必 500')
  })

  test('平台没给默认项时不许前端挑一个顶替', () => {
    const picker = pickerFor(answer({ default: null }), null)
    assert.equal(picker.selected, null)
    assert.equal(picker.canSend, false, '没选过又没有默认项，就该让人先选')
    assert.match(picker.notice, /请先选一个/)
  })

  test('旧清单仍在用，但那句话必须说明它旧', () => {
    const picker = pickerFor(
      answer({ availability: 'stale', reason: 'network', age_seconds: 7200 }),
      null
    )
    assert.equal(picker.options.length, 2, '窗口内继续用旧清单')
    assert.match(picker.notice, /2 小时前问到的/)
    assert.match(picker.notice, /没能重新确认/)
  })

  test('那句话里的窗口长度取自后端，不在前端写死"一天"', () => {
    const picker = pickerFor(
      answer({ availability: 'stale', reason: 'network', age_seconds: 900, stale_after_seconds: 7200 }),
      null
    )
    assert.match(picker.notice, /15 分钟前问到的/)
    assert.match(picker.notice, /超过 2 小时/)
    assert.doesNotMatch(picker.notice, /一天/, '文案里写死时长就是第二个"窗口"产地')
  })

  test('平台答了空清单时说"没有可服务的模型"，而不是叫作者去查网络', () => {
    const picker = pickerFor(answer({ models: [], default: null }), null)
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /没有可服务的模型/)
    assert.doesNotMatch(picker.notice, /拿不到/, '这是问到了的答复，不是获取失败')
    assert.doesNotMatch(picker.notice, /检查网络/)
  })
})

describe('清单拿不到时', () => {
  test('超窗的旧清单不作为可用项给出，并把上次成功的时间说出来', () => {
    const picker = pickerFor(
      answer({ availability: 'unavailable', reason: 'network', age_seconds: 25 * 3600, models: [], default: null }),
      null
    )
    assert.deepEqual(picker.options, [], '"我们不知道哪个能用"不许画成"照旧能用"')
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /上次成功：1 天前/)
    assert.match(picker.notice, /联网后会自己恢复/)
    assert.match(picker.notice, /本地稿子照常能写能看/, '第 6 格：不能只报坏消息')
  })

  test('从未成功过与"上次成功是几天前"是两句话', () => {
    const never = pickerFor(
      answer({ availability: 'unavailable', reason: 'never', age_seconds: null, models: [], default: null }),
      null
    )
    assert.match(never.notice, /上次成功：从未成功过/)
  })

  test('没登录与连不上分开说（各自动作不同）', () => {
    const noCredential = pickerFor(
      answer({ availability: 'unavailable', reason: 'no_credential', age_seconds: null, models: [], default: null }),
      null
    )
    assert.match(noCredential.notice, /未登录/)
    assert.match(noCredential.notice, /登录后自动恢复/)

    const noUrl = pickerFor(
      answer({ availability: 'unavailable', reason: 'no_gateway_url', detail: '缺 AINOVEL_GATEWAY_URL', age_seconds: null, models: [], default: null }),
      null
    )
    assert.match(noUrl.notice, /没有配置推理网关地址/)
    assert.doesNotMatch(noUrl.notice, /联网/, '这台机器的问题是配置，不是网络')
  })

  test('平台侧的错就说平台的错，不推给作者', () => {
    const gateway = pickerFor(
      answer({ availability: 'unavailable', reason: 'gateway_status', detail: '500', age_seconds: 3600, models: [], default: null }),
      null
    )
    assert.match(gateway.notice, /平台这次没能给出模型清单/)
    assert.match(gateway.notice, /答了 500/)
  })

  test('还没拉回来时也在说话，不许留一行空白', () => {
    const picker = pickerFor(null, null)
    assert.equal(picker.canSend, false)
    assert.match(picker.notice, /还没有关于模型可用性的答复/)
    assert.match(picker.notice, /本地稿子照常能写能看/)
  })
})

describe('时间怎么说', () => {
  test('四档口语，不给作者看秒数', () => {
    assert.equal(humanAge(null), '从未成功过')
    assert.equal(humanAge(30), '刚刚')
    assert.equal(humanAge(12 * 60), '12 分钟前')
    assert.equal(humanAge(3 * 3600), '3 小时前')
    assert.equal(humanAge(3 * 86_400 + 4000), '3 天前')
  })
})
