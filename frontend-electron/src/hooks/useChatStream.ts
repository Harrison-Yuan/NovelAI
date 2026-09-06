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
 * 4. `done` → 收尾，并从 `GET /transcript` 复核一遍。
 *
 * 第 4 条值得说明：投影是事件流的纯函数，所以"读完流再对一次账"是**免费**的正确性 ——
 * 实时那一路只要有任何一格没对上，收尾这一次就把它摆平。
 */

import { useCallback, useRef, useState } from 'react'
import { connectToChatSSE } from '@/api/sse.client'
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
import type { TurnView } from '@/types/transcript.types'

interface UseChatStreamOptions {
  /** 一轮流结束（正常 DONE）之后的回调，用于刷新外围视图 */
  onStreamEnd?: () => void
  onError?: (error: Error) => void
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  const [transcript, setTranscript] = useState<TranscriptState>(emptyTranscript)
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const [activeTurn, setActiveTurn] = useState<number | null>(null)

  const sessionIdRef = useRef<string>('')
  const viewedRef = useRef<string>('')
  const sseClientRef = useRef<any>(null)
  const completedRef = useRef(false)
  const activeTurnRef = useRef<number | null>(null)
  const requestIdRef = useRef(0)   // 递增序号：旧连接的延迟事件按序号丢弃

  /** 这条流上的补丁属于**我正在看的那个会话**吗？
   *
   *  一份视图只装一个会话的投影。跳去看某次委派派出的子运行（或直接切会话）之后，
   *  原来那条流还在跑、还在推帧 —— 把它们并进现在这份投影里，画的就是假话：
   *  别人的第 3 轮会长在我的第 3 轮上。丢掉不影响正确性：事实源仍在被那条流写满，
   *  切回去是重读一次全量折叠（`open`），一格都不会少。
   */
  const patchBelongsToView = useCallback(
    () => viewedRef.current !== '' && viewedRef.current === sessionIdRef.current,
    [],
  )

  const setActive = useCallback((turn: number | null) => {
    activeTurnRef.current = turn
    setActiveTurn(turn)
  }, [])

  /** 用事后的全量投影复核实时状态：同一份纯函数的另一次调用，不是第二套解释 */
  const hydrate = useCallback(async (sessionId: string) => {
    if (!sessionId) return
    try {
      setTranscript(fromTranscriptResponse(await getTranscript(sessionId)))
    } catch (e) {
      // 复核失败不该毁掉已经看见的东西：留着实时那一份，把话喊出来
      console.error('[SSE] ❌ 投影复核失败（保留实时状态）:', e)
    }
  }, [])

  const endOfStream = useCallback(() => {
    completedRef.current = true
    setIsStreaming(false)
    if (!patchBelongsToView()) {
      // 屏幕上已经是另一条会话（例如跳去看某个子运行的全过程）：这条流的收尾
      // 不该动现在这份投影，更不该拿这条流的会话 id 去复核它。
      // （外围刷新在 DONE 分支里，与本判断无关：章节列表是磁盘的派生视图，与在看谁无关。）
      return
    }
    if (activeTurnRef.current !== null) {
      setTranscript(prev => clearLive(prev, activeTurnRef.current as number))
    }
    if (sessionIdRef.current) void hydrate(sessionIdRef.current)
  }, [hydrate, patchBelongsToView])

  const runActions = useCallback((actions: ContentEvent['actions']) => {
    for (const action of actions || []) {
      if (action.type === 'chapter_saved' && action.chapter_id) {
        console.log('[SSE] 📡 章节保存，刷新列表:', action.chapter_id)
        import('@/stores/novel.store').then(({ useNovelStore }) => {
          useNovelStore.getState().refreshChapterList()
        }).catch((err) => {
          console.error('[SSE] ❌ 刷新章节列表失败:', err)
        })
      } else if (action.type === 'proposal_pending' && action.chapter_id) {
        // AI 交来的不是"已改好的正文"而是"等你点同意的提案"：磁盘没动，
        // 所以这里绝不刷章节列表（那只会重读一份没变的正文），只刷审阅面板。
        console.log('[SSE] 📝 待审提案:', action.chapter_id)
        import('@/stores/proposal.store').then(({ useProposalStore }) => {
          void useProposalStore.getState().refresh()
        }).catch((err) => {
          console.error('[SSE] ❌ 刷新待审提案失败:', err)
        })
      }
    }
  }, [])

  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    switch (event.type) {
      case EventType.PROCESS: {
        const patch = (event as ProcessEvent).patch
        if (!patch) return
        if (!patchBelongsToView()) return
        if (patch.turn !== null && patch.turn !== undefined) setActive(patch.turn)
        setTranscript(prev => applyPatch(prev, patch))
        return
      }

      case EventType.CONTENT:
      case EventType.THOUGHT: {
        // ⛔ 收尾之后不再收预览：尾巴上的帧不该把已经定稿的那格改活
        if (completedRef.current) return
        const ev = event as ContentEvent | ThoughtEvent
        // 副作用先看：章节列表与待审面板是**磁盘**的派生视图，跟"屏幕上在看哪条会话"无关
        if (ev.type === EventType.CONTENT) runActions((ev as ContentEvent).actions)
        if (!patchBelongsToView()) return
        if (!ev.content) return
        if (ev.turn === null || ev.turn === undefined) {
          // 坐标由事件流盖章；缺了就是后端有问题。这里**不猜**它属于哪一轮 ——
          // 猜一次就长回 P3（无轮的话术被排到整条链最前）。
          console.warn('[SSE] ⚠️ 预览帧没有轮次坐标，已丢弃:', ev.content.slice(0, 40))
          return
        }
        const turn = ev.turn
        setActive(turn)
        setTranscript(prev => appendLive(
          prev, turn, ev.step,
          ev.type === EventType.CONTENT ? 'content' : 'thought',
          ev.content,
        ))
        return
      }

      case EventType.DONE: {
        if (completedRef.current) return
        endOfStream()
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
  }, [endOfStream, options, patchBelongsToView, runActions, setActive])

  const send = useCallback(async (message: string, context?: Record<string, any>) => {
    try {
      setError(null)
      completedRef.current = false
      setIsStreaming(true)
      const sid = (context?.session_id as string) || ''
      sessionIdRef.current = sid
      viewedRef.current = sid        // 发出去的那一轮就是正在看的这条
      setActive(null)

      const currentRequestId = ++requestIdRef.current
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
            handleSSEEvent(event)
          },
          onError: (err) => {
            console.error('[SSE] Connection error:', err)
            setError(err)
            setIsStreaming(false)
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
  }, [handleSSEEvent, options, setActive])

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
    if (sessionIdRef.current) void hydrate(sessionIdRef.current)
  }, [hydrate])

  /** 换会话：整份状态换成那个会话的投影（同一形状，实时那条流照旧往上并） */
  const open = useCallback(async (sessionId: string) => {
    // 只改"在看谁"，不改"哪条流在跑"：后者属于那个真正在运行的会话，
    // 混在一起就会让父运行的收尾去复核子的投影。
    viewedRef.current = sessionId
    completedRef.current = true
    setActive(null)
    if (!sessionId) {
      setTranscript(emptyTranscript())
      return
    }
    try {
      setTranscript(fromTranscriptResponse(await getTranscript(sessionId)))
    } catch (e) {
      console.error('[SSE] 加载会话投影失败:', e)
      setTranscript(emptyTranscript())
    }
  }, [setActive])

  const reset = useCallback(() => {
    if (sseClientRef.current) {
      try {
        sseClientRef.current.disconnect()
      } catch {
        /* 已经断了 */
      }
      sseClientRef.current = null
    }
    sessionIdRef.current = ''
    viewedRef.current = ''
    setActive(null)
    setTranscript(emptyTranscript())
    setError(null)
  }, [setActive])

  const turns: TurnView[] = listTurns(transcript)
  return {
    turns,
    transcript,
    diagnostics: transcript.diagnostics,
    activeTurn,
    // "正在跑"必须是**屏幕上这条**在跑：切去看子运行之后，父那条流还在推，
    // 但那一轮不在眼前 —— 照原样返回会让界面拿父的轮次号去点亮子的那一格。
    isStreaming: isStreaming && viewedRef.current === sessionIdRef.current,
    error,
    send,
    cancel,
    open,
    reset,
    hydrate,
  }
}
