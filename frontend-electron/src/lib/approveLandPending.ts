/**
 * 「同时保留本章待审改动」这枚授权开关：判据与措辞
 *
 * 它是后端 §E5 第二半的前端那一半。后端那边的事实（`app/api/endpoints/ws_agent.py`
 * 的 `/chat` → `sse_event_generator`）决定了这里的每一条形状：
 *
 * · **授权是作者的一次显式动作，落在他那一条消息上**。凭据由传输层在**会话锁内**
 *   对着"作者按下发送这一刻这一章悬着的待审提案"快照出来（`pending_approval.mint`），
 *   写进 `user/message` 的 metadata。模型那侧没有写入工具，那条通道造不出这份记录 ——
 *   所以前端能做的只有"送出一个布尔"，授权**里面是什么**前端一个字都定不了。
 *
 * · **缺省 false**（后端读的是 `bool(body.get("approve_land_pending"))`，字段缺席就是
 *   false）。因此这里也必须默认关闭，且**不许记住上次勾没勾**：一旦持久化或跨轮保留，
 *   "作者没看 diff 就点头"会从偶发变成常态 —— 每一条消息都自带一次整批放行。
 *
 * · **一次一投**。凭据绑的是那一轮：勾选若残留到下一条消息，等于把作者只给过一次
 *   的授权偷偷带进他后来那句他根本没打算批的话里（见 `spendApproveLandPending`）。
 *
 * 判据与措辞集中在这一格的理由与 `unsentInput.ts` / `modelCatalog.ts` 相同：
 * 组件里重述一遍就有两套字，加一档说法时迟早有一处漏。
 */

/** 处数的唯一数法在 `stores/proposal.store.ts` 的 `selectInlineHunks`（摊平后的 hunk 数）。
 *  这里**只接那个数**，不在本模块再 reduce 一遍 proposals：两处数法迟早各说一套 ——
 *  而这里的数字是作者点头的对象，它和顶栏「AI 改动 N 处待审」必须是同一个 N。 */

/** 本轮请求体要送出去的值，与发送之后界面上该留下的值 */
export interface ApproveLandPendingSpend {
  sent: boolean
  /** 恒为 false：一次一投，投完就回到未勾选 */
  next: false
}

/**
 * 这枚开关该不该出现。
 *
 * 判据与顶栏那条操作条一致：**当前聚焦章有待审项**才给。这里刻意不给"灰掉的开关"：
 * 一个摆了 0 处、点了也不会有任何事发生的勾选框，是在让作者为一个空集签字。
 */
export function showApproveLandPending(pendingHunks: number): boolean {
  return pendingHunks > 0
}

/** 勾选框那句话（带处数）。界面与提示里能出现的控件名只有「全保留」与 ✓/✗ 图标 ——
 *  本仓立过一条判据：不许在提示文字里造一个界面上不存在的按钮名。 */
export function approveLandPendingLabel(pendingHunks: number): string {
  return `同时保留本章 ${pendingHunks} 处待审改动`
}

/**
 * 悬停说明：这是什么事、为什么要勾、不勾会怎样。
 *
 * 三个都不能省：只说"授权 Agent"作者不知道自己批的是哪一批；不说"只算这一次"
 * 他会以为开了个长期模式；不给出"不勾照样能落这批改动"，他会以为不勾就得逐处点。
 */
export function approveLandPendingNotice(pendingHunks: number): string {
  return (
    `勾上它，你这一句发出去的那一轮 agent 就可以把本章摊开的这 ${pendingHunks} 处待审改动` +
    '直接写进正文，不用再逐处问你。' +
    '这份授权只算这一次：发送之后这里自动回到未勾选，不会带到你的下一句话。' +
    '不勾也一点不影响你处理这批改动 —— 编辑器顶部那条操作条上有「全保留」可以一次打完，' +
    '正文里每一处改动右边的 ✓ / ✗ 图标能逐处保留或撤回。' +
    '默认不勾是有意的：把你说的每一句话都当成一次整批放行，' +
    '迟早会变成没看 diff 就点头。'
  )
}

/**
 * 花掉这一次的勾选：返回要送进请求体的值，与发送之后界面上该留下的值。
 *
 * 为什么需要一个函数而不是"发完顺手 set(false)"：一次一投是这条判据的全部，
 * 把它写成一个**同时**交出 sent 与 next 的形状，就没法只改一半 ——
 * 只清 UI 不送值，或只送值不清 UI，都凑不出这个返回。
 *
 * `next` 恒为 false，且调用点必须无条件写回：勾选与否都不该留下 true。
 */
export function spendApproveLandPending(checked: boolean): ApproveLandPendingSpend {
  return { sent: checked, next: false }
}
