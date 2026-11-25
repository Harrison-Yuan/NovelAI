/**
 * Chat 流式处理 Hook —— **只做合并，不做折叠**
 *
 * 这里曾经是本仓的第二份过程折叠（`handleSSEEvent` 那 380 行）：
 * 按 `round ?? 0` 分组累积 thinkingSteps、从 called_tools 里拼"本轮做了什么"、
 * DONE 时遍历步骤找 `lastReply` 当最终回复、把 stats 帧并进 metadata。
 * 每一份这样的推导都要猜后端的意图，而猜的那部分就是 bug 的产地：
 * P2（前端 `?? 0` / 后端 `or 1`）、P3（无轮话术排到链首）、P9（收尾丢正文）、
 * P12（实时与刷新两套形状）全部来自这里。
 *
 * 现在只有四类事，且没有一件是"从事件推出结构"：
 * 1. `process` 帧 → `applyPatch`（后端 `merge_patch` 那三条规则的翻译）；
 * 2. `content` / `thought` 帧 → 追加到 `turn.live`（逐字预览，事实一落地就被覆盖）；
 * 3. `content.actions` → 副作用（让前端重读磁盘，与"过程长什么样"无关）；
 * 4. `done` → 收尾，并从 `GET /transcript` 复核一遍；
 * 5. 展开某个委派格而那一格是空的 → 按指针去 `GET /transcript` 补拉**那条子会话**的投影。
 *    第 5 条是"回看历史"唯一的入口：桶只由实时 SSE 填，刷新/切会话/隔天回看
 *    若不补这一刀，展开委派格就永远只剩一个 session_id。
 *
 * 第 4 条值得说明：投影是事件流的纯函数，所以"读完流再对一次账"是**免费**的正确性 ——
 * 实时那一路只要有任何一格没对上，收尾这一次就把它摆平。
 */

import { useCallback, useRef, useState } from 'react'
import { connectToChatSSE, type ChatStreamHandle } from '@/api/sse.client'
import { getTranscript } from '@/api/chat.api'
import {
  EventType,
  type AnySSEEvent,
  type ContentEvent,
  type ProcessEvent,
  type ThoughtEvent,
} from '@/types/sse.types'
import {
  applyPatch,
  appendLive,
  clearLive,
  emptyTranscript,
  fromTranscriptResponse,
  listTurns,
  type TranscriptState,
} from '@/lib/transcriptStore'
import {
  forgetChild,
  markFailed,
  markFilled,
  requestChild,
  type ChildLoadState,
} from '@/lib/childFetch'
import { isUnsentFailure } from '@/lib/unsentInput'
import type { TurnView } from '@/types/transcript.types'

export type { ChildLoadState } from '@/lib/childFetch'

/** 一条子运行的过程，以及前端此刻对它了解到什么程度。
 *
 *  `idle`（还没去读）与 `ready` 而 turns 为空（读了，它确实没留下过程）必须分开说 ——
 *  混成"空数组"就分不清"没发生"和"我没看"，判据本身在 `lib/childFetch.ts`。 */
export interface ChildView {
  turns: TurnView[]
  state: ChildLoadState
}

interface UseChatStreamOptions {
  /** 一轮流结束（正常 DONE）之后的回调，用于刷新外围视图 */
  onStreamEnd?: () => void
  onError?: (error: Error) => void
  /** 这一轮**一个事件都没收到**就断了：后端没开始处理它（连接被拒 / 499 / 超时）。
   *  那句话只存在于作者手里，退回输入框由外围负责 —— 详见 `send` 里那条判据。 */
  onUnsent?: (message: string) => void
  /** 反面那一半（上线清单第 6 格）：**收到过帧之后**这条连接断了。
   *  这一轮已经进去了、稿子可能已经被改了一半，所以绝不该和"没送出去"共用一句"请重发"。
   *  那句话的措辞在 `lib/unsentInput.ts` 的 `streamBreakNotice()`。 */
  onStreamBreak?: () => void
  /** 后端发来的会话号第一次现身时告诉外围（新会话的号是后端起的，见 `adopt`）。
   *  外围据此把"我在看哪条会话"对上号：后续轮次要续用同一个文件。 */
  onSessionAdopted?: (sessionId: string) => void
}

/** 投影复核失败后的重试间隔（首试之后 2s、6s 各一次；见 `hydrate`） */
const HYDRATE_RETRY_MS = [2000, 6000]

/** 断流之后隔多久去读那份权威投影。
 *
 *  不是随手取的：客户端断开时，后端的收尾（生成器 `finally` 里把这条会话从取消树上摘掉）
 *  与这一轮任务的取消几乎是同时发生的。而"补上 `turn/end(interrupted)`"这件事发生在
 *  **有人打开这条会话的事件流**时，且要求此刻**没有活着的写入方**——
 *  抢在那之前读，修复不会跑，屏幕上那一轮就永远没有终态（转圈不停、改动卡也不出现）。
 *  `cancel()` 里那个 400ms 是同一个理由，这里取同一量级。 */
const STREAM_BREAK_HYDRATE_DELAY_MS = 600

export function useChatStream(options: UseChatStreamOptions = {}) {
  const [transcript, setTranscript] = useState<TranscriptState>(emptyTranscript)
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const [activeTurn, setActiveTurn] = useState<number | null>(null)

  const sessionIdRef = useRef<string>('')
  const viewedRef = useRef<string>('')
  const sseClientRef = useRef<ChatStreamHandle | null>(null)
  /**
   * 已经收过尾的会话（按 session_id）。
   *
   * 这里曾经是一个全局布尔：切到别的会话再切回来，第二段的帧就被当成"尾巴"扔掉，
   * 于是正文不再长、`DONE` 也不收尾 —— 屏幕永远停在"运行中"。
   * 收尾是**每一条会话各自**的事，切走再切回不该把在跑的那条判成已结束。
   */
  const completedRef = useRef<Set<string>>(new Set())
  const activeTurnRef = useRef<number | null>(null)
  const requestIdRef = useRef(0)   // 递增序号：旧连接的延迟事件按序号丢弃
  /** 每发一轮 +1。用来认出"迟到的一轮复核"：见 `hydrate` 里那道闸。
   *  与 `requestIdRef` 不同轴：那个管的是"哪条连接的帧还在飞"，这个管的是"该不该写"。 */
  const streamGenRef = useRef(0)

  /** 按会话分开装的实时投影（键 = 那一帧的 `session_id`）。
   *
   *  为什么必须分开：一条 SSE 连接上现在同时流着**父与若干子**两套补丁
   *  （子的出流借父那条队列走，见后端 `AgentRunContext(relay_queue=…)`），
   *  而轮号是每条会话各自从 1 开始计的 —— 并到一起就是"子的第 3 轮长在父的第 3 轮上"。
   *  归属按**帧**判（后端每帧都盖着发它的那次运行的 session_id），不按连接判：
   *  连接只说得上"谁开的"，说不上"这条补丁是谁的过程"。
   *
   *  装的都是同一个 `TranscriptState`、同一个 `applyPatch` —— 子没有第二套形状。
   */
  const [others, setOthers] = useState<Record<string, TranscriptState>>({})
  /** `others` 的同步镜像：`open()` 要**当场**读它决定"切回实时那份还是重读盘"，
   *  而 state 在同一帧里读不到刚写进去的值。只经 `replaceOthers` / `putOther` 两处写。 */
  const othersRef = useRef<Record<string, TranscriptState>>({})
  const replaceOthers = useCallback((next: Record<string, TranscriptState>) => {
    othersRef.current = next
    setOthers(next)
  }, [])

  /** 每一格桶"是怎么来的"：实时流写进来 / 历史拉回来 / 拉失败 / 还没去过。
   *  它与 `others` 必须同时变，所以只有 `putOther` 一个写入口。 */
  const [childFetch, setChildFetch] = useState<Record<string, ChildLoadState>>({})
  const inFlightRef = useRef<Set<string>>(new Set())

  /** 往某一条子运行那一格写投影。唯一入口：桶与"这一格里已经有东西了"这个事实
   *  得分开写吗？不能 —— 分开就有一处会漏，漏的后果是界面把"实时流正在写的那条"
   *  当成"还没读过的历史"，于是每一帧都去重发一次 GET。 */
  const putOther = useCallback(
    (sessionId: string, make: (prev: TranscriptState) => TranscriptState) => {
      const prev = othersRef.current
      replaceOthers({ ...prev, [sessionId]: make(prev[sessionId] ?? emptyTranscript()) })
      setChildFetch(prevState => markFilled(prevState, sessionId))
    },
    [replaceOthers],
  )

  const setActive = useCallback((turn: number | null) => {
    activeTurnRef.current = turn
    setActiveTurn(turn)
  }, [])

  /** 用事后的全量投影复核实时状态：同一份纯函数的另一次调用，不是第二套解释。
   *  还兼作"回看历史时把子运行的过程捞回来"那条路（见 `loadChild`）——
   *  同一个出口，因为要验的从来就是同一件事：盘上那份流折出来长什么样。
   *
   *  失败要重试：这是"实时 → 权威"唯一的收敛点，一次网络抖动就把整轮复核丢掉，
   *  界面看不出任何异常，而实时那一份与盘上的差异就永远留在那儿。
   *  后端 `--reload` 重启有 5~14 秒空窗（监听 socket 在 reloader 父进程手里，端口
   *  照常 LISTEN，但没人 accept），这段时间的请求不是失败得快，而是一路挂到 30 秒超时 ——
   *  所以重试的间隔要能跨过那个窗口：首试之后 2s、6s 各一次，到此为止，不做无限轮询。
   *
   *  迟到的一折不许盖在新一轮上：晚到的那份投影里没有新那一轮的实时内容，
   *  写回去会把正在流的回答清空（盘的权威自有新一轮收尾时的复核去对）。 */
  const hydrate = useCallback(async (sessionId: string): Promise<boolean> => {
    if (!sessionId) return false
    const gen = streamGenRef.current
    for (let attempt = 0; ; attempt++) {
      if (streamGenRef.current !== gen) return false
      try {
        const fold = fromTranscriptResponse(await getTranscript(sessionId))
        if (streamGenRef.current !== gen) return false
        // 复核的是**它自己**那一条，写回去也得写回它那一格：
        // 屏幕上可能正看着别的会话（借道之后两套过程同时在场）
        if (sessionId === viewedRef.current) setTranscript(fold)
        else putOther(sessionId, () => fold)
        return true
      } catch (e) {
        const wait = HYDRATE_RETRY_MS[attempt]
        if (wait === undefined) {
          console.error('[SSE] ❌ 投影复核失败（保留实时状态，重试也用尽了）:', e)
          return false
        }
        console.warn(`[SSE] 投影复核失败，${wait}ms 后再试:`, e)
        await new Promise((r) => setTimeout(r, wait))
      }
    }
  }, [putOther])

  const endOfStream = useCallback((streamSid: string) => {
    if (streamSid) completedRef.current.add(streamSid)
    setIsStreaming(false)
    if (streamSid !== viewedRef.current) {
      // 收尾的这条会话不在屏幕上（父跑完了，而作者正看着子；或作者切去了别的会话）：
      // 别拿那条会话的权威去覆盖现在这份。但要把它自己那一格**按盘收口** ——
      // 否则切回去时看到的还是逐字预览，缺了收尾那条定稿消息。
      if (streamSid) void hydrate(streamSid)
      return
    }
    if (activeTurnRef.current !== null) {
      setTranscript(prev => clearLive(prev, activeTurnRef.current as number))
    }
    if (streamSid) void hydrate(streamSid)
  }, [hydrate])

  const runActions = useCallback((actions: ContentEvent['actions']) => {
    for (const action of actions || []) {
      if (action.type === 'chapter_saved' && action.chapter_id) {
        // 这一章的正文**已经被 AI 写进磁盘了**。过去这里只刷章节列表，而列表那一路
        // 明写"正文一律保留本地那一份" —— 两句合起来的净效果就是屏幕永远落后于磁盘：
        // AI 一轮里改写同一章 12 次，作者看到的还是第 0 版，他一按保存就把 AI 那一版
        // 整章盖回去，全过程零提示。现在正文这一面交给 noteExternalChapterSave：
        // 干净就直接重读追平，脏就绝不覆盖屏幕、改为在编辑器顶部拦一条横幅问作者。
        console.log('[SSE] 📡 章节已落盘，追平或拦下:', action.chapter_id)
        import('@/stores/novel.store').then(({ useNovelStore }) => {
          const store = useNovelStore.getState()
          store.refreshChapterList()
          return store.noteExternalChapterSave(action.chapter_id)
        }).catch((err) => {
          console.error('[SSE] ❌ 追平磁盘上的章节失败:', err)
        })
        // 同一笔改动还登记了一条未处置账目（AI 是当场落盘、同时记账），
        // 所以正文与账本这两面都得刷 —— 少刷一面，就会出现"正文已经变了而顶栏
        // 还摆着上一轮那 N 处"这种对不上号的计数器。
        import('@/stores/proposal.store').then(({ useProposalStore }) => {
          void useProposalStore.getState().refresh()
        }).catch((err) => {
          console.error('[SSE] ❌ 刷新未处置改动失败:', err)
        })
      } else if (action.type === 'proposal_pending' && action.chapter_id) {
        // 这一章**新增了一条未处置的改动**。⚠️ 事件名沿用旧语义的 `proposal_pending`，
        // 含义已经不是"改动扣在门外等你点头"，而是"改动已经生效、你还没逐处收下或退回"。
        // 过去这条分支明确不刷章节列表，理由写的是"磁盘没动" —— 那句话现在不成立：
        // AI 是当场落盘之后再记账的。不刷仍然是对的，但理由换了一个：正文那一面归上面
        // 那条 `chapter_saved` 管。两条各说各的，合在一起推就多出一种
        // "前端只接其中一半"的坏状态。这里只刷账本与正文里的那些高亮。
        console.log('[SSE] 📝 新增未处置改动:', action.chapter_id)
        import('@/stores/proposal.store').then(({ useProposalStore }) => {
          void useProposalStore.getState().refresh()
        }).catch((err) => {
          console.error('[SSE] ❌ 刷新未处置改动失败:', err)
        })
      }
    }
  }, [])

  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    // 新会话的号是后端发的：第一条带号的帧到了，这条流归属哪条会话才算确定。
    // 必须先改归属再算 `inView` —— 反过来的话第一帧会被当成"别人的会话"扔进桶里，
    // 屏幕上那一格就永远少开头几帧。
    if (!sessionIdRef.current && event.session_id) {
      sessionIdRef.current = event.session_id
      viewedRef.current = event.session_id
      options.onSessionAdopted?.(event.session_id)
    }
    // 归属按**帧**判，不按连接判：一条连接上现在流着父与若干子两套补丁
    const sid = event.session_id || sessionIdRef.current
    const inView = sid === viewedRef.current

    switch (event.type) {
      case EventType.PROCESS: {
        const patch = (event as ProcessEvent).patch
        if (!patch) return
        if (!inView) {
          putOther(sid, prev => applyPatch(prev, patch))
          return
        }
        if (patch.turn !== null && patch.turn !== undefined) setActive(patch.turn)
        setTranscript(prev => applyPatch(prev, patch))
        return
      }

      case EventType.CONTENT:
      case EventType.THOUGHT: {
        // ⛔ 收尾之后不再收预览：尾巴上的帧不该把已经定稿的那格改活。
        // 判据按**这条会话自己**有没有收过尾 —— 切走再切回的那条还在跑，
        // 它没写过 `DONE`，就不该被别的会话的收尾连坐。
        if (completedRef.current.has(sid)) return
        const ev = event as ContentEvent | ThoughtEvent
        // 副作用先看：章节列表与未处置账本是**磁盘**的派生视图，跟"屏幕上在看哪条会话"无关
        if (ev.type === EventType.CONTENT) runActions((ev as ContentEvent).actions)
        if (!ev.content) return
        if (ev.turn === null || ev.turn === undefined) {
          // 坐标由事件流盖章；缺了就是后端有问题。这里**不猜**它属于哪一轮 ——
          // 猜一次就长回 P3（无轮的话术被排到整条链最前）。
          console.warn('[SSE] ⚠️ 预览帧没有轮次坐标，已丢弃:', ev.content.slice(0, 40))
          return
        }
        const turn = ev.turn
        const kind = ev.type === EventType.CONTENT ? 'content' : 'thought'
        if (!inView) {
          putOther(sid, prev => appendLive(prev, turn, ev.step, kind, ev.content))
          return
        }
        setActive(turn)
        setTranscript(prev => appendLive(prev, turn, ev.step, kind, ev.content))
        return
      }

      case EventType.DONE: {
        if (completedRef.current.has(sid)) return
        endOfStream(sid)
        // 回合收尾无条件重拉一次章节列表。
        // 列表是磁盘的派生视图，而"通知前端重拉"是一串按工具名点名的白名单 ——
        // 漏一个（create_chapter 就漏过）作者就得重开作品才看见新章。
        // 逐条通知仍保留（长任务中途就该看见），但正确性不该依赖"每个写盘工具都记得推"。
        import('@/stores/novel.store').then(({ useNovelStore }) => {
          useNovelStore.getState().refreshChapterList()
        }).catch(err => {
          console.error('[SSE] ❌ 回合结束刷新章节列表失败:', err)
        })
        options.onStreamEnd?.()
        return
      }
    }
  }, [endOfStream, options, putOther, runActions, setActive])

  /**
   * 发出这一轮。
   *
   * 这里曾带第三个参数（对话框上那枚"顺带把本章改动一次放行"的勾选框）。那枚开关整个拆了：
   * 后端 `sse_event_generator` 已经没有这个形参，请求体里带着它也会被丢掉 —— 继续留着这条
   * 通路，就是让界面对作者承诺一个不存在的行为（勾一下并不能让改动落地，改动早就当场落了盘）。
   */
  const send = useCallback(
    async (message: string, context?: Record<string, any>) => {
      try {
        setError(null)
        const sid = (context?.session_id as string) || ''
        // 同一条会话再发一轮：它又要开始流了，之前那次收尾不许再拦预览帧
        if (sid) completedRef.current.delete(sid)
        setIsStreaming(true)
        sessionIdRef.current = sid
        viewedRef.current = sid        // 发出去的那一轮就是正在看的这条
        setActive(null)
        // 新一轮：上一轮那些子的桶已经没有意义了。`childFetch` 说的是"那一格里有没有东西"，
        // 桶清空而不清空它，下一轮点开委派格就会被报成"它没留下过程"（其实是没去拉）。
        inFlightRef.current.clear()
        setChildFetch({})
        replaceOthers({})

        const currentRequestId = ++requestIdRef.current
        streamGenRef.current += 1
        // 这一轮有没有真的开始流：判据用它区分"没送出去"与"送到之后断了"
        let gotFirstFrame = false
        const client = connectToChatSSE(
          message,
          { ...context, session_id: sid },
          {
            onEvent: (event) => {
              // 丢弃旧连接的延迟事件（序号不匹配说明有新请求取代了当前连接）
              if (requestIdRef.current !== currentRequestId) {
                console.log('[SSE] 🗑️ 丢弃旧连接的事件, expected requestId:', currentRequestId)
                return
              }
              gotFirstFrame = true
              handleSSEEvent(event)
            },
            onError: (err) => {
              console.error('[SSE] Connection error:', err)
              setError(err)
              setIsStreaming(false)
              // 一帧都没收到 = 这轮在后端根本没开始处理（连接被拒、499、挂在重启空窗里
              // 直到超时）。那句话只存在于作者手里，退回去别让它悄悄消失（判据在
              // `lib/unsentInput.ts`：收到过帧的属于断流，不许退回，否则会诱导重发一遍）。
              if (isUnsentFailure(gotFirstFrame)) {
                options.onUnsent?.(message)
              } else {
                // 断流那一半（第 6 格）：作者需要一句与"没送出去"**不同**的话，
                // 还需要屏幕上那一轮拿到终态。硬中断不写 `assistant/message` 也不写 `turn/end`，
                // 闭合发生在"下一次有人打开这条会话的事件流"时（后端补 interrupted）。
                // 所以这里主动去打开它一次：不这么做，那一轮就一直挂着转圈、
                // 没有终态徽章、也没有「查看改动 / 撤回」那张卡——而那才是"稿子还在不在"的答案。
                options.onStreamBreak?.()
                // 只有**这一轮**还轮到在场时才折：作者要是已经发了下一句，
                // 那次延迟读会把上一轮盘上的样子盖在新那一轮的实时流上（同一个会话、同一个号）。
                const brokenGen = streamGenRef.current
                setTimeout(() => {
                  if (streamGenRef.current === brokenGen) void hydrate(sid || sessionIdRef.current)
                }, STREAM_BREAK_HYDRATE_DELAY_MS)
              }
              options.onError?.(err)
            },
          }
        )

        sseClientRef.current = client
        client.connect()
      } catch (e) {
        const err = e as Error
        setError(err)
        setIsStreaming(false)
        options.onError?.(err)
      }
    },
    [handleSSEEvent, hydrate, options, setActive]
  )

  /** 断开前端连接；后端由调用方的 cancelSession 通知，之后用投影复核拿回权威状态 */
  const cancel = useCallback(async () => {
    if (sseClientRef.current) {
      try {
        sseClientRef.current.disconnect()
      } catch (e) {
        console.error('[SSE] Failed to disconnect:', e)
      }
      sseClientRef.current = null
    }
    setIsStreaming(false)
    // 后端写下 turn/end(interrupted) 需要一点时间：稍等一下再读那份权威
    await new Promise((r) => setTimeout(r, 400))
    // 复核**这条连接真正在跑的那条会话** —— 作者可能已经切到别的会话在看历史，
    // 取消按钮针对的仍然是被停掉的那一轮，不能让它的格子停在逐字预览上。
    void hydrate(sessionIdRef.current || viewedRef.current)
  }, [hydrate])

  /**
   * 换会话：只换"在看谁"，不碰"哪条流在跑"。
   *
   * 这里曾经无条件 `completedRef = true` 并删掉这个会话的实时桶 —— 于是"切走再切回"
   * 会把还在跑的那条判成已收尾：正文不再增长、`DONE` 被丢掉、界面永远停在运行中。
   * 现在优先把**桶里那份实时投影**接回屏幕；桶只在该会话收尾后才由 `hydrate` 按盘收口。
   */
  const open = useCallback(async (sessionId: string) => {
    viewedRef.current = sessionId
    setActive(null)
    // 桶被搬空的那一刻，"那一格已经读过了"的判断必须跟着清 —— 两条分支都要清。
    // 只在"没桶"那一支清，接回实时桶那一条就漏了：桶里的内容搬到屏幕上之后
    // `others[sessionId]` 已经没了，而 `childFetch` 还留着 `ready`，
    // 于是回到父那一格展开它时读到一个空桶 + ready —— 那是"它没留下过程"的口气，
    // 而真相是"我没去看"（判据见 `lib/childFetch.ts` 那句注释）。
    setChildFetch(prev => forgetChild(prev, sessionId))
    const live = othersRef.current[sessionId]
    if (live) {
      // 同一个会话不能既有"屏幕上这份"又有"桶里那份"两份局部真相：搬过来，桶删掉
      const next = { ...othersRef.current }
      delete next[sessionId]
      replaceOthers(next)
      setTranscript(live)
      return
    }
    if (!sessionId) {
      setTranscript(emptyTranscript())
      return
    }
    try {
      const fold = fromTranscriptResponse(await getTranscript(sessionId))
      // 这一段等待期间作者可能已经又切走了：迟到的那份投影不许盖在新看的那条上
      if (viewedRef.current !== sessionId) return
      setTranscript(fold)
    } catch (e) {
      if (viewedRef.current !== sessionId) return
      console.error('[SSE] 加载会话投影失败:', e)
      setTranscript(emptyTranscript())
    }
  }, [replaceOthers, setActive])

  const reset = useCallback(() => {
    if (sseClientRef.current) {
      try {
        sseClientRef.current.disconnect()
      } catch {
        /* 已经断了 */
      }
      sseClientRef.current = null
    }
    // 作废在途的复核：清空之后再把那份迟到的投影写回来，等于"新对话"里冒出旧会话的格子
    streamGenRef.current += 1
    sessionIdRef.current = ''
    viewedRef.current = ''
    setActive(null)
    setTranscript(emptyTranscript())
    inFlightRef.current.clear()
    setChildFetch({})
    replaceOthers({})
    completedRef.current.clear()
    setError(null)
  }, [replaceOthers, setActive])

  /**
   * 一条会话被删掉之后，把它在内存里的痕迹一起清掉。
   *
   * 不这么做的话：`completed` 那集合会一直留着这个号；若它刚好在 `others` 里有一格
   * 实时投影，下次误切到它会先看见一份"已经不存在的会话"的内容。
   */
  const forgetSession = useCallback((sessionId: string) => {
    if (!sessionId) return
    completedRef.current.delete(sessionId)
    if (sessionId in othersRef.current) {
      const next = { ...othersRef.current }
      delete next[sessionId]
      replaceOthers(next)
    }
    setChildFetch(prev => forgetChild(prev, sessionId))
  }, [replaceOthers])

  const turns: TurnView[] = listTurns(transcript)

  /** 那条子运行到今天为止的过程，以及前端对它的了解程度。
   *
   *  两个来源，同一个桶：实时那一路是它的补丁借父这条流出流（按帧的 session_id 归属），
   *  回看那一路是展开时按指针去 `/transcript` 捞（`loadChild`）。
   *  没有桶就是 `idle` —— 调用方据此说"还没看过"，而不是"它什么也没干"。 */
  const childView = useCallback(
    (sessionId: string): ChildView => ({
      turns: others[sessionId] ? listTurns(others[sessionId]) : [],
      state: childFetch[sessionId] ?? 'idle',
    }),
    [childFetch, others],
  )

  /** 幂等：一只委派格展开两次不会发两次请求，正在实时流的子也不会被历史读覆盖。
   *  唯独 `failed` 可以再来一次 —— 界面上那个「再读一次」按的就是这条。
   *  判据不在这里写（`lib/childFetch.ts`），这里只做 React 那层：在途集合 + 发请求。 */
  const loadChild = useCallback((sessionId: string) => {
    const { states, read } = requestChild(childFetch, sessionId, inFlightRef.current)
    if (!read) return
    setChildFetch(states)
    inFlightRef.current.add(sessionId)
    void hydrate(sessionId).then(ok => {
      if (!ok) setChildFetch(prev => markFailed(prev, sessionId))
    }).finally(() => {
      inFlightRef.current.delete(sessionId)
    })
  }, [childFetch, hydrate])

  return {
    turns,
    transcript,
    diagnostics: transcript.diagnostics,
    // 没有任何一轮接住的话（后端一等字段，不是诊断）：界面上要能原地把它放回输入框
    unclaimed: transcript.unclaimed,
    childView,
    loadChild,
    activeTurn,
    // "正在跑"必须是**屏幕上这条**在跑：这一条连接只拥有一个运行（发它出去的那个会话），
    // 停在别的会话上时，发送框与停止按钮针对的不该是它。
    // 委派那一格里子的进度不看这个标志 —— 它看子那些格子的 `state`，那是数据。
    isStreaming: isStreaming && viewedRef.current === sessionIdRef.current,
    /** 这条连接正在跑哪条会话（没在跑就是空串）。切换会话后仍能据此说清"谁在跑"。 */
    runningSessionId: isStreaming ? sessionIdRef.current : '',
    error,
    send,
    cancel,
    open,
    reset,
    hydrate,
    forgetSession,
  }
}
