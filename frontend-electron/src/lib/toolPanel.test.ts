/**
 * `toolPanel.ts` 的化身测试 —— `npm run test:lib`
 *
 * 钉的是"去处分类这条规则自己别乱"：三档归类、互不重叠、陈旧 id 不崩。
 * 外加一条**封条**——直接读工作台的 id 清单，逼着每个今天存在的入口都必须有去处
 * （见下面最后一段）。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  DEFAULT_WORKSPACE_TOOL,
  DIALOG_TOOLS,
  DOCKED_TOOLS,
  isWorkspaceTool,
  toolHome,
  WORKSPACE_TOOLS,
} from './toolPanel.ts'

describe('去处分类', () => {
  test('要与正文并读的 AI 对话走右侧侧栏', () => {
    for (const id of DOCKED_TOOLS) {
      assert.equal(toolHome(id), 'docked', `${id} 是边写边看的，不该被整页顶掉`)
    }
  })

  test('详情页类走工具工作台', () => {
    for (const id of WORKSPACE_TOOLS) {
      assert.equal(toolHome(id), 'workspace', `${id} 是一屏一件事的详情页`)
    }
  })

  test('一次性任务走弹窗，不占 tab', () => {
    for (const id of DIALOG_TOOLS) {
      assert.equal(toolHome(id), 'dialog')
    }
  })

  test('三档互不重叠（一个 id 只能有一个去处，否则分流处就成了掷骰子）', () => {
    const all = [...DOCKED_TOOLS, ...WORKSPACE_TOOLS, ...DIALOG_TOOLS]
    assert.equal(new Set(all).size, all.length)
  })

  test('不是工具就是 null，不许抛', () => {
    for (const bad of [null, undefined, '', 'no-such-tool']) {
      assert.equal(toolHome(bad), null, `输入 ${bad}`)
    }
  })

  test('陈旧的 id（历史版本存下来的）什么都不画，而不是让整个应用崩掉', () => {
    assert.equal(toolHome('tool-that-was-removed-in-v3'), null)
    assert.equal(isWorkspaceTool('tool-that-was-removed-in-v3'), false)
  })

  test('工作台默认 tab 必须是工作台里的一页（否则第一眼是空白）', () => {
    assert.equal(toolHome(DEFAULT_WORKSPACE_TOOL), 'workspace')
  })
})

describe('封条：工作台上的每个入口都必须有去处归属', () => {
  test('ToolWorkspace.tsx 里的每个 id 都能被 toolHome 认领', () => {
    const tsx = readFileSync(
      fileURLToPath(new URL('../components/layout/ToolWorkspace.tsx', import.meta.url)),
      'utf8',
    )
    const ids = [...tsx.matchAll(/\{\s*id:\s*'([^']+)'/g)].map((m) => m[1])
    assert.ok(ids.length > 0, '没从工作台里读到 id —— 是不是选择器失效了？那样这条封条就成了摆设')

    for (const id of ids) {
      assert.notEqual(
        toolHome(id),
        null,
        `工作台上的「${id}」没有去处归属：新增入口时忘了在 toolPanel.ts 里给它分类`,
      )
    }
  })
})
