/**
 * 大纲画布那只**独立窗口**的开关与路由（项目侧，2026-11-03 作者第三次改口）
 *
 * 作者的原话两次都在同一天：
 * · 第一次「画布使用弹窗形式，这样方便用户操作」⇒ 画布从主区那一档搬进一只 Radix 弹窗；
 * · 第二次「**我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间编辑大纲画布**」
 *   ⇒ 弹窗也撤了，画布住进一只真的 `BrowserWindow`。
 *
 * ⚠️ 三条理由，都是这一口量出来的，不是顺手选的：
 *
 * · **画布窗口不许认领作品归属**。本应用有一条硬规矩：一作品一**编辑**窗口
 *   （`electron/main.js` 的 `editorWindows`，注释里记着"两个窗口并排编辑同一本书、
 *   各自的未保存内容轮流覆盖对方"那笔账）。画布窗口如果走 `loadWorkByPath` 那一条路，
 *   它就会去 `window:set-work` **抢**这本书 —— 抢到手，正文那个窗口下一次报归属就收到
 *   `ownedElsewhere`；没抢到，`claimWindowWork` 让它 `return null`，画布窗口于是永远开不出来。
 *   所以这一只窗口只问服务端"这本书在哪儿"（`listWorks()` 那一张清单），
 *   **不调 `/api/project/open`、不认领窗口归属**：大纲的两条端点都收显式 `project_path`，
 *   用不着把整本书"打开"一遍。
 *
 * · **一书一画布窗**。两只画布窗口 = 同一份 `outline.json` 的两份本地副本，
 *   各自逐条落盘会互相覆盖而后写的那一条赢，而作者只看见两块画布。
 *   规矩与 `editorWindows` 同族，落点在主进程那张 `canvasWindows` 表上（已开就调到前台）。
 *
 * · **浏览器兜底不是装饰**。`npm run dev:vite` 单独跑（不带 Electron）是日常开发路径，
 *   那时 `window.electronAPI` 整个不存在。这一口退回"开一个新标签页"，
 *   而不是让那枚按钮按下去什么都不发生 —— 一个静默失灵的键比一个报错的键难查。
 *   注意它**不是**"当前窗口换页"：改 `location.hash` 不会重跑 `main.tsx` 那一处分支
 *   （分叉只在加载那一次读 hash），当前窗口换页会得到一块外壳 + 一条没人解析的路由。
 */
import { toast } from '@/stores/toast.store'
import { listWorks } from '@/utils/workLoader'
import { canvasWindowHash } from './outlineCanvasRoute'

// 路由与通道名的**产地**在 `outlineCanvasRoute.ts`（那一只文件不 import 任何东西，
// 所以 `main.tsx` 与 node 侧化身测试都读得动）。这里只是把它转出去，让调用方一处 import 就够。
export { CANVAS_ROUTE, OPEN_CANVAS_IPC, canvasWindowHash, parseCanvasWindowRoute } from './outlineCanvasRoute'

/** 由 workId 找出它在盘上的路径（**不**打开它、**不**认领归属，理由见文件头）。 */
export async function resolveWorkPath(workId: string): Promise<{ path: string; title: string } | null> {
  const works = await listWorks()
  const target = works.find((w) => w.workId === workId)
  if (!target) return null
  return { path: target.path, title: target.title || '这部作品' }
}

/**
 * 点那枚「画布」按钮（或在模板库里点中一个模板）要做的事。
 *
 * `templateId` 有值时这扇窗开在**模板预览**：只读画这份模板的画布，头部给「套用此模板」；
 * 同一本书已经有画布窗时，主进程把这条模板推给那扇窗（不让第二扇窗去写同一份 outline.json）。
 *
 * @returns 一句人话：开出来了 / 已有窗口调到前台 / 浏览器里开了新标签 / 没能开。
 *   **每一种结果都说得出来**，因为这一枚按钮要是按下去没动静，作者无法区分
 *   "已经在别处开着"与"这条路断了"。
 */
export async function openOutlineCanvasWindow(
  workId: string,
  workTitle: string,
  templateId?: string | null
): Promise<'opened' | 'focused' | 'new-tab' | 'failed'> {
  const bridge = window.electronAPI
  if (bridge?.openOutlineCanvasWindow) {
    try {
      const res = (await bridge.openOutlineCanvasWindow(workId, workTitle, templateId ?? null)) as
        | { success?: boolean; focused?: boolean; error?: string }
        | undefined
      if (!res?.success) return 'failed'
      return res.focused ? 'focused' : 'opened'
    } catch (error) {
      console.error('打开大纲画布窗口失败:', error)
      return 'failed'
    }
  }
  // 没有 Electron 壳（纯 vite 浏览器 dev）：开一扇新标签页跑同一条路由。
  // 用 `window.open` 而不是改 `location.hash` —— 分叉在 `main.tsx` 加载那一次读 hash，
  // 原地改 hash 不会重新分叉，结果是外壳还在、画布没挂上。
  const tab = window.open(
    `${window.location.pathname}${canvasWindowHash(workId, templateId)}`,
    '_blank',
    'noopener'
  )
  return tab ? 'new-tab' : 'failed'
}

/**
 * 那枚按钮真正要做的事：**每一种结果都说得出来**。
 *
 * · 没开作品 ⇒ 说"不知道该画哪一本"（这一句必须是错的形状：以前它会开出一块空画布，
 *   作者在上面敲半天，而那些字写不到任何一本书上）；
 * · `focused` = 那本书的画布窗口已经开着，把它调到前台 ⇒ 什么都不补（窗口自己会跳到眼前）；
 * · `failed` ⇒ 说"没能开出来"，而不是留一声响都没有。
 */
export async function openOutlineCanvasForWork(
  workId: string | null,
  workTitle: string,
  templateId?: string | null
): Promise<void> {
  if (!workId) {
    toast.error('还没有打开作品，画布不知道该画哪一本')
    return
  }
  const where = await openOutlineCanvasWindow(workId, workTitle || '作品', templateId)
  if (where === 'failed') toast.error('画布窗口没能开出来（桌面壳没接上这条通路）')
}

/**
 * 收起这一扇画布窗口。
 *
 * ⚠️ 只在这扇窗口里调用（`onRequestClose` 那一条通路）。浏览器里 `window.close()`
 * 对标签页同样有效，所以不必分支 —— 但**不许**在编辑窗口里调用它（那等于把作者的书关掉）。
 */
export function closeCanvasWindow(): void {
  window.close()
}
