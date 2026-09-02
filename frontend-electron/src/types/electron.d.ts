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
  
  file: {
    create: (options: {
      filename: string
      content: string
      needConfirm?: boolean
    }) => Promise<{
      success: boolean
      filePath?: string
      message?: string
      error?: string
    }>
    
    read: (options: {
      filePath: string
    }) => Promise<{
      success: boolean
      content?: string
      error?: string
    }>
    
    update: (options: {
      filePath: string
      content: string
    }) => Promise<{
      success: boolean
      message?: string
      error?: string
    }>
    
    delete: (options: {
      filePath: string
    }) => Promise<{
      success: boolean
      message?: string
      error?: string
    }>
    
    list: (options?: {
      dirPath?: string
    }) => Promise<{
      success: boolean
      files?: Array<{
        name: string
        isDirectory: boolean
        path: string
      }>
      error?: string
    }>
  }
}

declare global {
  interface Window {
    electronAPI: ElectronAPI
  }
}

export {}

