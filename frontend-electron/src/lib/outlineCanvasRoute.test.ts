/**
 * 画布窗口那条路由的化身测试 —— `npm run test:lib`
 *
 * 判的是"两头对称"这一件事。漂了的形状很具体：主进程把窗口开出来了，
 * 而 `main.tsx` 认不出那条 hash ⇒ 那一扇窗挂的是**编辑台外壳**，
 * 作者看到的是一扇"点开了却不是画布"的窗，且不报任何错。
 *
 * ⚠️ 这一只被测文件**不 import 任何东西**（连 `@/` 都没有）—— 它必须能被 node 直接跑。
 * 一旦有人往里头牵 store/axios，这条判据就整族跑不起来（同一只原因决定了
 * `canvas/index.ts` 为什么不能带那份 CSS）。
 */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, test } from 'node:test'

import {
  CANVAS_ROUTE, OPEN_CANVAS_IPC, canvasWindowHash, parseCanvasWindowRoute,
} from './outlineCanvasRoute.ts'

/** 主进程那边拼 hash 的那一行（跨进程那条边：两头各写一遍就会漂）。 */
function mainProcessRouteLine(): string {
  const path = fileURLToPath(new URL('../../electron/main.js', import.meta.url))
  return readFileSync(path, 'utf8')
}

describe('拼与拆对称', () => {
  test('拼出去再拆回来，作品 id 原样', () => {
    for (const id of ['proj_001', '/Users/x/我的书', 'a?b=c&d', '100%25', '带 空格 的 id']) {
      assert.deepEqual(parseCanvasWindowRoute(canvasWindowHash(id)), {
        canvas: true, workId: id, templateId: null,
      }, id)
    }
  })

  test('带模板的那条 hash 拆回来，模板 id 也原样', () => {
    for (const id of ['template_x7n52z', 'a?b=c&d', '带 空格 的 id']) {
      assert.deepEqual(parseCanvasWindowRoute(canvasWindowHash('proj_001', id)), {
        canvas: true, workId: 'proj_001', templateId: id,
      }, id)
    }
  })

  test('不带 work 的那条路由仍是画布窗口，但作品是 `null`（不许当成"随便哪一本"）', () => {
    assert.deepEqual(parseCanvasWindowRoute(CANVAS_ROUTE), {
      canvas: true, workId: null, templateId: null,
    })
    // 这条决定容器画什么：`null` 时它必须说"这条路由没带作品编号"，而不是画一块空白或猜一本
    assert.deepEqual(parseCanvasWindowRoute(`${CANVAS_ROUTE}?`), {
      canvas: true, workId: null, templateId: null,
    })
  })

  test('编辑窗口那条路由不许被认成画布', () => {
    assert.deepEqual(parseCanvasWindowRoute('#/?work=proj_001'), {
      canvas: false, workId: null, templateId: null,
    })
    assert.deepEqual(parseCanvasWindowRoute(''), { canvas: false, workId: null, templateId: null })
    // 前缀像但不是（`#/outline-canvasaurus`）：靠 `startsWith` 认会误判 ⇒ 必须整段等于或跟 `?`
    assert.deepEqual(parseCanvasWindowRoute('#/outline-canvasaurus?work=x').canvas, false,
      '前缀匹配太松：一条没人认的路由会被当成画布窗口挂起来')
  })
})

describe('跨进程那一头逐字对得上', () => {
  test('主进程拼的那条 hash 与 lib 里那条路由同源', () => {
    const main = mainProcessRouteLine()
    // main.js 里那一行是 `#/outline-canvas?work=${encodeURIComponent(...)}`；
    // 它必须与 `CANVAS_ROUTE` 逐字相同 —— 漂了的形状是"窗口开出来是编辑台外壳"。
    assert.ok(main.includes(`${CANVAS_ROUTE}?work=`), `main.js 里没有 "${CANVAS_ROUTE}?work=" 这一串`)
  })

  test('那条 IPC 通道名在 main / preload 两处都是同一个字符串', () => {
    const main = mainProcessRouteLine()
    const preload = readFileSync(fileURLToPath(new URL('../../electron/preload.js', import.meta.url)), 'utf8')
    assert.ok(main.includes(`ipcMain.handle('${OPEN_CANVAS_IPC}'`), 'main.js 那条 handle 的通道名漂了')
    assert.ok(preload.includes(`ipcRenderer.invoke('${OPEN_CANVAS_IPC}'`), 'preload.js 那条 invoke 的通道名漂了')
  })

  test('那座桥暴露的方法名与容器调的是同一个（不同就静默走浏览器兜底）', () => {
    const preload = readFileSync(fileURLToPath(new URL('../../electron/preload.js', import.meta.url)), 'utf8')
    const opener = readFileSync(fileURLToPath(new URL('./outlineCanvasWindow.ts', import.meta.url)), 'utf8')
    assert.ok(preload.includes('openOutlineCanvasWindow:'), 'preload 不再暴露那个方法名')
    assert.ok(opener.includes('bridge?.openOutlineCanvasWindow'), '这一头不再走那座桥')
  })
})
