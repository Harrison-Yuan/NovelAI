/**
 * `approveLandPending.ts` 的化身测试 —— `npm run test:lib`
 *
 * 这枚开关是**授权入口**，所以这里钉的全是"授权说错了一次会怎样"那几种形状：
 * · 没有待审项还把开关摆出来 → 作者为一个空集点头；
 * · 数字与顶栏那个 N 不是同一份数法 → 他批的不是他看见的那一批（两处数法迟早各说一套）；
 * · 勾选残留到下一句 → 一次点头变成永久放行（后端凭据绑的是**那一轮**）；
 * · 提示里造一个界面上不存在的按钮名 → 作者照着那句话去找一个找不到的东西；
 * · 记住上次的勾选 → 后端那条"缺省 false"的不变量在前端被偷偷改掉。
 *
 * 判据本身不住这里：授权的**内容**由后端在会话锁内快照
 * （`app/api/endpoints/ws_agent.py` 的 `/chat` → `sse_event_generator` + `pending_approval.mint`），
 * 前端只负责送出一个布尔。这里也没有 React 渲染夹具（该仓只有 node --test），
 * 所以"入口在不在、字段长在哪一行"用**读源码的封条**钉 —— 与 `modelCatalog.test.ts` /
 * `rightPanel.test.ts` 同一个理由：那类东西一次删改就丢，且丢了不报错。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  approveLandPendingLabel,
  approveLandPendingNotice,
  showApproveLandPending,
  spendApproveLandPending,
} from './approveLandPending.ts'

function sourceOf(relPath: string): string {
  return readFileSync(fileURLToPath(new URL(relPath, import.meta.url)), 'utf8')
}

/** 只留代码、剥掉注释（与 `unsentInput.test.ts` 里那个同名函数同一条规矩：
 *  **认动作不认文本提及** —— 把调用删掉、注释留着，"必须存在"那几条就该红。 */
function codeOnly(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

const INPUT_BAR = codeOnly(sourceOf('../components/chat/ChatInputBar.tsx'))
const CHAT_PANEL = codeOnly(sourceOf('../components/chat/ChatPanel.tsx'))
const CHAT_STORE = codeOnly(sourceOf('../stores/chat.store.ts'))
const STREAM_HOOK = codeOnly(sourceOf('../hooks/useChatStream.ts'))
const SSE_CLIENT = codeOnly(sourceOf('../api/sse.client.ts'))
const INLINE_BAR = codeOnly(sourceOf('../components/editor/ProposalInlineBar.tsx'))

describe('什么时候给这枚开关', () => {
  test('当前聚焦章有待审项才给', () => {
    assert.equal(showApproveLandPending(12), true)
    assert.equal(showApproveLandPending(1), true, '只剩一处也是"作者眼前摊着一批改动"')
  })

  test('没有待审项就不给：不画一个灰掉的、点了没反应的开关', () => {
    assert.equal(showApproveLandPending(0), false)
  })

  test('开关那句话带处数，数字就是作者点头的对象', () => {
    assert.equal(approveLandPendingLabel(12), '同时保留本章 12 处待审改动')
    assert.match(approveLandPendingLabel(3), /3 处/)
  })
})

describe('一次一投', () => {
  test('勾着 ⇒ 本轮送出 true，而界面上留下的是 false', () => {
    assert.deepEqual(spendApproveLandPending(true), { sent: true, next: false })
  })

  test('没勾 ⇒ 送出 false（后端缺省也是 false，但这里要显式说没有）', () => {
    assert.deepEqual(spendApproveLandPending(false), { sent: false, next: false })
  })

  test('next 恒为 false：残留的勾选等于把授权偷偷带进下一轮', () => {
    for (const checked of [true, false]) {
      assert.equal(spendApproveLandPending(checked).next, false, `checked=${checked}`)
    }
  })
})

describe('那句提示要说的事（并且只点界面上真有的东西）', () => {
  const notice = approveLandPendingNotice(12)

  test('说清勾了之后发生什么：这一轮 agent 能把摊开的改动直接写进正文', () => {
    assert.match(notice, /这一轮|那一轮/)
    assert.match(notice, /agent/i)
    assert.match(notice, /直接写进正文/)
    assert.match(notice, /12 处/, '提示里也要带着他批的那个数量')
  })

  test('说清只算这一次', () => {
    assert.match(notice, /只算这一次|只对本轮|只这一次/)
    assert.match(notice, /自动回到未勾选|自动取消/)
  })

  test('说清不勾照样能落这批改动，并点名顶栏那个真的按钮', () => {
    assert.match(notice, /全保留/, '「全保留」是界面上真实存在的批量入口')
    assert.match(notice, /不勾/)
    // 逐处那一层在界面上是 ✓ / ✗ **图标**（title 才是「保留这处改动」），没有文字按钮
    assert.match(notice, /✓/)
  })

  test('说清默认不勾是有意的（否则作者会以为是漏了什么）', () => {
    assert.match(notice, /默认不勾/)
    assert.match(notice, /没看 diff 就点头|整批放行/)
  })

  test('不许造一个界面上不存在的按钮名', () => {
    // 本仓立过这条判据：提示里出现的控件名必须与界面一致。
    // 逐处那两枚是图标，所以"按钮"这个字只许跟着「全保留」出现。
    assert.doesNotMatch(notice, /「(保留这处改动|撤回这处改动|逐处保留|接受|Accept)」?按钮/)
    assert.doesNotMatch(notice, /审阅模式/, '那个开关早就没了（见 ProposalInlineBar.tsx 顶部）')
  })

  test('封条：提示里点名的「全保留」必须还长在顶栏上', () => {
    // 文案与界面分家的方向是：批量按钮改了名或删掉，而提示还在教作者点一个不存在的东西。
    assert.match(INLINE_BAR, /\n\s*全保留\s*\n/, 'ProposalInlineBar 里那个按钮的文字变了')
  })

  test('封条：措辞只许住在本模块，组件里不许重述一遍', () => {
    for (const [name, src] of [
      ['ChatInputBar.tsx', INPUT_BAR],
      ['ChatPanel.tsx', CHAT_PANEL],
    ] as const) {
      assert.doesNotMatch(src, /没看 diff 就点头/, `${name} 里重述了一遍那句解释`)
    }
  })
})

describe('封条：请求体那一个字段', () => {
  test('字段名逐字是 approve_land_pending，且就长在唯一的 body 构造处', () => {
    const body = /body:\s*JSON\.stringify\(\{([\s\S]*?)\}\)/.exec(SSE_CLIENT)
    assert.ok(body, '没读到 body 那一行 —— 选择器失效了，这条封条就成了摆设')
    assert.match(body[1], /approve_land_pending:\s*approveLandPending\b/)
    // 原有那三个字一个都不能少：这枚开关是**加**上去的，不是把载荷换掉
    for (const key of ['message', 'session_id', 'context']) {
      assert.match(body[1], new RegExp(`\\b${key}[,:]`), `请求体少了 ${key}`)
    }
  })

  test('传输层与 hook 的入参都缺省 false（默认关闭不靠调用方记得传）', () => {
    assert.match(SSE_CLIENT, /approveLandPending: boolean = false/)
    assert.match(STREAM_HOOK, /approveLandPending: boolean = false/)
  })

  test('勾选的值必须一路送到传输层，而不是半路自己判', () => {
    assert.match(STREAM_HOOK, /connectToChatSSE\(\s*message,[\s\S]*?approveLandPending\s*\)/)
    assert.match(CHAT_PANEL, /send\(\s*text,[\s\S]*?\bsent\b\s*\)/, '按下发送那一刻读出的值要送出去')
  })

  test('全仓只有一处 chat 请求体的构造点', () => {
    const hits = SSE_CLIENT.match(/body:\s*JSON\.stringify/g) || []
    assert.equal(hits.length, 1, 'body 出现第二个构造点 ⇒ 授权位迟早只在一处加上')
  })
})

describe('封条：默认关闭、不记住、一次一投', () => {
  test('store 里初值是 false，而且整个 store 不接 persist', () => {
    assert.match(CHAT_STORE, /approveLandPending:\s*false/)
    assert.doesNotMatch(CHAT_STORE, /persist/, '记住上次的勾选 = 把后端的"缺省 false"改成"缺省上次的值"')
  })

  test('ChatPanel 花掉勾选时是无条件写回（勾没勾都不该留下 true）', () => {
    assert.match(
      CHAT_PANEL,
      /const \{ sent, next \} = spendApproveLandPending\(useChatStore\.getState\(\)\.approveLandPending\)/
    )
    assert.match(CHAT_PANEL, /setApproveLandPending\(next\)/)
    // 写回必须在 `send` 之前：清在成功回调里的话，失败与取消那两条路就留着勾选
    const resetAt = CHAT_PANEL.indexOf('setApproveLandPending(next)')
    const sendAt = CHAT_PANEL.indexOf('void send(')
    assert.ok(resetAt >= 0 && resetAt < sendAt, '勾选在发送之后才清 —— 失败/取消那两条路会残留')
  })

  test('开关由待审项门控渲染，数法取 selectInlineHunks（不许自己再算一套）', () => {
    assert.match(INPUT_BAR, /selectInlineHunks\(proposals, proposalChapterId\)\.length/)
    assert.doesNotMatch(
      INPUT_BAR,
      /proposals\.reduce|\.hunks\.length/,
      '组件里自己累加 hunk 数就是第二套数法：它和顶栏那个 N 迟早各说一套'
    )
    assert.match(INPUT_BAR, /showApproveLandPending\(pendingHunks\)\s*&&/, '渲染判据要走同一个函数')
    assert.match(INPUT_BAR, /checked=\{approveLandPending\}/)
    assert.match(INPUT_BAR, /setApproveLandPending\(e\.target\.checked\)/)
  })

  test('开关消失（本章处理完 / 换章）时勾选跟着归零，不留一个看不见的授权', () => {
    assert.match(
      INPUT_BAR,
      /if \(approveLandPending && !showApproveLandPending\(pendingHunks\)\) setApproveLandPending\(false\)/
    )
  })

  test('ChatPanel 不订阅这个值，只订阅写它的函数（投影树不该跟着勾选重渲染）', () => {
    assert.doesNotMatch(
      CHAT_PANEL,
      /useChatStore\(\(s\) => s\.approveLandPending\)/,
      '订阅了值：作者每勾一次就把上面那棵会话投影树重渲染一遍'
    )
    assert.match(CHAT_PANEL, /useChatStore\(\(s\) => s\.setApproveLandPending\)/)
  })
})
