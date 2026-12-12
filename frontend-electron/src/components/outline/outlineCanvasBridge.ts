/**
 * 本项目 ↔ 画布组件 之间那一层**转形状**的胶水（在组件**外面**，不在 `canvas/` 目录里）
 *
 * 画布组件开源出去之后谁都不认识：它只吃 `CanvasData` + 一份 `CanvasSchema` + 一条 `WritePatch`。
 * "大纲本体长什么样"这件事全部留在这一只文件里 —— 于是组件里那些封条能钉住
 * **一个本体字面量都不许出现**（`happen`、`in_volumes`、`adoption`、`events`、`volumes`），
 * 而这边想改本体就只改这边。
 *
 * ⚠️ 四件事各有各的理由：
 *
 * · **转换只此一处**：`GET /api/outline` 交的是**作者面投影**（每行是 `cells: [{key,label,text,blank}]`），
 *   而组件要的是能被命令改的形状（`cells: Record<key, text>`）。转两遍（面板一份、画布一份）
 *   就会有两处对同一份读数各自容错，迟早一边认 `null` 一边认 `undefined`。
 * · **反向没有"整个形状拼回去"那一只**：画布从不拼整份文档，每次只交"这一条、这几格"。
 *   整份 PUT 那条路一旦打开，"大纲的形状"就在浏览器里有了第二个家（第 0 刀那起事故就是这么来的）。
 * · **`adoption`、`proposed_edit` 与 `source` 进 `payload`**：组件一个字段都不读，整片交给插槽（`OutlineCanvasAdoption.tsx`）。
 * · **列名与动作名在这边核对**：组件交来的 `collection` / `action` 必须先对上后端那张表，
 *   对不上就当场抛 —— 让一个没人认的键发到后端去，换回来的是一句作者看不懂的 400。
 */
import type {
  OutlineCollection, OutlineEntryPatch, OutlineEntryReceipt, OutlineRowView, OutlineView,
} from '@/types/outline.types'

import type {
  CanvasCellSpec, CanvasData, CanvasNodeData, CanvasPatch, CanvasReceipt, CanvasSchema,
} from './canvas/types.ts'
import type { CanvasMessages } from './canvas/messages.ts'

/**
 * 后端 `outline_edit.ENTRY_ACTIONS` 那四个动作在这一头的影子。
 *
 * ⚠️ 它**不是**给组件用的清单（组件自己那四格是 `CanvasPatchAction`，是它的能力上限），
 * 这一份是"发出去之前核对一遍"的门：对不上就当场抛，而不是让一个没人认的动作
 * 换来一句作者看不懂的 400。两边相等由 `backend/tests/test_outline_canvas.py` 钉。
 */
const ENTRY_ACTIONS: readonly string[] = ['create', 'update', 'delete']

/** 缺省那份读数（还没读到任何东西时也要能画一只空画布，而不是炸）。 */
export const EMPTY_OUTLINE_VIEW: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  missing_cells: [],
  events: [],
  edges: [],
  groups: [],
  threads: [],
  unknown_keys: [],
  event_count: 0,
  group_count: 0,
  thread_count: 0,
  pending_count: 0,
  proposal_count: 0,
  cell_labels: { events: [], groups: [], threads: [] },
  chapter_labels: {},
}

/**
 * 那三类实体叫什么、收起时画哪一格。
 *
 * ⚠️ `headline` 是**版面选择**而不是内容判断：事件收起来只画 `happen`（唯一必填的那一格），
 * 分组/线只画 `name`。组件不许自己知道"哪一格是必填的"，所以这里点名。
 * 这一处由 `backend/tests/test_outline_canvas.py` 钉着（只许这一处）。
 */
export function outlineCanvasSchema(cellLabels: OutlineView['cell_labels']): CanvasSchema {
  return {
    event: {
      collection: 'events',
      noun: '一场戏',
      unit: '场',
      headline: 'happen',
      // 卡片名：作者起的短标题，画在卡头。空着由组件给一句"未命名"占位——
      // **不回落成 id**：`ev_003` 只有代码用，作者拿它做不了任何事。
      nameKey: 'label',
      cells: cellLabels.events as CanvasCellSpec[],
    },
    group: {
      collection: 'groups',
      noun: '一个分组',
      unit: '组',
      headline: 'name',
      nameKey: 'name',
      cells: cellLabels.groups as CanvasCellSpec[],
    },
    thread: {
      collection: 'threads',
      noun: '一条线',
      unit: '条',
      headline: 'name',
      nameKey: 'name',
      cells: cellLabels.threads as CanvasCellSpec[],
    },
  }
}

/**
 * 一行投影 → 画布上的一行。
 *
 * ⚠️ `adoption` 的三态**不许折叠**：投影交 `null` 是"没记过"，`undefined` 才是
 * "这条读路没交出这一格"。两者都收进 `payload` 原样带着，让插槽能说出"读不到"。
 * ⚠️ 同一族纪律管着 `proposed_edit`（v1.28）：`null` 是"这一条上没人提过改法"，
 * `undefined` 是"这条读路没交出这一格"。折起来插槽就分不清这两件事（那一枚徽标与那两枚按钮
 * 都判 `pendingProposal`，被折成 `null` 的"读不到"会演成"没有"）。
 * ⚠️ `source` 不在投影里（后端 `_row_to_dict` 没交这一格）。这里**不猜**它是 `user` 还是 `agent`：
 * 把"我们没交"读成"它是某某"是契约 30 禁的那类冒充。
 */
function toNode(
  row: OutlineRowView,
  chapterLabels: Record<string, string>,
  kind: 'event' | 'group' | 'thread'
): CanvasNodeData {
  const cells: Record<string, string> = {}
  for (const cell of row.cells) cells[cell.key] = cell.text
  const chapters = row.chapters ?? []
  return {
    id: row.id,
    cells,
    groupIds: [...(row.groups ?? [])],
    threadIds: [...(row.threads ?? [])],
    // 章绑定与上面两个标签同族（一串 id），所以它是一等字段而不是 payload 里的一格：
    // 命令那一层要靠它算出"撤销删事件时要重建哪几格"，而组件不许读 payload。
    // ⚠️ 这里存的是**规范章身份**（`chapter_00042`），用于写回；显示名另放 payload，
    // 两份不是同一个事实的两个产地 —— ids 是存储，texts 是那一串 id 的现算读数。
    chapters: [...chapters],
    payload: {
      adoption: 'adoption' in row ? row.adoption : undefined,
      proposed_edit: 'proposed_edit' in row ? row.proposed_edit : undefined,
      source: null,
      kind,
      // 章的显示名（`第3章「清场夜」`）：只上屏，不写回。
      // ⚠️ 不在前端拼 —— 顺序号与身份号不是一回事（删过章的书里两者不相等）。
      chapter_texts: chapters.map((id) => chapterLabels[id] ?? `${id}（已不在书里）`),
    },
  }
}

/** 整份读数 → 组件要的那一份（**唯一一处**转换）。 */
export function toCanvasData(view: OutlineView): CanvasData {
  const chapterLabels = view.chapter_labels ?? {}
  return {
    schema: outlineCanvasSchema(view.cell_labels ?? EMPTY_OUTLINE_VIEW.cell_labels),
    events: (view.events ?? []).map((row) => toNode(row, chapterLabels, 'event')),
    edges: (view.edges ?? []).map((e) => ({ id: e.id, from: e.from_id, to: e.to_id, main: e.main })),
    groups: (view.groups ?? []).map((row) => toNode(row, chapterLabels, 'group')),
    threads: (view.threads ?? []).map((row) => toNode(row, chapterLabels, 'thread')),
  }
}

/** 组件交来的那一次写 → 后端那一个请求体。列名与动作名都要对上那张表。 */
export function toEntryPatch(patch: CanvasPatch): OutlineEntryPatch {
  const collection: OutlineCollection | undefined =
    patch.collection === 'events' || patch.collection === 'edges' ||
    patch.collection === 'groups' || patch.collection === 'threads'
      ? patch.collection : undefined
  if (!collection) {
    throw new Error(`画布交来了大纲没有的一列：${patch.collection}`)
  }
  if (!ENTRY_ACTIONS.includes(patch.action)) {
    throw new Error(`画布交来了后端不认的动作：${patch.action}（那张清单只有 ${ENTRY_ACTIONS.join(' / ')}）`)
  }
  const body: OutlineEntryPatch = { collection, action: patch.action }
  if (patch.entry_id) body.entry_id = patch.entry_id
  if (patch.fields && Object.keys(patch.fields).length) body.fields = patch.fields
  if (patch.to_index !== undefined) body.to_index = patch.to_index
  return body
}

/**
 * 那一条路的回执 → 组件要的那一份。
 *
 * ⚠️ 组件**不许自己算** `entry_id` / `index` / `shifted`：编号的家在后端，
 * 而 `move` 之后中间那几条各挪了一格，按 pop 之前那份顺序算会差一格。
 * 采纳态与来源收进 `payload`（新建那条落定之后要按回执回写）。
 */
export function toCanvasReceipt(receipt: OutlineEntryReceipt): CanvasReceipt {
  const payload: Record<string, unknown> = { adoption: receipt.adoption, source: receipt.source }
  // ⚠️ 这一格与上面那两格不同：内容那条通路今天**不交** `proposed_edit`
  // （`outline_edit._reject_system_fields` 明写它不归这条路改，定夺走 `/api/bible/entry/proposal`），
  // 所以只在回执**真的带着这个键**时才换回节点。凭空补一个 `proposed_edit: undefined` 会被
  // `commitPayload` 按键合并进去 ⇒ 画布那一行上真实挂着的一条改法从屏幕上消失，而盘上它还在
  // （`undefined` 与 `null` 不许折叠在这里同样是两件不同的事，不是一条路数的写法）。
  if ('proposed_edit' in receipt) payload.proposed_edit = receipt.proposed_edit
  return {
    entry_id: receipt.entry_id,
    index: receipt.index,
    shifted: receipt.shifted ?? {},
    node: { payload },
  }
}

/**
 * 这个项目里对作者说的那些话（措辞的**产地**，不在组件里）。
 *
 * 组件那份缺省话是通用形状（「新建{noun}」「已写入」），而"大纲"这一格有它自己的说法：
 * 「新建一场」「新建一条线」「已写进大纲」。这些字一律不许长在 `canvas/` 目录里。
 *
 * ⚠️ 对作者的话术里**不许出现「事件」那个词**（2026-12-02 P2 术语收口）：
 * 本体那一层它叫 `OutlineEvent`，而 L1 每章还有一堆更小的"事件"（那两个数不同单位、不同粒度），
 * 同一个词在作者眼前有两个所指 = 后面每一句口径都要重解释一遍。画布只谈**一场戏 / 场**，
 * 口径的产地在 `docs/outline-canvas-guide.md` §〇（判据：`test_the_canvas_never_says_event_to_the_author`）。
 */
export const OUTLINE_CANVAS_MESSAGES: CanvasMessages = {
  'cmd.setLanes': '改落在哪几卷',
  'cmd.move': '挪叙事顺序',
  'cmd.create': '新建{noun}',
  'cmd.insertBetween': '在中间插入一场戏',
  'cmd.paste': '粘贴 {n} 场戏',
  'notice.saved': '{label}：已写进大纲',
  'notice.noReply': '这一次没写进去：后端没答上来。画布上看到的还不算数。',
  'toolbar.newLane': '新建{noun}',
  'toolbar.newLaneTitle': '新建{noun}：分组与线都是贴在场戏上的标签，不占排布',
  'toolbar.newSequence': '新建一场',
  'toolbar.newSequenceTitle': '新建一场戏（Tab）：选中了哪一张就落在它右边，否则接到最右那一张之后',
  'context.newSequenceAfter': '在这条之后新建一场',
  'toolbar.search': '在大纲里找（⌘F）',
  'toolbar.counts': '{sequence} 场 · {lane} 卷',
  'toolbar.saving': '正在写盘…',
  'toolbar.fitView': '适应视图',
  'toolbar.fitViewTitle': '把整张大纲装进这一屏（⌘2；只缩小、不放大）',
  'toolbar.gridTitle': '显示 4px 网格底纹（只是参考，不吸附；缩小后自动变疏）',
  'selection.many': '已选 {n} 条',
  'selection.clear': '取消选择',
  'node.detachLaneTitle': '把这场从「{lane}」里摘掉（它在画布上的位置不动）',
  'node.pinLaneTitle': '只看挂了这一条的场戏（再点一次取消）',
  'node.openEditorTitle': '点开在右侧逐格改这一场戏',
  // 卡底那两枚现在带字了（只有图标时，四十岁上下的作者要先把鼠标移上去才知道那是什么）
  'node.insertAfterLabel': '插一场',
  'node.deleteLabel': '删掉',
  'drawer.stepPrevTitle': '回到上一场（抽屉直接换，不用先收起来再点卡）',
  'drawer.stepNextTitle': '接着改下一场（抽屉直接换，不用先收起来再点卡）',
  'drawer.close': '收起编辑面板',
  // ── 分组与线：左栏是它们唯一看得见、改得动的地方 ──
  'toolbar.lanes': '分组与线这一栏：起名字、勾哪些场戏归它',
  'lanes.title': '分组与线',
  'lanes.empty': '这本书还没有任何分组或线。先新建一条，再把场戏勾进去。',
  'lanes.pick': '勾选哪些场戏归到它',
  'lane.unsettled': '这一条还没写进大纲，等它落定再勾场戏',
  'lanes.noCards': '大纲里还没有一场戏可勾',
  'lanes.noMembers': '这一条还没挂上任何一场戏',
  'lane.emptyGroup': '这一条还一场戏都没挂',
  'lanes.unassigned': '{n} 场戏还没归到任何分组或线',
  'lanes.unassignedTitle': '点一下把已归组的淡掉，只看还一条都没挂的场戏（再点取消）',
  'lanes.unassignedNone': '每一场戏都归好组了',
  'toolbar.unassigned': '只看没归组的场戏',
  'lane.memberCount': '挂着 {n} 场',
  'selection.assignNone': '还没有可归的标签：先新建一条',
  'connect.dragHint': '拖到另一场戏上连一条因果（默认主线，按住 ⌥ 拖出的是支线）；松手在空白处会新建一场接上',
  'connect.delete': '删掉这条因果',
  'connect.deleteTitle': '删掉这条因果（撤销会建回来：内容一样，编号会变）',
  'edge.insertTitle': '在中间插一场戏（原来那条因果改成经过它）',
  'port.inTitle': '把另一场戏接到这一场',
  'port.outTitle': '从这一场拖出一条因果',
  'lane.collapsedCount': '{n} {unit}（已收起）',
  'selection.deleteSequenceTitle': '删掉这场戏（连着它的 {edges} 条因果边一起删；撤销会把边一起建回来，编号会变）',
  'selection.deleteLaneTitle': '删掉这一条（分组或线）会把别处场戏身上的这个标签一起摘掉；撤销会重建一条（新号）并把这些标签补回去',
  'selection.deleteMany': '删掉这 {n} 条',
  'selection.deleteManyTitle': '删掉选中的 {n} 场戏（连着它们的 {edges} 条因果边一起删；撤销会把边一起建回来，编号会变）',
  'selection.moveBack': '往前挪一拍（v3 的叙事顺序由因果边决定，不再改列表位置）',
  'node.insertAfterTitle': '在这条之后插一场',
  'node.deleteTitle': '删掉{noun}（可撤销：撤销会建一条新号的回来，内容一样）',
  'node.deleteEventTitle': '删掉这场戏（连着它的 {edges} 条因果边一起删；撤销会把边一起建回来，编号会变）',
  'search.placeholder': '输入要找的那几个字',
  'search.none': '大纲里没有哪一格写着这几个字',
  'search.jumpHint': '回车逐处跳 · ⇧回车反向 · 方向键也能跳',
  'search.wrappedForward': '后面没有了，回到第 1 处',
  'search.wrappedBackward': '前面没有了，回到最后一处',
  'empty.title': '这份大纲还是空的',
  'empty.hint': '先立一场戏，再把分组与线贴上去',
  'empty.readOnly': '这份大纲里还没有任何一场戏',
  'node.laneTag': '分组 {lanes}',
  'lane.unplaced': '还没贴任何分组',
  'hint.shortcuts':
    '滚轮平移 · ⌘滚轮缩放 · Shift 拖空白框选 · 拖卡片挪位置（会自动吸附对齐） · 从卡片左右圆点拖出因果线（⌥ 是支线；松手在空白处新建一场接上） · 悬停线上那枚＋在中间插一场戏 · Tab 在这条之后加一场戏 · Enter 末尾加一场戏 · ⌘Enter 新建分组 · ←→↑↓ 逐条走 · ⌥←→↑↓ 微调选中（⇧ 十像素） · ⌘F 找 · Delete 删选中 · ⌘C/⌘V 复制粘贴（边不跟着复制） · ⌘Z 撤销 · ⌘1 整理排版 · ⌘2 适应视图',
  'canvas.aria': '大纲画布',
}
