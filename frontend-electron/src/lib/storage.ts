/**
 * 本机缓存的读数与展示（纯函数）。
 *
 * `StorageStats` 是主进程 `storage:stats` 的镜像：只含**可再生成**的那一类
 * （Chromium HTTP 缓存、更新包残留）。作品正文、日志、账号设置不在这份数字里，
 * 清理也碰不到它们——这句话必须由数字的产地保证，不是界面上一句自我声明。
 */

export interface StorageStats {
  /** 合计（浏览器缓存 + 更新包残留） */
  cacheBytes: number
  /** Chromium 的 HTTP 缓存 */
  browserBytes: number
  /** electron-updater 的 pending 残留 */
  updateBytes: number
}

/** 字节 → 人话。0 也说 "0 MB"：屏幕上出现 "0 B" 会让人以为这一格坏了。 */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 MB'
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
