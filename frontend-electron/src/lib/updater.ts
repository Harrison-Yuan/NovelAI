/**
 * 更新入口的**展示形状**（纯函数）：主进程给状态，这里只决定"长什么样、点下去能不能点"。
 *
 * 为什么不把这些判断写进组件：它们会被三条路同时读到（标题栏按钮、将来的"关于"页、
 * 单测）。放在组件里，第二处消费者就会抄一份 `switch`，而两个地方对"已是最新"的
 * 措辞迟早不一致——这与 `model_verification` 那条"句子只写一处"是同一条律。
 *
 * 状态的产地仍然是 `electron/updater.js`：这里不判断"有没有新版"，只翻译。
 */

export type UpdaterStatus =
  | 'idle'
  | 'checking'
  | 'available'
  | 'downloading'
  | 'downloaded'
  | 'up-to-date'
  | 'error'
  | 'unsupported'

/** 点下去该做什么。`download` = 打开官网下载页（自动更新这条路走不通时）。 */
export type UpdaterAction = 'check' | 'install' | 'download' | 'none'

export interface UpdaterState {
  status: UpdaterStatus
  /** 新版本号；没有新版时是空串 */
  version: string
  /** 下载进度（0–100），只在 `downloading` 时有意义 */
  percent: number
  /** 出错或"不能自动更新"时给人看的一句话；其余状态是空串 */
  message: string
  action: UpdaterAction
  /** 当前版本（`app.getVersion()`） */
  currentVersion: string
  /** 手动更新走不通时去哪个页面（产地是 package.json 的 homepage） */
  downloadUrl: string
}

export type UpdaterIcon = 'cloud' | 'spinner' | 'upgrade' | 'external' | 'alert'
export type UpdaterTone = 'normal' | 'brand' | 'warning'

export interface UpdaterLook {
  /** 悬停提示与读屏文案：这是作者唯一能看到的"更新现在怎么了" */
  title: string
  icon: UpdaterIcon
  tone: UpdaterTone
  disabled: boolean
}

const IDLE: UpdaterLook = { title: '检查更新', icon: 'cloud', tone: 'normal', disabled: false }

export function updaterLook(state: UpdaterState | null): UpdaterLook {
  if (!state) return { ...IDLE, disabled: true }
  switch (state.status) {
    case 'checking':
      return { title: '正在检查更新…', icon: 'spinner', tone: 'normal', disabled: true }
    case 'downloading':
      return {
        title: `正在下载更新 ${state.percent}%`,
        icon: 'spinner',
        tone: 'brand',
        disabled: true,
      }
    case 'downloaded':
      return {
        title: `新版本 ${state.version} 已就绪，点此重启安装`,
        icon: 'upgrade',
        tone: 'brand',
        disabled: false,
      }
    case 'available':
      return {
        title: `发现新版本 ${state.version}`,
        icon: 'upgrade',
        tone: 'brand',
        disabled: true,
      }
    case 'error':
      return {
        title: state.message || '上次检查更新出错了，点此重试',
        icon: 'alert',
        tone: 'warning',
        disabled: false,
      }
    case 'unsupported':
      // 便携版：能点，点了去下载页；开发态：整格置灰（这里本来就没有可更新的东西）
      return state.action === 'download'
        ? {
            title: state.message || '这个版本不能自动更新，点此去下载新版',
            icon: 'external',
            tone: 'warning',
            disabled: false,
          }
        : { title: '开发模式：更新不可用', icon: 'cloud', tone: 'normal', disabled: true }
    case 'up-to-date':
      return {
        title: `已是最新版本 ${state.currentVersion}`,
        icon: 'cloud',
        tone: 'normal',
        disabled: false,
      }
    default:
      return IDLE
  }
}
