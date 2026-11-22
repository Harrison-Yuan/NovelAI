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
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import { needsModelKeySetup, pickerFor, type InventoryAnswer, type ModelEntry } from './modelCatalog.ts'

/** 读组件源码（与 `toolPanel.test.ts` 里那条读 ToolWorkspace.tsx 的封条同一种写法）：
 *  这个仓的 `test:lib` 只有 node --test、没有 React 渲染夹具，而"入口在不在"恰好是
 *  一次删改就能弄丢、且丢了**不报错**的东西——只是那颗按钮没了、那一行话没人补。 */
function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码，剥掉注释（块注释含 JSX 里那种花括号包起来的写法、以及整行双斜杠）。
 *  与后端那条 AST 封条同一条规矩：**认动作，不认文本提及**。
 *  留着注释会两头都错——注释里写了"还没有配置模型 key"会被判成"组件重述了措辞"，
 *  而代码被删掉、注释留着时，"必须存在"那几条会照样绿（一条自证的封条）。 */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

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

describe('什么时候该给「去配置」那个下一步（b2）', () => {
  test('"还没配 key"与"配过但读不出来"都给：要做的动作是同一个', () => {
    assert.equal(
      needsModelKeySetup(
        answer({ availability: 'unconfigured', reason: 'no_model_key', models: [], default: null })
      ),
      true
    )
    assert.equal(
      needsModelKeySetup(
        answer({
          availability: 'unconfigured',
          reason: 'config_unreadable',
          detail: '不是合法的 JSON（JSONDecodeError）',
          models: [],
          default: null,
        })
      ),
      true
    )
  })

  test('后端还没答时不给：那一句讲的是"没答上来"，不是"缺 key"', () => {
    assert.equal(needsModelKeySetup(null), false)
  })

  test('ready 却不给默认项时不给：那份配置没坏，叫他改它就是把人支去查错的地方', () => {
    assert.equal(needsModelKeySetup(answer({ default: null })), false)
  })

  test('ready 却列不出任何一项时也不给（后端答得不成立，界面上没有能填的东西）', () => {
    assert.equal(needsModelKeySetup(answer({ models: [], default: null })), false)
  })
})

/**
 * b2 的入口封条：那一行话与那颗按钮必须**同时**出现在两处屏幕上。
 *
 * 为什么要钉源码：`ChatPanel` 只在有作品时才挂载，而"作者第一次打开应用"那一屏是
 * `EmptyEditor`。子代理交付时只接了 ChatPanel + UserMenu，我读源码才发现第二处入口对
 * 目标人群根本不存在——这类洞只有"入口在哪个文件里"这一层能挡住，纯函数测试看不见挂载条件。
 */
describe('封条：两处屏幕都得有那个入口', () => {
  const EMPTY_EDITOR = codeOnly(sourceOf('../components/editor/EmptyEditor.tsx'))
  const CHAT_PANEL = codeOnly(sourceOf('../components/chat/ChatPanel.tsx'))
  // v5.1 把输入那一排拆成了 `ChatInputBar`（打字不该牵动会话投影那棵树），那一行话与
  // 「去配置」按钮跟着搬了家。"同一屏"这件事从此由**两个文件合起来**成立：
  // 下面那条 `<ChatInputBar` 的断言就是这层证明——搬走可以，搬成一个没人挂的孤儿不行。
  const CHAT_INPUT_BAR = codeOnly(sourceOf('../components/chat/ChatInputBar.tsx'))
  const CHAT_SCREEN = `${CHAT_PANEL}\n${CHAT_INPUT_BAR}`

  for (const [name, src] of [
    ['EmptyEditor.tsx（作者第一次打开那一屏）', EMPTY_EDITOR],
    ['ChatPanel + ChatInputBar（有作品那一屏）', CHAT_SCREEN],
  ] as const) {
    test(`${name} 问清单、并按 needsKey 给出去配置按钮`, () => {
      assert.match(src, /useModelInventory/, '清单要从同一个 hook 来，别各写一遍取数时序')
      assert.match(src, /needsKey/, '「去配置」的判据要出自 needsModelKeySetup，不在组件里重述')
      assert.match(src, /openModelKeyDialog/, '同一屏就得给下一步，不能只报坏消息')
      assert.match(src, /picker\.notice|modelPicker\.notice/, '那一行话要用 pickerFor 组装的 notice')
    })
  }

  test('拆出去的输入区必须真被那一屏挂着（否则入口搬成了一个没人渲染的孤儿）', () => {
    assert.match(CHAT_PANEL, /<ChatInputBar\b/, 'ChatPanel 不再渲染输入那一排：那几个字与那一行话就不在一屏了')
  })

  test('入口不许无条件挂着：配好 key 之后那一屏要回到安静', () => {
    // EmptyEditor 里画 notice 的那一段必须被 needsKey 门控，否则配好之后还在喊"没配 key"
    assert.match(EMPTY_EDITOR, /needsKey\s*&&[\s\S]*picker\.notice/)
    // 拆出来的那一格同理：入口跟着 needsKey，不跟着就是"配好了还在喊没配好"
    assert.match(CHAT_INPUT_BAR, /needsKey\s*&&[\s\S]*去配置/)
  })

  test('判据与措辞不许在组件里重述：那一句"还没有配置模型 key"只许住在 modelCatalog.ts', () => {
    // 组件里再写一遍就有两套字：加一档原因时迟早有一处漏（与后端八档那条同一理由）
    const noRestatement = [
      EMPTY_EDITOR,
      CHAT_PANEL,
      CHAT_INPUT_BAR,
      codeOnly(sourceOf('../hooks/useModelInventory.ts')),
    ]
    for (const src of noRestatement) {
      assert.doesNotMatch(src, /还没有配置模型 key/)
    }
  })
})
