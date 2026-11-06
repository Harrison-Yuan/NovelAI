/**
 * 组件里所有**对作者说话**的那几句话（缺省中文；`messages` 逐条覆盖）
 *
 * 为什么单独立一只文件而不是就地写中文字面量：
 * · 开源出去之后，第二语言的用户只需要传一份 `messages`，不需要 fork 组件；
 * · 本项目要说的那些带本体味的话（「新的事件」「新建一条线」「已写进大纲」）
 *   本来就不该长在组件里 —— 它们是**措辞**，措辞归调用方。
 * · 更要紧的一条：数据层（`store/`）里那些"撤不回来"的句子也走这张表。
 *   句子有第二个产地，加一档说法时迟早有一处漏（本仓批过好几轮的那类错）。
 *
 * ⚠️ `{token}` 由 `t()` 替换；少传一个参数就**原样留着** `{token}` ——
 * 那比悄悄替换成空串好：漏了参数在屏幕上看得见，空串看不见。
 */

export type CanvasMessageKey =
  // ── 命令名（进撤销栈、进"已保存"那句）──
  | 'cmd.updateCell'
  | 'cmd.setLanes'
  | 'cmd.create'
  | 'cmd.insertBetween'
  | 'cmd.paste'
  | 'cmd.delete'
  | 'cmd.move'
  | 'cmd.setPosition'
  | 'cmd.clearPositions'
  | 'cmd.collapse'
  | 'cmd.expand'
  // ── 数据层的下落 ──
  | 'notice.saved'
  | 'notice.detail'
  | 'notice.noReply'
  | 'notice.noWrite'
  | 'notice.undoFailed'
  | 'notice.redoFailed'
  | 'notice.readOnly'
  | 'undo.empty'
  | 'undo.unsettled'
  | 'undo.unlanded'
  // ── 工具条 ──
  | 'toolbar.zoomIn'
  | 'toolbar.zoomOut'
  | 'toolbar.scale'
  | 'toolbar.autoLayout'
  | 'toolbar.autoLayoutTitle'
  | 'toolbar.undo'
  | 'toolbar.redo'
  | 'toolbar.newLane'
  | 'toolbar.newLaneTitle'
  | 'toolbar.newSequence'
  | 'toolbar.newSequenceTitle'
  | 'toolbar.search'
  | 'toolbar.counts'
  | 'toolbar.saving'
  | 'toolbar.synced'
  | 'toolbar.fitView'
  | 'toolbar.fitViewTitle'
  | 'toolbar.gridTitle'
  | 'toolbar.collapseAll'
  | 'toolbar.expandAll'
  | 'toolbar.collapseAllTitle'
  // ── 右键菜单（一次右键弹"新建"两个入口） ──
  | 'context.newSequenceAfter'
  // ── 选区那一排 ──
  | 'selection.delete'
  | 'selection.deleteSequenceTitle'
  | 'selection.deleteLaneTitle'
  | 'selection.moveBack'
  | 'selection.moveForward'
  | 'selection.many'
  | 'selection.clear'
  | 'selection.deleteMany'
  | 'selection.deleteManyTitle'
  | 'selection.arrange'
  | 'arrange.alignLeft'
  | 'arrange.alignCenterX'
  | 'arrange.alignRight'
  | 'arrange.alignTop'
  | 'arrange.alignMiddleY'
  | 'arrange.alignBottom'
  | 'arrange.distributeX'
  | 'arrange.distributeY'
  // ── 小地图（全图缩略 + 我在看哪一块） ──
  | 'minimap.aria'
  // ── 查找（只读也照常可用：它不改一个字节） ──
  | 'search.placeholder'
  | 'search.close'
  | 'search.none'
  | 'search.count'
  | 'search.total'
  | 'search.jumpHint'
  | 'search.wrappedForward'
  | 'search.wrappedBackward'
  | 'search.next'
  | 'search.prev'
  // ── 节点卡 ──
  | 'node.collapseTitle'
  | 'node.expandTitle'
  | 'node.provisional'
  | 'node.laneTag'
  | 'node.restCells'
  | 'node.blankCell'
  | 'node.insertAfterTitle'
  | 'node.deleteTitle'
  | 'node.detachLaneTitle'
  | 'node.openHint'
  | 'drawer.close'
  | 'drawer.aria'
  // ── 连线（从卡片端口拖出） ──
  | 'connect.dragHint'
  | 'connect.branchHint'
  | 'connect.invalidSelf'
  | 'connect.invalidDuplicate'
  | 'connect.invalidCycle'
  | 'connect.invalidMainOut'
  | 'connect.invalidMainIn'
  | 'connect.delete'
  | 'connect.deleteTitle'
  | 'edge.insertTitle'
  | 'port.inTitle'
  | 'port.outTitle'
  | 'lane.unplaced'
  | 'lane.collapsedCount'
  // ── 空画布那个起点（只有能改的时候才给两枚按钮） ──
  | 'empty.title'
  | 'empty.hint'
  | 'empty.readOnly'
  // ── 底那两条说明 ──
  | 'hint.shortcuts'
  | 'hint.culled'
  | 'canvas.aria'

export type CanvasParams = Record<string, string | number>

/** 覆盖用的一份：只写想改的那几条。 */
export type CanvasMessages = Partial<Record<CanvasMessageKey, string>>

export const zhCN: Record<CanvasMessageKey, string> = {
  'cmd.updateCell': '改一格内容',
  'cmd.setLanes': '改归属',
  'cmd.create': '新建{noun}',
  'cmd.insertBetween': '在中间插入{noun}',
  'cmd.paste': '粘贴 {n} 条',
  'cmd.delete': '删掉{noun}',
  'cmd.move': '调整顺序',
  'cmd.setPosition': '挪画布上的位置',
  'cmd.clearPositions': '一键整理排版',
  'cmd.collapse': '收起这一条',
  'cmd.expand': '展开这一条',

  'notice.saved': '{label}：已写入',
  'notice.detail': '{detail}',
  'notice.noReply': '这一次没写进去：那边没答上来。画布上看到的还不算数。',
  'notice.noWrite': '这次改动没落盘：画布没接到写通路',
  'notice.undoFailed': '撤销没写成，画布上这一次先按撤掉显示：{detail}',
  'notice.redoFailed': '重做没写成：{detail}',
  'notice.readOnly': '现在是只读：这些内容不许改',
  'undo.empty': '没有可撤销的动作了',
  'undo.unsettled': '刚新建的那一条还没等到回执 —— 等它落定，或让它落定之后再撤',
  'undo.unlanded': '这一次还没落定，等它写完再撤',

  'toolbar.zoomIn': '放大',
  'toolbar.zoomOut': '缩小',
  'toolbar.scale': '当前缩放',
  'toolbar.autoLayout': '整理排版',
  'toolbar.autoLayoutTitle': '一键整理排版（⌘1）：把坐标交回布局算，不动内容',
  'toolbar.undo': '撤销（⌘Z）',
  'toolbar.redo': '重做（⌘⇧Z）',
  'toolbar.newLane': '新建{noun}',
  'toolbar.newLaneTitle': '新建{noun}：它是一条横道，不在链上',
  'toolbar.newSequence': '新建{noun}',
  'toolbar.newSequenceTitle': '新建{noun}：选中了哪一条就插在那条之后，否则追到队尾（与 Tab 同一个动作）',
  'toolbar.search': '按内容找（⌘F）',
  'toolbar.counts': '{sequence} 项 · {lane} 组',
  'toolbar.saving': '正在写…',
  'toolbar.synced': '已同步',
  'toolbar.fitView': '适应视图',
  'toolbar.fitViewTitle': '把所有内容装进这一屏（只缩小、不放大）',
  'toolbar.gridTitle': '显示网格底纹（只是参考，不吸附；缩小后会自动变疏）',
  'toolbar.collapseAll': '全部收起',
  'toolbar.expandAll': '全部展开',
  'toolbar.collapseAllTitle': '把每一条横道都收起 / 展开：只省纵向空间，内容一个字节不动',
  'context.newSequenceAfter': '在这条之后新建{noun}',

  'selection.delete': '删掉这一条',
  'selection.deleteSequenceTitle': '删掉队列里这一条（撤销会建回来：内容一样，编号会变）',
  'selection.deleteLaneTitle': '删掉这一条横道，别处挂在它身上的标签会一起摘掉；撤销会重建一条（新号）并把这些标签补回去',
  'selection.moveBack': '往前挪一拍（改列表位置 = 改顺序；那边没有 order 这一格可写）',
  'selection.moveForward': '往后挪一拍',
  'selection.many': '已选 {n} 条',
  'selection.clear': '取消选择',
  'selection.deleteMany': '删掉这 {n} 条',
  'selection.deleteManyTitle': '删掉选中的 {n} 条（撤销会建回来：内容一样，编号会变）',
  'selection.arrange': '排整齐',
  'arrange.alignLeft': '左对齐',
  'arrange.alignCenterX': '水平居中',
  'arrange.alignRight': '右对齐',
  'arrange.alignTop': '顶对齐',
  'arrange.alignMiddleY': '垂直居中',
  'arrange.alignBottom': '底对齐',
  'arrange.distributeX': '水平等距',
  'arrange.distributeY': '垂直等距',
  'minimap.aria': '整张图的全景：点一下或拖动，就把那块摆到屏幕正中',

  'search.placeholder': '输入要找的文字',
  'search.close': '收起查找（Esc）',
  'search.none': '没有哪一格写着这几个字',
  'search.count': '第 {at}/{total} 处',
  'search.total': '{total} 处命中',
  'search.jumpHint': '回车逐处跳 · ⇧回车反向',
  'search.wrappedForward': '最后一处之后，回到第 1 处',
  'search.wrappedBackward': '第 1 处之前，回到最后一处',
  'search.next': '下一处',
  'search.prev': '上一处',

  'node.collapseTitle': '收起这一条',
  'node.expandTitle': '展开这一条',
  'node.provisional': '还没落到盘上',
  'node.laneTag': '落在 {lanes}',
  'node.restCells': '还有 {n} 格（点开看）',
  'node.blankCell': '这一格还空着',
  'node.insertAfterTitle': '在这条之后新建{noun}',
  'node.deleteTitle': '删掉{noun}（可撤销：撤销会建一条新号的回来，内容一样）',
  'node.detachLaneTitle': '从「{lane}」里摘掉这一条（它在画布上的位置不动）',
  'node.openHint': '点开在右侧面板里改',
  'drawer.close': '收起编辑面板',
  'drawer.aria': '编辑这一张',

  'connect.dragHint': '拖到另一张卡上连线；松手在空白处会新建一张接上',
  'connect.branchHint': '按住 ⌥ 拖出的是支线（虚线）',
  'connect.invalidSelf': '同一张卡不能连到自己',
  'connect.invalidDuplicate': '这两张之间已经有一条线了',
  'connect.invalidCycle': '这样连会成环：因果不能绕回自己',
  'connect.invalidMainOut': '起点已经有一条主线后继了；换主线先断开原来那条，或按住 ⌥ 建成支线',
  'connect.invalidMainIn': '终点已经有一条主线前驱了；换主线先断开原来那条，或按住 ⌥ 建成支线',
  'connect.delete': '删掉这条线',
  'connect.deleteTitle': '删掉这条线（可撤销：撤销会建一条新号的回来）',
  'edge.insertTitle': '在中间插入{noun}（原来那条因果改成经过它）',
  'port.inTitle': '把另一张接到这一张',
  'port.outTitle': '从这一张拖出一条线',
  'lane.unplaced': '还没归到任何一条横道',
  'lane.collapsedCount': '{n} {unit}（已收起）',

  'empty.title': '这里还什么都没有',
  'empty.hint': '从下面两个起点开始',
  'empty.readOnly': '这份数据里还没有任何一条',

  'hint.shortcuts':
    '滚轮平移 · ⌘滚轮缩放 · Shift 拖空白框选 · 拖卡片挪位置（会自动吸附对齐） · 从卡片左右圆点拖出因果线（⌥ 是支线） · 悬停线上那枚＋在中间插一条 · Tab 在这条之后加一场戏 · Enter 末尾加一场戏 · ⌘Enter 新建分组 · ←→↑↓ 逐条走 · ⌥←→↑↓ 微调（⇧ 十像素） · ⌘F 找 · Delete 删选中 · ⌘C/⌘V 复制粘贴 · ⌘Z 撤销 · ⌘1 整理排版 · ⌘2 适应视图',
  'hint.culled': '画了 {shown}/{total} 个节点 · 可视区 {width}×{height}',
  'canvas.aria': '画布'
}

/** 把 `{token}` 换成读数；**没传的那个 token 原样留着**（看得见漏了参数，比替换成空串好查）。 */
export function t(key: CanvasMessageKey, params?: CanvasParams, override?: CanvasMessages): string {
  const template = override?.[key] ?? zhCN[key]
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in params ? String(params[name]) : whole
  )
}
