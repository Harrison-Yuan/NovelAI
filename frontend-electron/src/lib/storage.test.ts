import assert from 'node:assert/strict'
import { test } from 'node:test'

import { formatBytes } from './storage.ts'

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
