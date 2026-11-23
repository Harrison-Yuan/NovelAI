/**
 * 会话过程投影 —— 前端侧的类型镜像
 *
 * 权威定义在后端 `app/langgraph_agent/transcript.py`，这里是它的 TypeScript 形态。
 * 两边同名的意义：**前端不做折叠**，只把后端折好的节点按 id 合并再渲染。
 * 一旦这里长出"从 SSE 帧里推导出结构"的代码，就等于把折叠搬回了前端 ——
 * 那正是本次重构要消灭的第二份折叠（P2/P3/P9/P12 都是它的表现）。
 *
 * 改字段请同时改后端 `node_to_dict` / `patch_to_dict`，两处必须一起动。
 */

/** 工具的动作性质（领域语言）。措辞来自后端 presentation.py，只有产地一份。 */
export type NodeKind =
  | "read"
  | "search"
  | "edit"
  | "fetch"
  | "check"
  | "plan"
  | "other"

/** 一次工具调用的状态。running/lost 都是**派生**的，不是谁写进去的。 */
export type ToolState = "running" | "ok" | "error" | "lost"

/** notice 的主题：记"这件事是什么"，不记"听起来多严重"。语气由主题派生。 */
export type NoticeKind =
  | "budget"     // 会话成本触顶
  | "overflow"   // 上下文超窗，已压缩后重试
  | "handoff"    // 上下文交接重置
  | "limit"      // 撞到轮次 / 输出预算上限并因此停下
  | "quality"    // 审查与审计发现
  | "style"      // 文风基线：最近几章偏离了这本书量出来的那条带（只播报，不改稿）
  | "failure"    // 这轮炸了
  | "info"       // 其余状态播报

/**
 * 委派指针：这一格工具调用派生了一个**子运行**（`spawn_subagent`）。
 *
 * 只有指针：子的过程与账都在子自己那条 transcript 里
 * （`GET /sessions/{child_session_id}/transcript`，同一个投影、同一套类型）。
 * 父侧不抄第二份 —— 抄了就有两处会各说一遍、且子还在跑时父侧那份必然先变成假话。
 * **连子的结局都不抄**：那一格的成败用 `ToolNode.state`（ok / error / lost）说，
 * 子做得怎样去子那条流里看。指针出自 `subagent/spawn`，也就是**派发那一刻** ——
 * 所以这一格还在转圈的时候就能点进去看子的实时进度。
 * 权威在后端 `event_log.DELEGATION_POINTER_FIELDS`，改字段两边一起动。
 */
export interface DelegationPointer {
  child_session_id: string
  /** 在委派链上的第几层（用户直接发起的会话是 0） */
  delegation_depth?: number
}

export interface ToolNode {
  node_type: "tool"
  node_id: string
  call_id: string
  name: string
  turn: number | null
  step: number | null
  kind: NodeKind
  /** 面向作品的一句话（"读了第5章《雨夜》"），作者默认只读这一行 */
  headline: string
  args: Record<string, unknown>
  state: ToolState
  started_ts: string
  duration_ms?: number | null
  result?: string | null
  /** 结果被裁过 —— 界面不得把局部画成全部（P11） */
  result_truncated?: boolean
  total_chars?: number | null
  error?: string | null
  error_code?: string | null
  locations?: string[]
  count?: number | null
  /** 工具申报的总数（与 count 不等时说明只展示了一部分） */
  count_total?: number | null
  /** 这一格是崩溃恢复时补写的收尾：结果未知，画 lost 不画 failed */
  synthesized?: boolean
  /** 这一格派生了一个子运行：只有指针。展开看的是子那条 transcript */
  delegation?: DelegationPointer | null
}

export interface NoticeNode {
  node_type: "notice"
  node_id: string
  turn: number | null
  step: number | null
  kind: NoticeKind
  text: string
}

/** 这一轮模型说了什么、想了什么（落盘版） */
export interface AttemptNode {
  node_type: "attempt"
  node_id: string
  turn: number
  step: number | null
  reasoning: string
  text: string
  reasoning_truncated?: boolean
  text_truncated?: boolean
}

export type TranscriptNode = ToolNode | NoticeNode | AttemptNode

/** `next` 车道：当前目标。来自 update_goal 工具的结构化声明，不是散文。 */
export interface GoalCard {
  node_type: "goal"
  node_id: string
  goal_id: string
  title: string
  status: "active" | "paused" | "completed" | "blocked"
  note?: string | null
  /** ★ 模型自报进度：只当自述文本显示，不当进度条分母 */
  self_reported_progress?: number | null
  updated_seq: number
}

/**
 * 本轮的 token / 成本记账。字段清单的权威在后端
 * `llm/token_tracker.build_turn_metadata` —— 换算只有那一处，产出的键也就只有那一份。
 * 它跟着 `assistant/message` 进事件流，再由 `patch.metadata` 带出：
 * 与答案同格、同时到，不再单独占一帧"正文为空的正文事件"。
 */
export interface TurnMetadata {
  tokens?: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
  /** 混合记账：当前消息链估算 token 数 */
  context_estimated?: number
  /** 实际用量 RMB 成本（官方定价，含缓存折扣） */
  cost_rmb?: number
}

/** 后端判定"这一轮最终交付的是哪条消息"，前端不再自己猜 lastReply */
export interface TurnView {
  turn: number
  user_text: string
  /** 按到达顺序；同一格被后续 patch 覆盖（不挪位置） */
  nodes: TranscriptNode[]
  goal?: GoalCard | null
  answer: string
  answer_seq?: number | null
  status?: string | null
  /**
   * 作者把这一轮撤回了。**这一轮照旧完整呈现**，只是画成已作废。
   *
   * 它同时是"模型不再记得这段对话"的原因：撤回时事件流追加一条 `turn/voided`，
   * 事实源一字不改，而喂模型的那份投影（`context_messages`）按 seq 区间把它剔掉。
   * 也就是说这个字段为真时，屏幕上还在、下一轮上下文里没有了 —— 这正是想要的效果，
   * 别把它读成"这条已经删了"，也别在 UI 上把它藏起来。
   */
  voided: boolean
  counts: Record<string, number>
  started_ts: string
  ended_ts: string
  metadata: TurnMetadata
  /**
   * 逐字预览中的那一格（`content` = 正文，`thought` = 推理）。
   *
   * 它不是第二个事实源：只有这里会写它，而任何一次事实落地都会把它清掉
   * （正文由 `answer` 清，推理由同 step 的 attempt 节点清）。
   */
  live?: LiveText | null
}

export interface LiveText {
  kind: 'content' | 'thought'
  /** 与后端盖章的 step 同一个数；换 step 即重开，不把两格的话接成一句 */
  step: number | null
  text: string
}

/** SSE `process` 帧的载荷 —— 与后端 `TurnPatch` 同构，缺省字段表示"没变" */
export interface TurnPatch {
  turn: number | null
  seq: number
  user_text?: string | null
  nodes: TranscriptNode[]
  goal?: GoalCard | null
  answer?: string | null
  answer_seq?: number | null
  status?: string | null
  /** 只有 true 会送来（null = 这格没变）。见 `TurnView.voided` 的说明 */
  voided?: boolean | null
  counts?: Record<string, number> | null
  started_ts?: string | null
  ended_ts?: string | null
  metadata?: TurnMetadata | null
  diagnostics: ProjectionDiagnostic[]
  /** 这一次新交出去的悬句（与 diagnostics 同一条合并规则：**只追加**，谁都不吞谁） */
  unclaimed_user_messages: UnclaimedUserMessage[]
}

export interface ProjectionDiagnostic {
  kind: string
  seq: number | null
  detail: string
}

/**
 * 作者说了、却没有任何一轮接住的话。
 *
 * 权威在后端 `transcript.Projector._take_pending_user_message`：既没有 `turn/start`
 * 来认领、也没有带盖章轮号的失败 notice 当它的下场，那句话就落到这里。
 *
 * 它与 `ProjectionDiagnostic` 是**两笔账**，刻意不合并：诊断记的是"过程记录缺了一格"
 * （作者无从行动，只能红在测试里），这一格记的是"我有一句话没人接住"（作者原地能重发）。
 * 两个判据不许抢同一件事。
 *
 * `text` 是**原文不裁**（裁过的字拿去重发等于系统悄悄改了作者的指令），
 * `seq`/`ts` 是**那句话自己的**坐标（不是"折叠走到哪儿了"）——界面据此能说清
 * "这是 10-14 那次说的"，而不假装它是最新的一条。
 */
export interface UnclaimedUserMessage {
  seq: number
  ts: string
  text: string
}

/** GET /sessions/{id}/transcript 的响应 */
export interface TranscriptResponse {
  session_id: string
  last_seq: number
  turns: TurnView[]
  diagnostics: ProjectionDiagnostic[]
  unclaimed_user_messages: UnclaimedUserMessage[]
}
