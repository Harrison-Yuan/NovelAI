/**
 * 标题栏更新入口的状态订阅。主进程推一帧、这里记一帧，点下去按 `action` 走。
 *
 * 三条刻意的形状：
 * ① 没有 `window.electronAPI.updater`（浏览器 dev / 旧 preload）就什么都不渲染——
 *    更新按钮在这种环境下点不动才是对的，画出来再报错是给自己找 bug。
 * ② 打开时先 `getState()` 拉一次全量：主进程广播只覆盖"之后发生的事"，
 *    而窗口可能是在某次检查之后才建起来的。
 * ③ `act` 只照 `action` 分派，不按 `status` 猜：状态的语义只有 updater.js 那一处。
 */
import { useCallback, useEffect, useState } from 'react'

import type { UpdaterState } from '@/lib/updater'

export function useUpdater() {
  const [state, setState] = useState<UpdaterState | null>(null)

  useEffect(() => {
    const bridge = window.electronAPI?.updater
    if (!bridge) return
    let alive = true
    void bridge
      .getState()
      .then((next) => {
        if (alive) setState(next)
      })
      .catch(() => {
        // 拿不到状态就不显示徽标；这不影响写作，也不该弹错
      })
    const off = bridge.onState((next) => setState(next))
    return () => {
      alive = false
      off?.()
    }
  }, [])

  const act = useCallback(() => {
    const bridge = window.electronAPI?.updater
    if (!bridge || !state) return
    if (state.action === 'install') {
      void bridge.install()
      return
    }
    if (state.action === 'download') {
      if (state.downloadUrl) void window.electronAPI?.openExternal(state.downloadUrl)
      return
    }
    if (state.action === 'check') void bridge.check()
  }, [state])

  return { state, act, available: Boolean(window.electronAPI?.updater) }
}
