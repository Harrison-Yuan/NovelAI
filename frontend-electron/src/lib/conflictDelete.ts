/**
 * conflictDelete.ts —— 「删掉一条矛盾」这一件事的唯一实现
 *
 * 为什么要抽这一层：矛盾有**两个**删除入口（列表行上那枚就近垃圾桶、详情头部那枚），
 * 两处各弹一次框、各拼一句话、各自 catch，第三处入口（批量清理）一定会长出第三种措辞。
 * 仓里同一族的写法是 `proposal_landing.py`：一个动作一处实现，入口只负责调用。
 *
 * 两句必须说清的话，都住在这里（不在组件里现拼）：
 *
 * · **不可恢复**。世界圣经的删除不进改动账 —— 那本账记的是"AI 改了正文、作者可退回"，
 *   作者删自己建档的矛盾没有"退回 AI"这一说，所以点下去就是没了。
 * · **来自 L1 提取的那一条，删掉后候选会回来**。候选不落盘、每次从 l1_index 现算
 *   （`services/world_bible/candidates.py` 的 N2），"已收录"这个标记是按"圣经里有没有同名"
 *   现判的 ⇒ 条目一删，那条候选立刻从「已收录」变回「待确认」。作者不知道这一句，
 *   看到的就还是"我删了它，它还在那儿"。要它真的不再出现，动作在候选区那一侧（点「忽略」，
 *   记进 `candidates_ignored.json`）—— 那是**另一个**意图，这里不许替作者顺手做。
 */

import type { Conflict } from '@/types/conflict.types'

/** 后端 `models.DataSource.L1_EXTRACTED` 那一格取值：经用户采纳 L1 候选写入的条目 */
const SOURCE_L1_EXTRACTED = 'l1_extracted'

/**
 * 确认框里那句话（纯函数 ⇒ 脱开界面可单测，判据 `conflictDelete.test.ts`）。
 *
 * 只有 `source === 'l1_extracted'` 才念后半句：agent 建的与作者手填的那一条，
 * 删了不会从候选里回来 —— 对它们说那句等于一句假指引。
 */
export function conflictDeleteMessage(conflict: Conflict): string {
  const base = `确定要删除矛盾「${conflict.name}」吗？删除后不可恢复。`
  if (conflict.source === SOURCE_L1_EXTRACTED) {
    return `${base}这条来自 L1 提取，删掉后那条候选会重新变成待确认；要它不再出现，请在候选区点「忽略」。`
  }
  return base
}

/**
 * 确认 + 删除。返回 `true` = 盘上已经删掉，调用方据此摘掉自己手里那一条
 * （`false` 两种下落：作者取消、或删除没成 —— 两种都不该改本地状态）。
 *
 * 失败这里**不叠第二句 toast**：响应拦截器已经把后端那句原文说出去了
 * （409「内存里那份作者资产已经不是盘上内容的投影」那一类，见 `core.exceptions`）。
 * 再补一句只会让屏幕上同时躺着两句关于同一次失败的话。
 *
 * `confirmDialog` 与 API 都走动态 import：这个文件要能被 `node --test src/lib/*.test.ts`
 * 直读（那一族跑没有 DOM，也没有 axios），而它真正需要单测的是上面那句纯措辞 ——
 * 静态 import 会把整条界面依赖链拖进测试运行时。延迟到真按下去那一刻才取。
 */
export async function confirmAndDeleteConflict(
  projectPath: string,
  conflict: Conflict
): Promise<boolean> {
  const [{ confirmDialog }, { deleteConflict }] = await Promise.all([
    import('@/components/ui/feedback'),
    import('@/api/conflict.api'),
  ])
  const ok = await confirmDialog({
    title: '删除矛盾',
    message: conflictDeleteMessage(conflict),
    danger: true,
    confirmText: '删除',
  })
  if (!ok) return false
  try {
    await deleteConflict(projectPath, conflict.id)
    return true
  } catch (error) {
    console.error('删除矛盾失败:', error)
    return false
  }
}
