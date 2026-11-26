/**
 * Electron 预加载脚本暴露到 `window` 的那座桥 —— **全仓唯一一份声明**。
 *
 * 形状以 `electron/preload.js` 的 `exposeInMainWorld` 为准（这里是它的镜像，
 * 不是"前端想希望有什么"）。曾有四份各说各话：`window.d.ts` 少了 auth/openExternal、
 * `vite-env.d.ts` 只声明了 platform/versions/openDirectory、`types/electron.d.ts`
 * 第三份、`utils/tokenSecureStore.ts` 里又内联一个 `ElectronBridge`。
 * 因为 tsconfig 开着 `skipLibCheck`，两份 `interface Window` 里的同名不同型属性
 * 并不会报错 —— 也就是说这几份声明从来没被真正对过账。
 *
 * 消费方一律 `window.electronAPI?.xxx`（非 Electron 环境下整个对象不存在），不再 `(window as any)`。
 */

import type { UpdaterState } from '@/lib/updater'
import type { StorageCleanAnswer, StorageStats } from '@/lib/storage'

export interface ElectronBridge {
  ping: () => Promise<string>
  getAppPath: () => Promise<string>
  openEditor: (workId: string, workTitle: string) => Promise<unknown>
  openWorkWindow: (workId: string, workTitle: string) => Promise<unknown>
  setWindowWork: (workId: string, workTitle: string) => Promise<unknown>
  /**
   * 打开大纲画布窗口（一书一画布窗：已开则调到前台）。
   * 它**不认领**作品归属 —— 画布窗口不进 `editorWindows` 那张表（理由见 main.js 那条 handler）。
   * `templateId` 有值时那扇窗开在模板预览。
   */
  openOutlineCanvasWindow: (
    workId: string,
    workTitle: string,
    templateId?: string | null
  ) => Promise<unknown>
  /**
   * 画布窗已经开着时，主进程把「要看哪个模板」推给那一扇窗（`null` = 退出预览）。
   * 返回取消订阅的函数。
   */
  onCanvasShowTemplate?: (callback: (payload: { templateId: string | null }) => void) => () => void
  /** defaultPath：作品库根目录，保证框里看到的就是库里有的 */
  openDirectory: (defaultPath?: string) => Promise<{
    canceled: boolean
    filePaths?: string[]
    error?: string
  }>
  /** 打开系统浏览器（设备授权登录） */
  openExternal: (url: string) => Promise<unknown>
  /** 标题栏更新入口：状态由主进程产出，界面只渲染（见 `hooks/useUpdater.ts`） */
  updater: {
    getState: () => Promise<UpdaterState>
    check: () => Promise<UpdaterState>
    install: () => Promise<UpdaterState>
    /** 返回取消订阅的函数 */
    onState: (callback: (state: UpdaterState) => void) => () => void
  }
  /** 本机缓存：只含可再生成的那一类（HTTP 缓存 / 更新包），不含作品与日志 */
  storage: {
    stats: () => Promise<StorageStats>
    clean: () => Promise<StorageCleanAnswer>
  }
  /**
   * 弹出应用菜单（自绘标题栏的「菜单」按钮用；Windows/Linux 才有这个按钮）。
   * macOS 的菜单是屏幕顶端那条全局菜单栏，不需要它。
   */
  popupMenu: () => Promise<{ success: boolean }>
  platform: string
  versions: { node: string; chrome: string; electron: string }
  /** refresh token 由主进程 safeStorage 加密存取，渲染进程拿不到明文 */
  auth: {
    saveRefreshToken: (token: string | null) => Promise<{ success: boolean; error?: string }>
    getRefreshToken: () => Promise<{
      success: boolean
      token: string | null
      /** 读不出来的原因（`success: false` 时才有）：`unreadable` / `undecryptable`。 */
      reason?: 'unreadable' | 'undecryptable'
      error?: string
    }>
    clearRefreshToken: () => Promise<{ success: boolean; error?: string }>
    /**
     * 刷新会话：**跨窗口 single-flight + 临期才轮换**都由主进程管。
     * 成功时给 access token（可能来自缓存），失败时 `reason` 说得出是哪一种。
     */
    refreshSession: (force?: boolean) => Promise<{
      ok: boolean
      accessToken?: string
      user?: {
        id: string | number
        name?: string
        email?: string
        /** 账号是否已绑定微信（由后端认证响应带出） */
        wechat_bound?: boolean
      } | null
      cached?: boolean
      reason?: 'missing' | 'unreadable' | 'undecryptable' | 'rejected' | 'network' | 'malformed' | 'cancelled'
      status?: number
      message?: string
    }>
  }
}

declare global {
  interface Window {
    /** 只在 Electron 渲染进程里有；浏览器 dev 下为 undefined */
    electronAPI?: ElectronBridge
    /**
     * 开发期布局探针（仅 DEV 下由 main.tsx 挂载）：
     * 编辑区滚不动时在 Console 执行一次，直接给出判定结论。见 utils/layoutDiag.ts
     */
    layoutDiag?: () => void
  }
}
