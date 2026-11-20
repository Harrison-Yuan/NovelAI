/**
 * 条目采纳态：判据、措辞与那一格的名字（2b 的唯一产地）
 *
 * 后端那条边实测过（`backend/tests/test_frontend_bible_routes.py`）：作者建出来的条目
 * 这一格是 `null`，`POST /api/bible/entry/adoption` 翻成 `pending` / `approved` 之后
 * 面板调的那条读路能原样读回。这一层只负责把那个三态**说成人话**，不重算任何判断。
 *
 * 三条不能自己发明判据的理由：
 *
 * · **"没记过"不等于"没同意"**。这个字段 2026-10-30 才存在，作者盘上每一条历史条目都
 *   没有它；后端唯一判据 `world_bible.models.is_adopted` 把 `null` 算作**已采纳**
 *   （否则他一开面板那些条目就全空了）。这里如果写成 `adoption === 'approved'`
 *   才算已采纳，界面上就会说"这条 agent 读不到"而后端正在把它递给模型 —— 同一件事两套说法。
 * · **`adopted` 这个词在隔壁是另一个意思**。`bible-candidate.api.ts` 里那个
 *   `BibleCandidate.adopted` 说的是"圣经里已有同名条目"（候选有没有被收录成一条条目），
 *   与"作者批没批这一条"是两条正交的轴。所以这一族一律用 `adoption` / 待批 / 采纳 / 退回，
 *   不复用「已收录」那个字样 —— 那正是 `assets.py` 里作者定名「不要有歧义」批过的形状。
 * · **按钮点了必须有反馈**：`pending` 画徽标、`null` 与 `approved` 都不画徽标但详情里
 *   给一枚「退回待批」。没有徽标就没有"这一格里还有几条没打标"的读数，而常驻段
 *   每天就在说那句"另有 N 条还没打标"。
 */

/** 后端 `AdoptionState` 的三个读数；`undefined` 是"这条读路压根没交这一格"。
 *  ⚠️ 它和 `null` **不是一回事**：`null` 是"没记过"，`undefined` 是"面板拿不到这一格"，
 *  后者意味着读路漏了字段（本口就是在修这个），不许在这里被折叠成同一个态。 */
export type EntryAdoption = 'pending' | 'approved' | null | undefined

/** 这一口做了哪几格：面板上真有的那五个。
 *
 * ⚠️ `outline` 是 2026-11-03 才进来的（第 29 格结掉的那一枚按钮）。它欠了两久：
 * · 2b 那一口作者把射程定成四格；
 * · N39 那条不对称 —— 当时"大纲内容进上下文"不过 `is_adopted`，按钮做了也兑现不了。
 * 第二条由 §二十七（读侧分两面：agent 面只念已采纳）收平，第一条由画布那一刀的
 * 作者面条目级写口补齐 ⇒ 现在这五格**每一格**都既看得见「待批」也点得动。
 * 封条：`backend/tests/test_frontend_bible_routes.py::test_the_sealed_grids_are_exactly_the_five_the_panel_offers`。
 */
export type BibleGrid =
  'characters' | 'conflicts' | 'foreshadowing' | 'worldbuilding' | 'outline'

/** 格名与后端 `assets.ASSET_LABELS` 同源；对账在 `test_frontend_bible_routes.py`。 */
export const GRID_LABEL: Record<BibleGrid, string> = {
  characters: '角色',
  conflicts: '矛盾',
  foreshadowing: '伏笔',
  worldbuilding: '设定',
  outline: '大纲',
}

/** 这一条是不是"还没打标"。整个前端只有这一处判 pending。 */
export function isPendingAdoption(adoption: EntryAdoption): boolean {
  return adoption === 'pending'
}

/**
 * 列表行上那枚徽标的文字；`null` = 不画。
 *
 * 只给待批画：已采纳与没记过的在作者眼里是同一件事（agent 读得到），
 * 给它们各画一枚徽标就是把内部实现细节摆进他的界面，还会让"有标记"不再是异常。
 */
export function adoptionBadge(adoption: EntryAdoption): string | null {
  return isPendingAdoption(adoption) ? '待批' : null
}

/**
 * 这一格到底存不存在于这条读路上。
 *
 * `undefined` 意味着后端那条投影漏了字段（`/api/settings/list` 在 2026-11-02 之前就是这样）。
 * 界面上不说"没记过"也不说"待批"，只说"读不到"——把尺子的失效伪装成数据的一种状态，
 * 是本仓反复批过的形状（"没报错 ≠ 成功"）。
 */
export function adoptionReadable(adoption: EntryAdoption): boolean {
  return adoption !== undefined
}

/**
 * 详情头部那句状态。三态三句话，历史那一格必须被单独说出来。
 *
 * ⚠️ `approved` 那句**不许写成"你点过采纳"**：v1.33 起这一格有两条进来的路 ——
 * 点那枚「采纳」，或者作者亲手改了这条（后端 `models.adopt_on_author_edit`：手改即表态）。
 * 界面说的是**结果**（agent 读得到读不到），不猜它是哪只手翻的；说了原因就是说了假话，
 * 因为大多数情况下他没点过。
 */
export function adoptionStateSentence(adoption: EntryAdoption): string {
  if (adoption === undefined) return '采纳态读不到'
  if (adoption === 'pending') return '待批：agent 读不到这一条'
  if (adoption === 'approved') return '已采纳：agent 读得到这一条'
  return '没记过：这条早于采纳标记，agent 读得到'
}

/**
 * 这一枚按钮今天能不能按：读不到那一格时** disable**。
 *
 * `undefined` 说的是"这条读路没把这一格交出来"。这时照 `adoptionAction` 走会送出一个
 * `pending` —— 等于在作者眼前什么状态都没显示过的情况下，把他一条本来 agent 读得到的
 * 条目收走了。按下去有反应而界面没说清，比灰掉一枚按钮坏得多。
 */
export function adoptionBlocked(adoption: EntryAdoption): boolean {
  return adoption === undefined
}

/** 详情头部那枚按钮要做的事：待批的给"采纳"，其余给"退回待批"（误点的退路）。 */
export function adoptionAction(adoption: EntryAdoption): 'approve' | 'revert' {
  return isPendingAdoption(adoption) ? 'approve' : 'revert'
}

export function adoptionActionLabel(adoption: EntryAdoption): string {
  if (adoptionBlocked(adoption)) return '读不到状态'
  return adoptionAction(adoption) === 'approve' ? '采纳' : '退回待批'
}

/**
 * 悬停说明：这一条现在是什么状态、点下去会变成什么。
 *
 * "退回待批"必须说清它退的是**读得到的东西**——`null` 那一条本来在 agent 可读范围内，
 * 退回是往里收，不是撤销一次误操作；不说这一句，作者会以为自己在清理什么残留。
 */
export function adoptionNotice(adoption: EntryAdoption, grid: BibleGrid): string {
  const label = GRID_LABEL[grid]
  if (adoption === undefined) {
    return `这一条${label}的采纳态读不到：先刷新列表再打标，别按这里点。`
  }
  if (isPendingAdoption(adoption)) {
    return (
      `这一条${label}还没打标，agent 读不到它。采纳之后它进入 agent 的上下文，` +
      '写作时模型会照着它写。'
    )
  }
  if (adoption === 'approved') {
    return '退回待批：agent 立刻读不到这一条，作品里已写成的正文不会因此改动。'
  }
  return `这一条${label}早于采纳标记，agent 本来就读得到它；退回之后就读不到了。`
}

/** 一次点击要送出去的那个值（与 `adoptionAction` 同处判 pending，不再各判一遍）。 */
export function adoptionNext(adoption: EntryAdoption): 'approved' | 'pending' {
  return adoptionAction(adoption) === 'approve' ? 'approved' : 'pending'
}

/**
 * 点完一下之后 toast 那一句。
 *
 * 后端回执里那句（`已采纳：角色「c9」进入 agent 可读范围`）带的是 **id**——那是给日志看的，
 * 作者不知道 `c9` 是哪一条。所以这里按界面自己的口径重说一遍，措辞仍只住这一个家。
 */
export function adoptionDoneMessage(next: 'approved' | 'pending', grid: BibleGrid): string {
  return next === 'approved'
    ? `已采纳：这一条${GRID_LABEL[grid]}进入 agent 可读范围`
    : `已退回待批：这一条${GRID_LABEL[grid]}agent 读不到了`
}

// ═══════════════════════════════════════════════════════════════
// 待采纳的改法（v1.28）：与上面那一族是**两件事**，所以另起一套字
// ═══════════════════════════════════════════════════════════════
//
// 作者定形：「ai 可以改设定，前提是作者采纳了才真正可以生效即 agent 后续读取。
// 作者不采纳就是无效设定」。后端那一格叫 `proposed_edit`（`models.ProposedEdit`），
// 形状由 `models.proposal_to_api` 一个家交出，对账在
// `backend/tests/test_asset_proposal.py::test_the_frontend_mirror_matches_the_proposal_shape`。
//
// ⚠️ 这一族的按钮**不许也叫「采纳」**：上面那一族那个字样翻的是"这一条算不算作者已定"
// （`adoption`），这里翻的是"这一格换成谁写的那一版"（条目内容）。两枚按钮同名，
// 作者点下去之前分不清自己批的是整条还是一格 —— 那正是作者定名「不要有歧义」批过的形状。
// 所以这一族的动词固定是 **采纳这一改法 / 丢弃这一改法**，与后端回执那两句逐字同形。

/** 改法要动的某一格：`key` 是后端字段名，`label` 是作者看得懂的那句中文。 */
export interface ProposalCell {
  key: string
  label: string
  value: unknown
}

/** 一条待采纳的改法（后端 `proposal_to_api` 的读数，键名逐字一致）。 */
export interface EntryProposal {
  cells: ProposalCell[]
  note: string
  by: string
  session_id: string | null
  turn_seq: number | null
  at: string
}

/** `undefined` = 这条读路压根没交这一格（尺子坏了），`null` = 这一条上没人提过改法。 */
export type ProposalSlot = EntryProposal | null | undefined

/** 这一条上真的挂着一条改法吗？空的 `{cells: []}` 不算（与后端同一条判据）。 */
export function pendingProposal(slot: ProposalSlot): EntryProposal | null {
  if (!slot || !Array.isArray(slot.cells) || slot.cells.length === 0) return null
  return slot
}

/** 列表行上那枚徽标；没有改法就不画。 */
export function proposalBadge(slot: ProposalSlot): string | null {
  return pendingProposal(slot) ? '待采纳改法' : null
}

/** 这一格存不存在于这条读路上（同 `adoptionReadable`：读不到不许演成"没有"）。 */
export function proposalReadable(slot: ProposalSlot): boolean {
  return slot !== undefined
}

/** 一格改成什么的人话。对象与数组交 JSON —— 拼成"a、b"那种会替作者猜语义。 */
export function proposalCellText(cell: ProposalCell): string {
  const { value } = cell
  if (value === null || value === undefined) return '（清空）'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

/** 详情里那句状态：改的是哪几格。作者点头之前必须看得见这一句。 */
export function proposalSentence(slot: ProposalSlot, grid: BibleGrid): string {
  const found = pendingProposal(slot)
  if (!found) return ''
  if (!proposalReadable(slot)) return '改法读不到'
  const cells = found.cells.map((cell) => cell.label).join('、')
  return `${GRID_LABEL[grid]}这一条上有 ${found.cells.length} 格 AI 想改：${cells}`
}

/** 悬停/正文里补的那一句：现在还没生效。 */
export function proposalNotice(slot: ProposalSlot, grid: BibleGrid): string {
  const found = pendingProposal(slot)
  if (!found) return ''
  const why = found.note ? ` 它给的理由：${found.note}` : ''
  return (
    `这条改法还没生效：${GRID_LABEL[grid]}里那几格现在仍是你自己写的字，` +
    `agent 读到的也是你那一版。采纳这一改法才会替换；丢弃它，原文一个字不动。${why}`
  )
}

export const PROPOSAL_ACCEPT_LABEL = '采纳这一改法'
export const PROPOSAL_DISCARD_LABEL = '丢弃这一改法'

/** 点完之后的 toast（与后端回执那两句同字，不另造一套说法）。 */
export function proposalDoneMessage(accepted: boolean, grid: BibleGrid): string {
  return accepted
    ? `已采纳这一改法：${GRID_LABEL[grid]}那几格换成 AI 提的那一版`
    : `已丢弃这一改法：${GRID_LABEL[grid]}仍是你自己那一版，一个字没变`
}
