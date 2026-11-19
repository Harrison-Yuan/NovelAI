/**
 * `useFieldAutosave.ts` 里那两句话与那段界 —— `npm run test:lib`
 *
 * 钩子本体（`useFieldAutosave`）不在这里调用：它要 React 的渲染上下文，而这一族跑在
 * node 里没有那东西（与 `conflictDelete.test.ts` 不调用 `confirmAndDeleteConflict`
 * 同一个理由）。这一口 import 那个模块本身有一次**要认的副作用**：它在 node 里加载得起来
 * （它 `import ... from 'react'`）—— 加载不起来这一族当场红，而不是等面板打开才发现。
 *
 * 计时器语义（同字段连打只落最后一次、失焦立刻落、卸载清干净）由源码封条看着
 * 「只有一处实现」（`conflictFields.test.ts` 最后一组），不在这里重验一遍：
 * 那四十行今天只有一个家，验两处就是验一处。
 */
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'

import {
  AUTOSAVE_DEBOUNCE_MS,
  autosaveStatusClass,
  autosaveStatusLabel,
} from './useFieldAutosave.ts'

describe('落盘手势那两句话（两个面板共用一处）', () => {
  test('三个态三句话，idle 什么都不说', () => {
    assert.equal(autosaveStatusLabel('saving'), '保存中...')
    assert.equal(autosaveStatusLabel('saved'), '已保存')
    assert.equal(autosaveStatusLabel('idle'), '', 'idle 不该留下一句话占着头部')
  })

  test('「已保存」是成功色，其余中性', () => {
    assert.match(autosaveStatusClass('saved'), /text-success/)
    assert.doesNotMatch(autosaveStatusClass('saving'), /text-success/, '还在写就报成功')
    assert.match(autosaveStatusClass('idle'), /text-ink-secondary/)
  })

  test('防抖那段界与伏笔原来那个值同（抽产地不是顺手改手感）', () => {
    assert.equal(AUTOSAVE_DEBOUNCE_MS, 1500)
  })
})
