import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  cacheTotalLine,
  cleanNotice,
  formatBytes,
  updateCacheLine,
  type StorageStats,
} from './storage.ts'

test('0 与坏值都说 0 MB，不显示 "0 B"', () => {
  assert.equal(formatBytes(0), '0 MB')
  assert.equal(formatBytes(-1), '0 MB')
  assert.equal(formatBytes(Number.NaN), '0 MB')
})

test('按量级换单位，保留一位小数', () => {
  assert.equal(formatBytes(900 * 1024), '900 KB')
  assert.equal(formatBytes(12.3 * 1024 ** 2), '12.3 MB')
  assert.equal(formatBytes(2.5 * 1024 ** 3), '2.5 GB')
})

test('小于 1KB 也说 1 KB：缓存目录里一个 200B 的锁文件不是"0"', () => {
  assert.equal(formatBytes(200), '1 KB')
})

function stats(overrides: Partial<StorageStats> = {}): StorageStats {
  return {
    cacheBytes: 0,
    browserBytes: 0,
    updateBytes: 0,
    updateManaged: true,
    ...overrides,
  }
}

test('「读不到」不演成「0 字节」，也不永远停在「正在统计…」', () => {
  assert.equal(cacheTotalLine(null, false), '正在统计…')
  assert.equal(cacheTotalLine(null, true), '占用读不到')
  assert.equal(cacheTotalLine(stats({ cacheBytes: 0 }), false), '0 MB')
  // 三档必须是三句不同的话，否则"我问不到"被读成"这台机器很干净"
  assert.notEqual(cacheTotalLine(null, true), cacheTotalLine(stats({ cacheBytes: 0 }), false))
})

test('开发模式那一份不报更新包数字，也不装作有', () => {
  // dev 跑起来的缓存根与正式安装版同名：那里显示 670 MB 却一个字节都清不掉，
  // 比不显示更糟（作者会反复点那个清理按钮）。
  assert.equal(updateCacheLine(stats({ updateManaged: false, updateBytes: 0 }), false), '这份是开发模式跑的，正式安装版的更新包不在这里管')
  assert.equal(updateCacheLine(stats({ updateBytes: 670 * 1024 ** 2 }), false), '其中更新包 670.0 MB')
  assert.equal(updateCacheLine(stats({ updateBytes: 0 }), false), '')
  assert.equal(updateCacheLine(null, false), '')
})

test('清理后的那一句分得清"释放了/保护着/管不着/本来就没有"', () => {
  const freed = cleanNotice({ ...stats({ updateBytes: 0 }), freedBytes: 1200 * 1024 })
  const protectedLeft = cleanNotice({ ...stats({ updateBytes: 300 * 1024 ** 2 }), freedBytes: 0 })
  const devBuild = cleanNotice({
    ...stats({ updateManaged: false, updateBytes: 0 }),
    freedBytes: 0,
  })
  const nothing = cleanNotice({ ...stats(), freedBytes: 0 })

  assert.equal(freed, '已释放 1.2 MB')
  assert.equal(protectedLeft, '更新包没有动：那是正在下载或等着装的那一份')
  assert.equal(devBuild, '这份是开发模式跑的，只清了网页缓存')
  assert.equal(nothing, '没有可清理的缓存')
  // 「还剩 300 MB 保护中的包」绝不能念成"没有可清理的缓存"
  assert.equal(new Set([freed, protectedLeft, devBuild, nothing]).size, 4)
})
