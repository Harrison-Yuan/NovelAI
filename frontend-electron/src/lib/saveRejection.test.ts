/**
 * `saveRejection.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的全是"作者看不到那句人话"的几种具体形状：
 * · 把结构体 detail 整个当文字显示 → 屏幕上出现 [object Object]，指引全废；
 * · 把 `reason` 当话说给作者 → 界面出现 version_backup_failed 这种代码名；
 * · 后端没给人话时不兜底 → 一次保存失败在界面上毫无痕迹，而正文确实没写进去；
 * · 判据写成"有 detail 就用" → 空串也会顶掉兜底，等于显示一条空白消息。
 *
 * 那句话本身不住这里：它只有一个产地（后端 `project.py:_backup_refusal`）。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { saveRejectionText } from './saveRejection.ts'

const FALLBACK = '这次没能保存到磁盘'

/** 后端 409 的真形状：结构化 detail，人话在 message 里 */
const BACKEND_MESSAGE =
  '上一版没能存进版本历史，所以这次改动被拒绝了：磁盘上的正文一个字没动，' +
  '你写的东西还在编辑器里。请先确认磁盘没有满、作品目录还能写入，再试一次。'

function httpError(detail: unknown, status = 409) {
  return { isAxiosError: true, response: { status, data: { detail } } }
}

describe('后端给了人话：逐字照搬', () => {
  test('结构化 detail 读 message，不读整个对象', () => {
    const text = saveRejectionText(
      httpError({ reason: 'version_backup_failed', chapter_id: 'chapter_00001', message: BACKEND_MESSAGE }),
      FALLBACK
    )
    assert.equal(text, BACKEND_MESSAGE)
    assert.ok(!text.includes('[object'), '把对象当文字显示 = 作者看不到任何指引')
    assert.ok(!text.includes('version_backup_failed'), 'reason 是代码名，不该上屏')
  })

  test('字符串 detail 原样用（那是我们自己写的中文）', () => {
    assert.equal(saveRejectionText(httpError('未打开项目'), FALLBACK), '未打开项目')
  })
})

describe('后端没给人话：必须落到兜底，且不许炸', () => {
  test('只有 reason 没有 message 时不许把代码名说给作者', () => {
    assert.equal(
      saveRejectionText(httpError({ reason: 'version_backup_failed' }), FALLBACK),
      FALLBACK
    )
  })

  for (const [name, detail] of [
    ['空串', ''],
    ['只有空白', '   '],
    ['结构体里 message 是空白', { message: '  ' }],
    ['null', null],
    ['数字', 0],
    ['数组', []],
  ] as [string, unknown][]) {
    test(`detail 是${name} → 兜底`, () => {
      assert.equal(saveRejectionText(httpError(detail), FALLBACK), FALLBACK)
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
    const text = saveRejectionText(httpError({ message: ' \t ' }), FALLBACK)
    assert.equal(text, FALLBACK)
    assert.ok(text.trim(), '界面上出现一条空消息，作者只会以为程序卡了')
  })

  test('给的话原样返回，不改写也不加前缀', () => {
    assert.equal(saveRejectionText(httpError('这一章不存在'), 'X'), '这一章不存在')
  })
})
