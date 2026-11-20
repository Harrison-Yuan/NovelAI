/**
 * `rightPanel.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是"形态分类这条规则自己别乱"：三档归类、点同一格收回、
 * 只有驻留面板值得被记住。外加一条**封条**——直接读工具栏的 id 清单，
 * 逼着每个今天存在的工具都必须有形态归属（见下面最后一段）。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  DOCKED_TOOLS,
  FLOAT_TOOLS,
  MODAL_TOOLS,
  nextActive,
  panelForm,
  persistedActive,
} from './rightPanel.ts'

describe('形态分类', () => {
  test('要与正文并读、会被持续编辑的走驻留推挤', () => {
    for (const id of DOCKED_TOOLS) {
      assert.equal(panelForm(id), 'docked', `${id} 是分钟级编辑，切走即卸载会丢掉作者的位置`)
    }
  })

  test('用完就关、不需要并读的走覆盖浮层', () => {
    for (const id of FLOAT_TOOLS) {
      assert.equal(panelForm(id), 'float', `${id} 是查阅/挑选，占用地盘推挤正文是浪费`)
    }
  })

  test('需要独占空间的独立任务走居中弹窗', () => {
    for (const id of MODAL_TOOLS) {
      assert.equal(panelForm(id), 'modal')
    }
  })

  test('三档互不重叠（一个 id 只能有一种形态，否则分流处就成了掷骰子）', () => {
    const all = [...DOCKED_TOOLS, ...FLOAT_TOOLS, ...MODAL_TOOLS]
    assert.equal(new Set(all).size, all.length)
  })

  test('不是右侧工具就是 null，不许抛', () => {
    for (const bad of [null, undefined, '', 'quick-name', 'no-such-tool']) {
      assert.equal(panelForm(bad), null, `输入 ${bad}`)
    }
  })

  test('陈旧的 id（历史版本存下来的）什么都不画，而不是让整个应用崩掉', () => {
    assert.equal(panelForm('tool-that-was-removed-in-v3'), null)
  })
})

describe('点一下工具图标之后开着谁', () => {
  test('点的是当前这一个 ⇒ 收起来', () => {
    assert.equal(nextActive('outline', 'outline'), null)
  })

  test('点的是另一个 ⇒ 换成它（互斥，不并存）', () => {
    assert.equal(nextActive('outline', 'characters'), 'characters')
  })

  test('原本什么都没开 ⇒ 打开它', () => {
    assert.equal(nextActive(null, 'outline'), 'outline')
  })
})

describe('这个开关值不值得写进 localStorage', () => {
  test('驻留面板值得记住（重启后回到作者调好的编辑环境）', () => {
    for (const id of DOCKED_TOOLS) {
      assert.equal(persistedActive(id), id)
    }
  })

  test('浮层与弹窗不记 —— 隔一次重启自己弹回来是打断，不是体贴', () => {
    for (const id of [...FLOAT_TOOLS, ...MODAL_TOOLS]) {
      assert.equal(persistedActive(id), null, `${id} 是一次性动作，不该被记住`)
    }
  })

  test('什么都没开就记 null', () => {
    assert.equal(persistedActive(null), null)
  })
})

describe('封条：工具栏上的每个工具都必须有形态归属', () => {
  test('RightToolbar.tsx 里的每个 id（除直接开轻弹窗的 quick-name）都能被 panelForm 认领', () => {
    const tsx = readFileSync(
      fileURLToPath(new URL('../components/layout/RightToolbar.tsx', import.meta.url)),
      'utf8',
    )
    const ids = [...tsx.matchAll(/\{\s*id:\s*'([^']+)'/g)].map((m) => m[1])
    assert.ok(ids.length > 0, '没从工具栏里读到 id —— 是不是选择器失效了？那样这条封条就成了摆设')

    for (const id of ids) {
      if (id === 'quick-name') continue // 那个入口直接开轻弹窗，从不占右侧面板
      assert.notEqual(
        panelForm(id),
        null,
        `工具栏上的「${id}」没有形态归属：新增工具时忘了在 rightPanel.ts 里给它分类`,
      )
    }
  })
})
