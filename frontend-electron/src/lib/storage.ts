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
  /**
   * electron-updater 落在缓存目录里的残留。
   * ⚠️ `updateManaged` 为 false 时这一格恒 0 —— 那不是本构建能动的东西，
   * 报一个清不掉的数字就等于当面否认它有可清的东西。
   */
  updateBytes: number
  /** 这份构建管不管更新缓存（dev 跑起来时缓存根与正式安装版同名，所以必须收口） */
  updateManaged: boolean
}

/** 字节 → 人话。0 也说 "0 MB"：屏幕上出现 "0 B" 会让人以为这一格坏了。 */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 MB'
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

/**
 * 标题行右边那个总数。
 *
 * 「读不到」与「0 字节」必须是两句话：主进程扫不到目录时给的是 0，
 * 而界面若照念"0 MB"，作者读到的是"这台机器没攒下东西"，不是"我没问到"。
 * 停在"正在统计…"更糟 —— 那一格会永远转下去，谁也不会去查为什么。
 */
export function cacheTotalLine(stats: StorageStats | null, failed: boolean): string {
  if (stats) return formatBytes(stats.cacheBytes)
  return failed ? '占用读不到' : '正在统计…'
}

/**
 * 「其中更新包」那一行。三档互不相同：还没统计 / 这份构建不管 / 管但没有残留。
 *
 * 收成纯函数是为了让它跑得动 node 侧的化身测试（`.tsx` 在 node 里跑不起来）。
 */
export function updateCacheLine(stats: StorageStats | null, failed: boolean): string {
  if (!stats) return failed ? '更新包占用读不到' : ''
  if (!stats.updateManaged) return '这份是开发模式跑的，正式安装版的更新包不在这里管'
  return stats.updateBytes > 0 ? `其中更新包 ${formatBytes(stats.updateBytes)}` : ''
}

/** `storage:clean` 的答复 = 统计那三格 + 这次释放了多少。 */
export interface StorageCleanAnswer extends StorageStats {
  freedBytes: number
}

/**
 * 点完「清理」那一句。四种情况必须是四句话：
 * ① 真释放了；② 还剩更新包，但那是**正在下载或等着装**的那一份（保护是有意的，
 * 删了它「点此重启安装」就 ENOENT）——这时候说"没有可清理的缓存"是假话；
 * ③ 这份构建本来就不管更新缓存；④ 确实没东西。
 */
export function cleanNotice(answer: StorageCleanAnswer): string {
  if (answer.freedBytes > 0) return `已释放 ${formatBytes(answer.freedBytes)}`
  if (answer.updateManaged && answer.updateBytes > 0) {
    return '更新包没有动：那是正在下载或等着装的那一份'
  }
  if (!answer.updateManaged) return '这份是开发模式跑的，只清了网页缓存'
  return '没有可清理的缓存'
}
