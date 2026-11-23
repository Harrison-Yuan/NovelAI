/**
 * `isWechatBound` 的判据测试 —— `npm run test:lib`
 *
 * 界面上的「绑定微信」入口靠它决定出不出现。两个产地各钉一条：
 * · 后端给的 `wechat_bound`（普通邮箱账号后来扫码绑定的唯一信号）；
 * · 邮箱约定（远端认证服务还没带那一格时，扫码新建账号的兜底识别）。
 */

import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import { isWechatBound } from './authIdentity.ts'

describe('isWechatBound', () => {
  test('后端说绑过就是绑过（邮箱看不出痕迹也认）', () => {
    assert.equal(isWechatBound({ wechat_bound: true, email: 'plain@example.com' }), true)
  })

  test('扫码新建的账号用伪邮箱也认（大小写与空白不影响）', () => {
    assert.equal(
      isWechatBound({ email: '  WX_oMgQ76ic@WeChat.Local  ' }),
      true,
      '伪装大小写/空白不该让入口冒出来'
    )
  })

  test('普通邮箱且后端没给 wechat_bound ⇒ 没绑定', () => {
    assert.equal(isWechatBound({ email: 'plain@example.com' }), false)
  })

  test('没有用户 / 没有邮箱 ⇒ 没绑定（不许抛）', () => {
    assert.equal(isWechatBound(null), false)
    assert.equal(isWechatBound(undefined), false)
    assert.equal(isWechatBound({}), false)
    assert.equal(isWechatBound({ email: null }), false)
  })

  test('只是长得像不算：前缀与后缀必须同时成立', () => {
    assert.equal(isWechatBound({ email: 'wx_abc@wechat.local.evil.com' }), false)
    assert.equal(isWechatBound({ email: 'abc@wechat.local' }), false)
    assert.equal(isWechatBound({ email: 'wx_abc@example.com' }), false)
  })
})
