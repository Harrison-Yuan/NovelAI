/**
 * 投影状态的合并 —— 前端做的**只**有这一步
 *
 * 这是后端 `transcript.merge_patch()` 的 TypeScript 翻译，规则一样只有三条：
 * 1. 节点按 `node_id` 覆盖（不挪位置 —— 到达顺序就是显示顺序）；
 * 2. 轮次级标量按字段名覆盖（patch 里为 null/undefined 的字段表示"这次没变"）；
 * 3. diagnostics 追加，不覆盖（每条都在说"这里少了一点什么"，谁都不该吞掉谁）。
 *
 * 为什么单独成文件：这里是"实时看到的东西"与"刷新后看到的东西"唯一的交汇点。
 * 一旦它长出第四条规则（"按名字找最后一个工具"、"answer 为空就取最后一条正文"），
 * 第二份折叠就回来了 —— 而它长回来的样子通常是一行"顺手加的兜底"。
 */
import type {
  ProjectionDiagnostic,
  TranscriptNode,
  TranscriptResponse,
  TurnPatch,
  TurnView,
} from '@/types/transcript.types'

export interface TranscriptState {
  /** 轮号 → 轮视图 */
  turns: Map<number, TurnView>
  diagnostics: ProjectionDiagnostic[]
  lastSeq: number
}

export function emptyTranscript(): TranscriptState {
  return { turns: new Map(), diagnostics: [], lastSeq: 0 }
}

function blankTurn(turn: number): TurnView {
  return {
    turn,
    user_text: '',
    nodes: [],
    goal: null,
    answer: '',
    answer_seq: null,
    status: null,
    counts: {},
    started_ts: '',
    ended_ts: '',
    metadata: {},
    live: null,
  }
}

function withTurn(state: TranscriptState, turn: TurnView): TranscriptState {
  const turns = new Map(state.turns)
  turns.set(turn.turn, turn)
  return { ...state, turns }
}

function indexOfNode(nodes: TranscriptNode[], nodeId: string): number {
  for (let i = 0; i < nodes.length; i++) {
    if (nodes[i].node_id === nodeId) return i
  }
  return -1
}

/**
 * 并入一份投影补丁。纯函数：返回新状态，React 才看得见变化。
 *
 * `turn === null` 的补丁只带 diagnostics（例如未知事件类型），它讲的是事件流自己的
 * 事，不属于任何一轮 —— 不能为了收它凭空造一张空轮卡。
 */
export function applyPatch(state: TranscriptState, patch: TurnPatch): TranscriptState {
  const withDiags: TranscriptState = patch.diagnostics?.length
    ? { ...state, diagnostics: [...state.diagnostics, ...patch.diagnostics] }
    : state
  let next: TranscriptState = {
    ...withDiags,
    turns: new Map(withDiags.turns),
    lastSeq: Math.max(withDiags.lastSeq, patch.seq || 0),
  }
  if (patch.turn === null || patch.turn === undefined) return next

  const turnNo = patch.turn
  const prev = next.turns.get(turnNo) ?? blankTurn(turnNo)
  const merged: TurnView = { ...prev, nodes: prev.nodes.slice() }

  for (const node of patch.nodes || []) {
    const at = indexOfNode(merged.nodes, node.node_id)
    if (at >= 0) merged.nodes[at] = node        // 覆盖内容，**不**挪位置
    else merged.nodes.push(node)
    // 这一格落盘了 → 逐字预览交给它（attempt 接管推理，answer 接管正文）
    if (node.node_type === 'attempt' && merged.live?.kind === 'thought'
        && merged.live.step === node.step) {
      merged.live = null
    }
  }

  if (patch.user_text != null) merged.user_text = patch.user_text
  if (patch.goal != null) merged.goal = patch.goal
  if (patch.answer != null) {
    merged.answer = patch.answer
    // 正文的事实到了，逐字预览退场（两者是同一句话的两个时刻）
    if (merged.live?.kind === 'content') merged.live = null
  }
  if (patch.answer_seq != null) merged.answer_seq = patch.answer_seq
  if (patch.status != null) merged.status = patch.status
  if (patch.counts != null) merged.counts = patch.counts
  if (patch.started_ts != null) merged.started_ts = patch.started_ts
  if (patch.ended_ts != null) merged.ended_ts = patch.ended_ts
  if (patch.metadata != null) merged.metadata = patch.metadata

  next.turns.set(turnNo, merged)
  return next
}

/**
 * 逐字预览（`content` = 正文，`thought` = 推理）。
 *
 * 它**不是**第二份折叠：预览只有一个去处（`turn.live`），而且任何一次"事实落地"
 * 都会清掉它 —— 正文由 `patch.answer` 清，推理由同 step 的 attempt 节点清。
 * 所以"实时看到的"与"刷新看到的"可能不同的窗口，恰好只有"这一格还在生成"那一段。
 *
 * 换步即重开：step 变了说明上一格已经结束，绝不能把两格的话接成一句。
 */
export function appendLive(
  state: TranscriptState,
  turn: number,
  step: number | null | undefined,
  kind: 'content' | 'thought',
  delta: string
): TranscriptState {
  if (!delta) return state
  const prev = state.turns.get(turn) ?? blankTurn(turn)
  if (prev.answer && kind === 'content') return state   // 事实已落地，预览不再说话
  const live = prev.live
  const merged: TurnView = {
    ...prev,
    live: {
      kind,
      step: step ?? null,
      text: (live && live.kind === kind && live.step === (step ?? null) ? live.text : '') + delta,
    },
  }
  return withTurn(state, merged)
}

/** 收尾兜底：DONE 之后不该再有"正在生成"的样子挂着 */
export function clearLive(state: TranscriptState, turn: number): TranscriptState {
  const prev = state.turns.get(turn)
  if (!prev || prev.live === null) return state
  return withTurn(state, { ...prev, live: null })
}

/**
 * 本地回声：把"我刚说的那句话"填进正在跑的这一轮。
 *
 * 这是**已知缺口的临时补丁**，不是折叠：投影本来就该带 `user_text`，
 * 但 `user/message` 目前由传输层在拿到会话锁之后、运行上下文建立之前写入
 * （另一个 SessionEventLog 实例，且此刻投影还没挂上 sink），
 * 所以它进不了实时那条流。刷新之后它照样会被 `GET /transcript` 折出来 ——
 * 也就是说这两个时刻填进**同一个字段**的是同一句话的两种到达方式，
 * 而不是两套解释。正解在后端（把这条写入挪进运行上下文之内），
 * 见 docs/transcript-projection.md §9.1 步 4b 的偏离记录。
 */
export function applyUserEcho(
  state: TranscriptState,
  turn: number,
  text: string
): TranscriptState {
  const prev = state.turns.get(turn)
  if (!prev || prev.user_text) return state   // 事实源带来的那份优先
  return withTurn(state, { ...prev, user_text: text })
}

/** GET /transcript 的响应 → 同一份状态。历史与实时共用一个形状，这就是全部要点 */
export function fromTranscriptResponse(data: TranscriptResponse): TranscriptState {
  const turns = new Map<number, TurnView>()
  for (const t of data.turns || []) {
    turns.set(t.turn, { ...blankTurn(t.turn), ...t, nodes: t.nodes || [] })
  }
  return { turns, diagnostics: data.diagnostics || [], lastSeq: data.last_seq || 0 }
}

/** 显示顺序：轮号升序。轮内的节点**不重排** —— 到达顺序就是发生顺序 */
export function listTurns(state: TranscriptState): TurnView[] {
  return [...state.turns.values()].sort((a, b) => a.turn - b.turn)
}

/** 这一轮还在干活吗（转圈的指示灯） */
export function turnIsWorking(turn: TurnView): boolean {
  if (turn.status) return false
  return turn.nodes.some((n) => n.node_type === 'tool' && n.state === 'running')
}
