/**
 * 面板里那几格「改了就先落盘」的共用机制（v1.33 的唯一产地）
 *
 * 为什么现在抽出来：伏笔编辑器（`components/foreshadowing/ForeshadowingEditor.tsx`）
 * 从第一天起就带着一套防抖 —— 每个字段各自一个计时器、失焦立刻落、卸载清干净。
 * 矛盾面板要开同一扇门，摆面前有两个选择：把那四十行抄一遍（两个家，改一个忘一个，
 * 而"忘了那个"永远是被抄的那份先烂），或者抽成一处。作者本轮立的规矩是后者：
 * 「尽可能逻辑统一，代码复用，避免和减少后续各模块分别维护的情况」。
 *
 * 语义与伏笔那一版**逐条对齐**，不是重新发明：
 * · 防抖按**字段**分键 —— 作者在描述里连打，不会把名字那一格的待落盘一起带走；
 * · 同一个字段连打只落**最后一次**（队列里那一格永远只有一个值）；
 * · 失焦 / 松手 / 选中就是把这一格立刻交出去，并取消它自己的计时器；
 * · 「保存中… / 已保存」那句提示 2 秒后自己回到 idle；
 * · 卸载时清掉所有还在排的计时器 —— 面板关了还在写盘，作者看不见也停不下来。
 *
 * ⚠️ 已知形状（两个面板共用，所以只在这一处说）：落盘成功之后面板会把选中那条换成新的那份，
 * `source` 一变本地草稿就跟着一变。作者如果正好在响应回来那一刻继续打字，这几下击键可能被
 * 抹掉。伏笔面板一直是这个形状，本轮没有把它改好 —— 要改就改本文件里那句
 * `setDraft(source)`（`source` 一变就跟着换），别在两个组件里各修一遍。
 *
 * ⚠️ 失败**不在这里出声**：`api/client.ts` 的响应拦截器对所有 4xx/5xx 都会
 * `toast.error(后端原文)`。这里再叠一句就是屏幕上两句关于同一次失败的话（v1.29 那条纪律），
 * 而计时器一律作废 —— 状态退回 idle，作者看得见"没落成"。
 */

import { useCallback, useEffect, useRef, useState } from 'react'

/** 一个字段的待落盘窗口（与伏笔那一版同值：改的是同一批手感） */
export const AUTOSAVE_DEBOUNCE_MS = 1500

/** 头部那句提示的三个态 */
export type AutosaveStatus = 'idle' | 'saving' | 'saved'

/** 那句话说在哪儿（两个面板的头部共用一份措辞） */
export function autosaveStatusLabel(status: AutosaveStatus): string {
  if (status === 'saving') return '保存中...'
  if (status === 'saved') return '已保存'
  return ''
}

/**
 * 那句话长什么样（保存中是中性色、已保存是成功色）。
 *
 * 与上面那句一起住在这里：措辞与颜色分家在两个组件里各写一遍，
 * 迟早变成"伏笔说已保存是绿的、矛盾说已保存是灰的" —— 那正是本轮清点的病。
 */
export function autosaveStatusClass(status: AutosaveStatus): string {
  return status === 'saved' ? 'text-xs text-success shrink-0' : 'text-xs text-ink-secondary shrink-0'
}

/** 「已保存」停留多久之后自己退场 */
const SAVED_FLASH_MS = 2000

/**
 * 一个字段的一份补丁。
 *
 * 计算键（`{ [field]: value }`）在 TS 眼里是 `{ [x: string]: ... }`，它认不出这一格
 * 落在 `keyof T` 上 ⇒ 只能双重转换一次。写成函数是为了**只转一次**：两个调用点各写
 * `as unknown as Partial<T>`，下一个改动的人只会看到两处可疑的转换，看不出哪一处该修。
 */
function fieldPatch<T extends object, K extends keyof T>(field: K, value: T[K]): Partial<T> {
  return { [field]: value } as unknown as Partial<T>
}

export interface FieldAutosave<T extends object> {
  /** 界面上那一份读数：作者正在打的字在这里，不在后端回执里 */
  draft: T
  status: AutosaveStatus
  /** 打字：更新本地 + 给这一格排一次防抖 */
  type: <K extends keyof T>(field: K, value: T[K]) => void
  /** 失焦 / 松手 / 选中：这一格立刻落，并取消它自己的防抖 */
  commit: <K extends keyof T>(field: K, value: T[K]) => void
  /** 不走防抖的直接保存（整格换掉的列表型动作：加一条提示、删一条提示） */
  saveNow: (updates: Partial<T>) => Promise<void>
  /** 只改本地读数，不落盘（面板回执带着新的那一格时用） */
  merge: (patch: Partial<T>) => void
}

/**
 * @param source 后端交回的那一条（它一变，本地草稿就跟着一变）
 * @param save 落盘那一下；返回值会被并回本地草稿（「手改即表态」那种由后端翻掉的格子）
 */
export function useFieldAutosave<T extends object>(
  source: T,
  save: (updates: Partial<T>) => Promise<Partial<T> | void>
): FieldAutosave<T> {
  const [draft, setDraft] = useState<T>(source)
  const [status, setStatus] = useState<AutosaveStatus>('idle')

  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})
  const flash = useRef<ReturnType<typeof setTimeout> | null>(null)
  // `save` 每个渲染都是新函数；计时器要调的是**最新那一份**（它闭包里是最新的 source 与回调），
  // 抄在 useRef 里既不让防抖因重渲染而重排，也不让旧闭包把旧的那一份写回盘上。
  const saveRef = useRef(save)
  saveRef.current = save

  useEffect(() => {
    // ⚠️ 文件头那条"已知形状"要改就是改这一句：`source` 一变本地草稿就整份跟着换。
    setDraft(source)
  }, [source])

  useEffect(
    () => () => {
      Object.values(timers.current).forEach((timer) => clearTimeout(timer))
      timers.current = {}
      if (flash.current) clearTimeout(flash.current)
    },
    []
  )

  const flush = useCallback(
    async (updates: Partial<T>) => {
      setStatus('saving')
      try {
        const extra = await saveRef.current(updates)
        if (extra) setDraft((prev) => ({ ...prev, ...extra }))
        setStatus('saved')
        if (flash.current) clearTimeout(flash.current)
        flash.current = setTimeout(() => setStatus('idle'), SAVED_FLASH_MS)
      } catch (error) {
        // 失败不假装"已保存"：拦截器已经把后端原话说出去了，这里只把手势收回来。
        console.error('自动保存失败:', error)
        setStatus('idle')
      }
    },
    []
  )

  const type = useCallback(
    <K extends keyof T>(field: K, value: T[K]) => {
      const key = String(field)
      setDraft((prev) => ({ ...prev, [key]: value }))
      if (timers.current[key]) clearTimeout(timers.current[key])
      timers.current[key] = setTimeout(() => {
        delete timers.current[key]
        void flush(fieldPatch(field, value))
      }, AUTOSAVE_DEBOUNCE_MS)
    },
    [flush]
  )

  const commit = useCallback(
    <K extends keyof T>(field: K, value: T[K]) => {
      const key = String(field)
      if (timers.current[key]) {
        clearTimeout(timers.current[key])
        delete timers.current[key]
      }
      setDraft((prev) => ({ ...prev, [key]: value }))
      void flush(fieldPatch(field, value))
    },
    [flush]
  )

  const merge = useCallback((patch: Partial<T>) => {
    setDraft((prev) => ({ ...prev, ...patch }))
  }, [])

  return { draft, status, type, commit, saveNow: flush, merge }
}
