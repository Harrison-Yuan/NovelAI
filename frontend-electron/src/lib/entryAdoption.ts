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

/** 详情头部那句状态。三态三句话，历史那一格必须被单独说出来。 */
export function adoptionStateSentence(adoption: EntryAdoption): string {
  if (adoption === undefined) return '采纳态读不到'
  if (adoption === 'pending') return '待批：agent 读不到这一条'
  if (adoption === 'approved') return '已采纳：你点过采纳'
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
