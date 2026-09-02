/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL: string
  readonly VITE_WS_URL: string
  readonly VITE_APP_NAME: string
  readonly VITE_APP_VERSION: string
  readonly VITE_DEV_MODE: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

// Electron API 类型声明
interface ElectronFileAPI {
  create: (opts: { filename: string; content: string; needConfirm?: boolean }) => Promise<any>
  read: (opts: { filePath: string }) => Promise<any>
  update: (opts: { filePath: string; content: string }) => Promise<any>
  list: () => Promise<any>
}

interface ElectronAPI {
  file: ElectronFileAPI
  platform: string
  versions: {
    node: string
    chrome: string
    electron: string
  }
  openDirectory: (defaultPath?: string) => Promise<{
    canceled: boolean
    filePaths: string[]
    error?: string
  }>
}

declare global {
  interface Window {
    electronAPI: ElectronAPI
  }
}

export { }

