/**
 * 设置弹窗底部的「本机缓存」一格：显示占了多少、一键清理。
 *
 * 这里显示的**只有可再生成的东西**（Chromium HTTP 缓存 + 更新包残留）。作品正文、
 * 日志、账号设置不在 `storage` 那条 IPC 的射程里——清理按钮碰不到它们。
 * 这句话由主进程的实现保证，界面只是把它说出来。
 *
 * 没有 `window.electronAPI.storage`（浏览器 dev / 旧 preload）就整块不渲染：
 * 画一个点了没反应的清理按钮，比不画更糟。
 */
import { useCallback, useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Loader2, Trash2 } from 'lucide-react'

import { apiFailureText } from '@/lib/modelKeySetup'
import {
  cacheTotalLine,
  cleanNotice,
  updateCacheLine,
  type StorageStats,
} from '@/lib/storage'

export function StorageSection() {
  const bridge = window.electronAPI?.storage
  const [stats, setStats] = useState<StorageStats | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [readFailed, setReadFailed] = useState(false)

  const load = useCallback(async () => {
    if (!bridge) return
    try {
      setStats(await bridge.stats())
      setReadFailed(false)
    } catch {
      // 「读不到」与「0 字节」不能共用一句话，也不能停在"正在统计…"让那一格永远转。
      // 不影响清理按钮（它自己会再算一次）。
      setStats(null)
      setReadFailed(true)
    }
  }, [bridge])

  useEffect(() => {
    void load()
  }, [load])

  if (!bridge) return null

  const clean = async () => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const answer = await bridge.clean()
      setStats(answer)
      setReadFailed(false)
      setNotice(cleanNotice(answer))
    } catch (err) {
      setError(apiFailureText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-md border border-line-1 bg-surface-1 px-2.5 py-2 space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] text-ink-secondary">本机缓存</span>
        <span className="text-[12px] text-ink-tertiary">{cacheTotalLine(stats, readFailed)}</span>
      </div>
      <p className="text-[11px] leading-snug text-ink-tertiary">
        网页缓存与更新包残留，删了会自动重建。作品正文、日志和账号设置不在这里，清理不会动它们。
      </p>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-ink-tertiary">{updateCacheLine(stats, readFailed)}</span>
        <Button
          variant="outline"
          size="sm"
          className="h-7 text-[11px]"
          disabled={busy}
          onClick={() => void clean()}
        >
          {busy ? (
            <Loader2 className="mr-1 h-3 w-3 animate-spin" />
          ) : (
            <Trash2 className="mr-1 h-3 w-3" />
          )}
          {busy ? '正在清理…' : '清理'}
        </Button>
      </div>
      {notice && <div className="text-[11px] text-success">{notice}</div>}
      {error && <div className="text-[11px] text-error">{error}</div>}
    </div>
  )
}
