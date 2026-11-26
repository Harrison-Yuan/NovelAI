/**
 * 会话刷新**只有一个产地**：主进程。
 *
 * 这条不是"整洁"偏好，是那次事故的形状：每个渲染进程各刷各的时候，
 * 编辑台/画布/作品窗口共用同一个 refresh token 文件 —— 两个窗口同时恢复会话，
 * 第一个轮换成功、第二个被判成 reuse detection，而后到的那个 401 还会 `clear()`
 * 掉前一个刚写好的新令牌。表现就是"更新/重开之后所有窗口一起掉登录"。
 *
 * 所以钉三件事：渲染进程再也不许自己打刷新端点；主进程必须有跨窗口 single-flight
 * 与 access token 缓存；"解不开密文"必须能和"没登过"分开说。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { describe, test } from 'node:test'

const read = (rel: string): string => readFileSync(new URL(rel, import.meta.url), 'utf8')

describe('会话刷新只在主进程做（跨窗口 single-flight）', () => {
  test('渲染进程不再自己打刷新端点、不再轮换令牌', () => {
    const src = read('../utils/tokenRefreshManager.ts')
    assert.ok(!src.includes('/api/auth/refresh'), '渲染进程又自己打刷新端点了：多窗口会撞 reuse detection')
    assert.ok(!src.includes('fetch('), '渲染进程又直接发请求了：代理/证书与主进程那一套不一致')
    assert.ok(!src.includes('refresh_token'), '渲染进程又开始拼 refresh token 的请求体了')
    assert.ok(src.includes('refreshSession'), '渲染进程没接主进程那一扇门')
  })

  test('主进程有全局 single-flight、access token 缓存与"解不开"这一档', () => {
    const main = read('../../electron/main.js')
    assert.ok(main.includes("ipcMain.handle('auth:refreshSession'"), '没有那扇统一刷新门')
    assert.ok(main.includes('refreshInFlight'), '没有跨窗口的 single-flight')
    assert.ok(main.includes('sessionCache'), '没有 access token 缓存：每开一个窗口都会多轮换一次')
    assert.ok(main.includes("'undecryptable'"), '解不开的密文被折成"没登过"了：真正的原因永远查不出来')
    assert.ok(main.includes('persistInFlight'), '写盘没有排队：刚登录就可能读到上一个账号的令牌')
  })

  test('preload 转接那扇门，window.d.ts 与它同名', () => {
    const preload = read('../../electron/preload.js')
    const dts = read('../window.d.ts')
    assert.ok(preload.includes('auth:refreshSession'), 'preload 没转接主进程那一扇门')
    assert.ok(dts.includes('refreshSession'), 'window.d.ts 没声明 refreshSession：渲染进程只能用 any 调')
  })
})
