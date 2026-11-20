/**
 * 组件的 **props 表**（`index.ts` 把它转出去；这就是对外契约）
 *
 * 形状按 antd 的那几条习惯走，理由不是"像 antd"，而是那几条各自解决一个真问题：
 *
 * · **受控 / 非受控两轨**（`viewState` + `onViewStateChange` 对 `defaultViewState`）：
 *   调用方想自己拿捏视角与坐标（比如"滚到第一条"那个动作）就给受控那一轨，
 *   不想管就只给 `defaultViewState`，组件自己记 —— 两条轨**都不许**组件去碰存储。
 * · **`classNames` 分槽**：改样式的人不必覆写内部选择器、也不必 fork；
 *   每个槽只加一个类名，主题那份靠 CSS variables（见 `styles/outline-canvas.css`）。
 * · **插槽而不是布尔开关**（`render*`）：`showAdoptionButton` 那种开关每加一种需求就长一个 prop，
 *   而本项目要的其实是"这一格画什么都归我"。
 * · **措辞是一份数据**（`messages`）：不是散在组件里的中文字面量。
 */
import type { CSSProperties, ReactNode } from 'react'

import type { CanvasData, CanvasNodeData, CanvasViewState, WritePatch } from './types.ts'
import type { CanvasMessages } from './messages.ts'

export type { WritePatch }

/** 可以加类名的槽（**每一槽都在 `OutlineCanvas.tsx` 里真接上了**：列了却没接的槽就是一个骗人的 prop）。 */
export type CanvasSlot =
  | 'root'
  | 'viewport'
  | 'world'
  | 'edge'
  | 'node'
  | 'hint'

/** 一行卡上那几个位置由调用方画。 */
export interface CanvasNodeSlotContext {
  /** 把调用方自己的读数回写进这一行（本项目 = 打完标之后回写采纳态）。
   * ⚠️ 它**不发任何补丁、不进撤销栈**：写入是调用方自己那扇门的事，
   * 这里只是"那边已经改了，画布照着重画"。 */
  commit: (payload: Record<string, unknown>) => void
  readOnly: boolean
}

export interface OutlineCanvasProps {
  /** 一次读数：那两条平列 + 那份形状（格名、列名、收起时画哪一格全在这里）。 */
  data: CanvasData
  /** 唯一的内容写通路。没接 ⇒ 任何内容动作都会被**说出来**，不许静默演成"保存好了"。 */
  onPatch?: WritePatch
  /** 受控的展示层投影（视角 / 坐标 / 折叠）。给了就以它为准。 */
  viewState?: CanvasViewState
  /** 非受控时的初值（只在挂载时吃一次）。 */
  defaultViewState?: CanvasViewState
  /** 投影变了：防抖一次，**卸载前再补一次**（漏掉那一下，作者最后摆的位置会静默丢掉）。 */
  onViewStateChange?: (state: CanvasViewState) => void
  /**
   * 注入的"收屏"动作。没接 ⇒ 这一屏不接 Esc 收起（组件不知道自己被装在弹窗还是别处，
   * 它只说"这屏该收了"）。
   */
  onRequestClose?: () => void
  /**
   * 只读：格子不能打字、动作条与卡片上那两枚就近动作**整对不出现**（不给按不动的按钮）、
   * 内容命令一概不发。视角、折叠，以及**按内容找**（`⌘F`）那一条**照常**能用 ——
   * 查找不改一个字节，把只读算进它的渲染条件就是不让"只是在看"的人找东西。
   */
  readOnly?: boolean
  /**
   * 新建一个分组 / 一条线时**预填**的那几格（本项目 = 分组 / 线的占位名字）。
   * ⚠️ 组件自己**不编内容**：没有这一格就留空。
   */
  newGroupFields?: Record<string, string>
  newThreadFields?: Record<string, string>
  /** 那块可聚焦画布的无障碍名字（默认取 `messages['canvas.aria']`）。 */
  ariaLabel?: string

  className?: string
  style?: CSSProperties
  /** 分槽加类名（antd 那一套 `classNames`）。 */
  classNames?: Partial<Record<CanvasSlot, string>>
  /** 措辞覆盖：只写想改的那几条（见 `messages.ts`）。 */
  messages?: CanvasMessages

  /** 节点卡右上角：本项目在这里放「采纳 / 退回待批」那枚按钮。 */
  renderNodeActions?: (node: CanvasNodeData, ctx: CanvasNodeSlotContext) => ReactNode
  /** 节点卡头部那枚小徽标：本项目在这里放「待批」。 */
  renderNodeBadge?: (node: CanvasNodeData) => ReactNode
  /** 节点卡底部那一行状态话。 */
  renderNodeStatus?: (node: CanvasNodeData) => ReactNode
  /** 工具条右侧的额外读数：本项目在这里放「N 条待批」。 */
  renderToolbarExtra?: (rows: { events: CanvasNodeData[]; groups: CanvasNodeData[]; threads: CanvasNodeData[] }) => ReactNode
  /** 内容区上方那块调用方的说明：本项目在这里说那三句真话（没这份文件 / 读不出来 / 没格子放）。 */
  renderHeader?: () => ReactNode
}
