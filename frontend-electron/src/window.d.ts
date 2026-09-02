declare global {
  interface Window {
    electronAPI: {
      ping: () => Promise<string>
      getAppPath: () => Promise<string>
      openEditor: (workId: string, workTitle: string) => Promise<any>
      openWorkWindow: (workId: string, workTitle: string) => Promise<any>
      setWindowWork: (workId: string, workTitle: string) => Promise<any>
      openDirectory: (defaultPath?: string) => Promise<{ canceled: boolean; filePaths: string[] }>
      platform: string
      versions: {
        node: string
        chrome: string
        electron: string
      }
    }
    electron: {
      openDirectory: (defaultPath?: string) => Promise<{ canceled: boolean; filePaths: string[] }>
    }
    /**
     * 开发期布局探针（仅 DEV 下由 main.tsx 挂载）：
     * 编辑区滚不动时在 Console 执行一次，直接给出判定结论。见 utils/layoutDiag.ts
     */
    layoutDiag?: () => void
  }
}

export {}
