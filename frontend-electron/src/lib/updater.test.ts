/**
 * 更新入口的文案/图标/可点性（纯函数）。判据只有这一处，见 `lib/updater.ts` 文件头。
 */
import assert from 'node:assert/strict'
import { test } from 'node:test'

import { updaterLook, type UpdaterState } from './updater.ts'

function state(overrides: Partial<UpdaterState> = {}): UpdaterState {
  return {
    status: 'idle',
    version: '',
    percent: 0,
    message: '',
    action: 'check',
    currentVersion: '1.2.0',
    downloadUrl: 'https://www.cosvast.com',
    ...overrides,
  }
}

test('没有状态时不猜：置灰，文案写"检查更新"', () => {
  const look = updaterLook(null)
  assert.equal(look.title, '检查更新')
  assert.equal(look.disabled, true)
})

test('下载完的那一格是唯一同时"品牌色 + 可点"的入口', () => {
  const look = updaterLook(state({ status: 'downloaded', version: '1.3.0', action: 'install' }))
  assert.match(look.title, /1\.3\.0/)
  assert.equal(look.icon, 'upgrade')
  assert.equal(look.tone, 'brand')
  assert.equal(look.disabled, false)
})

test('签名失败/便携版：能点，但走的是下载页那一条', () => {
  const failed = updaterLook(
    state({ status: 'error', message: '这个安装包没有签名', action: 'download' })
  )
  assert.equal(failed.disabled, false)
  assert.equal(failed.tone, 'warning')
  assert.equal(failed.title, '这个安装包没有签名')

  const portable = updaterLook(
    state({ status: 'unsupported', message: '便携版不能自动更新', action: 'download' })
  )
  assert.equal(portable.icon, 'external')
  assert.equal(portable.disabled, false)
})

test('开发态那枚置灰：它没有可更新的东西，也不该点出一句厂商英文', () => {
  const look = updaterLook(state({ status: 'unsupported', action: 'none' }))
  assert.equal(look.disabled, true)
  assert.match(look.title, /开发模式/)
})

test('检查与下载中不可重复点', () => {
  assert.equal(updaterLook(state({ status: 'checking' })).disabled, true)
  const downloading = updaterLook(state({ status: 'downloading', percent: 42 }))
  assert.equal(downloading.disabled, true)
  assert.match(downloading.title, /42%/)
})
