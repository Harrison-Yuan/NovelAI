declare global {
  interface Window {
    electronAPI: {
      ping: () => Promise<string>
      getAppPath: () => Promise<string>
      openEditor: (workId: string, workTitle: string) => Promise<any>
      openWorkWindow: (workId: string, workTitle: string) => Promise<any>
      setWindowWork: (workId: string, workTitle: string) => Promise<any>
      openDirectory: () => Promise<{ canceled: boolean; filePaths: string[] }>
      platform: string
      versions: {
        node: string
        chrome: string
        electron: string
      }
      file: {
        create: (options: any) => Promise<any>
        read: (options: any) => Promise<any>
        update: (options: any) => Promise<any>
        delete: (options: any) => Promise<any>
        list: (options: any) => Promise<any>
      }
    }
    electron: {
      openDirectory: () => Promise<{ canceled: boolean; filePaths: string[] }>
    }
  }
}

export {}
