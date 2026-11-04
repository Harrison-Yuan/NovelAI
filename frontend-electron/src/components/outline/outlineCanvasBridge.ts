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
 * · **`adoption` 与 `source` 进 `payload`**：组件一个字段都不读，整片交给插槽（`OutlineCanvasAdoption.tsx`）。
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
const ENTRY_ACTIONS: readonly string[] = ['create', 'update', 'delete', 'move']

/** 缺省那份读数（还没读到任何东西时也要能画一只空画布，而不是炸）。 */
export const EMPTY_OUTLINE_VIEW: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  missing_cells: [],
  events: [],
  volumes: [],
  unknown_keys: [],
  event_count: 0,
  volume_count: 0,
  pending_count: 0,
  cell_labels: { events: [], volumes: [] },
}

/**
 * 那两条平列叫什么、收起时画哪一格、归属那一格在补丁里叫什么。
 *
 * ⚠️ `headline` 是**版面选择**而不是内容判断：事件收起来只画 `happen`（唯一必填的那一格），
 * 卷只画 `name`。组件不许自己知道"哪一格是必填的"，所以这里点名。
 * 这一处由 `backend/tests/test_outline_canvas.py` 钉着（只许这一处）。
 */
export function outlineCanvasSchema(cellLabels: OutlineView['cell_labels']): CanvasSchema {
  return {
    sequence: {
      collection: 'events',
      noun: '一条事件',
      unit: '条',
      headline: 'happen',
      cells: cellLabels.events as CanvasCellSpec[],
      tagField: 'in_volumes',
    },
    lane: {
      collection: 'volumes',
      noun: '一卷',
      unit: '卷',
      headline: 'name',
      cells: cellLabels.volumes as CanvasCellSpec[],
    },
  }
}

/**
 * 一行投影 → 画布上的一行。
 *
 * ⚠️ `adoption` 的三态**不许折叠**：投影交 `null` 是"没记过"，`undefined` 才是
 * "这条读路没交出这一格"。两者都收进 `payload` 原样带着，让插槽能说出"读不到"。
 * ⚠️ `source` 不在投影里（后端 `_row_to_dict` 没交这一格）。这里**不猜**它是 `user` 还是 `agent`：
 * 把"我们没交"读成"它是某某"是契约 30 禁的那类冒充。
 */
function toNode(row: OutlineRowView): CanvasNodeData {
  const cells: Record<string, string> = {}
  for (const cell of row.cells) cells[cell.key] = cell.text
  return {
    id: row.id,
    cells,
    laneIds: [...(row.in_volumes ?? [])],
    payload: {
      adoption: 'adoption' in row ? row.adoption : undefined,
      source: null,
    },
  }
}

/** 整份读数 → 组件要的那一份（**唯一一处**转换）。 */
export function toCanvasData(view: OutlineView): CanvasData {
  return {
    schema: outlineCanvasSchema(view.cell_labels ?? EMPTY_OUTLINE_VIEW.cell_labels),
    sequence: (view.events ?? []).map(toNode),
    lane: (view.volumes ?? []).map(toNode),
  }
}

/** 组件交来的那一次写 → 后端那一个请求体。列名与动作名都要对上那张表。 */
export function toEntryPatch(patch: CanvasPatch): OutlineEntryPatch {
  const collection: OutlineCollection | undefined =
    patch.collection === 'events' || patch.collection === 'volumes' ? patch.collection : undefined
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
  return {
    entry_id: receipt.entry_id,
    index: receipt.index,
    shifted: receipt.shifted ?? {},
    node: { payload: { adoption: receipt.adoption, source: receipt.source } },
  }
}

/**
 * 这个项目里对作者说的那些话（措辞的**产地**，不在组件里）。
 *
 * 组件那份缺省话是通用形状（「新建{noun}」「已写入」），而"大纲"这一格有它自己的说法：
 * 「挪叙事顺序」「新的一卷」「已写进大纲」。这些字一律不许长在 `canvas/` 目录里。
 */
export const OUTLINE_CANVAS_MESSAGES: CanvasMessages = {
  'cmd.setLanes': '改落在哪几卷',
  'cmd.move': '挪叙事顺序',
  'cmd.create': '新建{noun}',
  'notice.saved': '{label}：已写进大纲',
  'notice.noReply': '这一次没写进去：后端没答上来。画布上看到的还不算数。',
  'toolbar.newLane': '新的一卷',
  'toolbar.newLaneTitle': '新建一卷（⌘Enter）：卷是平表的一行，不在叙事链上',
  'toolbar.newSequence': '新的事件',
  'toolbar.newSequenceTitle': '新建一条事件（Tab）：选中了哪一条就插在那条之后 —— 它就是叙事的下一步',
  'toolbar.search': '在大纲里找（⌘F）',
  'toolbar.counts': '{sequence} 条 · {lane} 卷',
  'toolbar.saving': '正在写盘…',
  'toolbar.fitView': '适应视图',
  'toolbar.fitViewTitle': '把整张大纲装进这一屏（⌘2；只缩小、不放大）',
  'toolbar.collapseAll': '收起所有卷',
  'toolbar.expandAll': '展开所有卷',
  'toolbar.collapseAllTitle': '把每一卷都收起 / 展开：只省纵向空间，大纲内容一个字节不动',
  'selection.many': '已选 {n} 条',
  'selection.clear': '取消选择',
  'node.detachLaneTitle': '把这条事件从「{lane}」里摘掉（它在画布上的位置不动）',
  'lane.collapsedCount': '{n} {unit}（已收起）',
  'selection.deleteSequenceTitle': '删掉这条事件（撤销会建回来：内容一样，编号会变）',
  'selection.deleteLaneTitle': '删掉一卷会同时摘掉别处事件身上这个标签；撤销会重建一卷（新号）并把这些标签补回去',
  'selection.deleteMany': '删掉这 {n} 条',
  'selection.deleteManyTitle': '删掉选中的 {n} 条事件（撤销会建回来：内容一样，编号会变）',
  'selection.moveBack': '往前挪一拍（改列表位置 = 改叙事顺序；盘上没有 order 那一格）',
  'node.insertAfterTitle': '在这条之后插一条事件',
  'node.deleteTitle': '删掉{noun}（可撤销：撤销会建一条新号的回来，内容一样）',
  'search.placeholder': '输入要找的那几个字',
  'search.none': '大纲里没有哪一格写着这几个字',
  'search.jumpHint': '回车逐处跳 · ⇧回车反向 · 方向键也能跳',
  'search.wrappedForward': '后面没有了，回到第 1 处',
  'search.wrappedBackward': '前面没有了，回到最后一处',
  'empty.title': '这份大纲还是空的',
  'empty.hint': '先立一条事件，再决定它落在哪一卷',
  'empty.readOnly': '这份大纲里还没有任何一条事件',
  'node.laneTag': '落在 {lanes}',
  'lane.unplaced': '还没归到任何一卷',
  'hint.shortcuts':
    '滚轮平移 · ⌘滚轮缩放 · Shift 拖空白框选 · 拖到另一条事件上换叙事顺序 · 拖进另一卷改归属（拖进「还没归卷」那道摘掉） · 拖卷卡上下换卷序 · Tab 在这条之后加一条 · Enter 末尾加一条 · 双击空白也是末尾加一条 · ⌘Enter 新的一卷 · ←→↑↓ 逐条走 · ⌘F 找 · Delete 删选中 · ⌘Z 撤销 · ⌘1 整理排版 · ⌘2 适应视图',
  'canvas.aria': '大纲画布',
}
