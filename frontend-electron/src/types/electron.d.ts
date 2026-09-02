// Electron API 类型定义

export interface ElectronAPI {
  ping: () => Promise<string>
  getAppPath: () => Promise<string>
  openEditor: (workId: string, workTitle: string) => Promise<{
    success: boolean
    message?: string
    error?: string
  }>
  openWorkWindow: (workId: string, workTitle: string) => Promise<{
    success: boolean
    focused?: boolean
    error?: string
  }>
  setWindowWork: (workId: string, workTitle: string) => Promise<{
    success: boolean
    error?: string
  }>
  openDirectory: (defaultPath?: string) => Promise<{
    canceled: boolean
    filePaths: string[]
    error?: string
  }>
  platform: string
  versions: {
    node: string
    chrome: string
    electron: string
  }
}

declare global {
  interface Window {
    electronAPI: ElectronAPI
  }
}

export {}

