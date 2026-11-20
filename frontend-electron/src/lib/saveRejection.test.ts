/**
 * `saveRejection.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"作者看不到那句人话"的几种具体形状：
 * · 把一个对象当文字显示 → 屏幕上出现 `{'reason': ...}` / [object Object]，指引全废；
 * · 把 `reason` 当话说给作者 → 界面出现 version_backup_failed 这种代码名；
 * · 后端没给人话时不兜底 → 一次保存失败在界面上毫无痕迹，而正文确实没写进去；
 * · 判据写成"有值就用" → 空串也会顶掉兜底，等于显示一条空白消息。
 *
 * ⚠️ 这里的形状是**量出来的**：全仓 HTTP 异常都过后端 `http_exception_handler`，
 * 它输出 `{success, code, message, data}`。上一版测试造的是 `data.detail` 那个
 * **盘上从不存在的形状**，于是"搬运后端那句人话"这件事测了个寂寞而全绿
 * （而 `saveRejectionText` 实际每次都落进兜底）。键名由后端那条跨语言封条对账
 * （`tests/test_error_message_channel.py`），这边只按送达客户端的那一份断。
 *
 * 那句话本身不住这里：它只有一个产地（后端 `project.py:_backup_refusal`）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { saveRejectionText } from './saveRejection.ts'

const FALLBACK = '这次没能保存到磁盘'

const BACKEND_MESSAGE =
  '上一版没能存进版本历史，所以这次改动被拒绝了：磁盘上的正文一个字没动，' +
  '你写的东西还在编辑器里。请先确认磁盘没有满、作品目录还能写入，再试一次。'

/** 送达客户端的那一份：`http_exception_handler` 的真实输出形状 */
function httpBody(message: unknown, extras?: unknown, code = 409) {
  return { success: false, code, message, data: extras ?? null }
}

function httpError(data: unknown, status = 409) {
  return { isAxiosError: true, response: { status, data } }
}

describe('后端给了人话：逐字照搬', () => {
  test('读 message，不读整个响应', () => {
    const text = saveRejectionText(
      httpError(httpBody(BACKEND_MESSAGE, { reason: 'version_backup_failed', chapter_id: 'chapter_00001' })),
      FALLBACK
    )
    assert.equal(text, BACKEND_MESSAGE)
    assert.ok(!text.includes('[object'), '把对象当文字显示 = 作者看不到任何指引')
    assert.ok(!text.includes('{'), '屏幕上不许出现 Python/JS 字面量')
    assert.ok(!text.includes('version_backup_failed'), 'reason 是代码名，不该上屏')
  })

  test('字符串响应原样用（那是我们自己写的中文）', () => {
    assert.equal(saveRejectionText(httpError(httpBody('未打开项目')), FALLBACK), '未打开项目')
  })

  test('给的话原样返回，不改写也不加前缀', () => {
    assert.equal(saveRejectionText(httpError(httpBody('这一章不存在')), 'X'), '这一章不存在')
  })
})

describe('后端没给人话：必须落到兜底，且不许炸', () => {
  test('只有 reason 没有 message 时不许把代码名说给作者', () => {
    assert.equal(
      saveRejectionText(httpError(httpBody(null, { reason: 'version_backup_failed' })), FALLBACK),
      FALLBACK
    )
  })

  test('响应里没有 message 时，不许从别的键猜一句', () => {
    // `detail` 是端点内部那个中间对象，出了异常处理器就不存在了。
    // 认它 = 认一个盘上不存在的形状，那正是上一版测试犯的错。
    assert.equal(
      saveRejectionText(httpError({ detail: '这一章不存在' }), FALLBACK),
      FALLBACK
    )
  })

  for (const [name, body] of [
    ['message 是空串', httpBody('')],
    ['message 只有空白', httpBody('   ')],
    ['message 是 null', httpBody(null)],
    ['message 是数字', httpBody(0)],
    ['message 是对象（处理器漏了改写）', httpBody({ reason: 'x', message: 'y' })],
    ['message 是数组', httpBody([])],
    ['整个 data 是 null', null],
    ['整个 data 是 undefined', undefined],
  ] as [string, unknown][]) {
    test(`响应体${name} → 兜底`, () => {
      assert.equal(saveRejectionText(httpError(body), FALLBACK), FALLBACK)
    })
  }

  for (const [name, err] of [
    ['undefined', undefined],
    ['null', null],
    ['普通 Error', new Error('Network Error')],
    ['裸字符串', 'boom'],
    ['没有 response 的 axios 错误', { isAxiosError: true, request: {} }],
  ] as [string, unknown][]) {
    test(`错误本身是${name} → 兜底`, () => {
      assert.equal(saveRejectionText(err, FALLBACK), FALLBACK)
    })
  }
})

describe('兜底不许被"取到了空话"顶掉', () => {
  test('取到的是空白等于没取到', () => {
    const text = saveRejectionText(httpError(httpBody(' \t ')), FALLBACK)
    assert.equal(text, FALLBACK)
    assert.ok(text.trim(), '界面上出现一条空消息，作者只会以为程序卡了')
  })
})
