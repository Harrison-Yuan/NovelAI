const { contextBridge, ipcRenderer } = require('electron')

// 暴露安全的 API 给渲染进程
contextBridge.exposeInMainWorld('electronAPI', {
  // 测试通信
  ping: () => ipcRenderer.invoke('ping'),
  
  // 获取应用路径
  getAppPath: () => ipcRenderer.invoke('get-app-path'),
  
  // 打开编辑器窗口
  openEditor: (workId, workTitle) => ipcRenderer.invoke('open-editor', { workId, workTitle }),
  
  // 🔥 打开作品窗口（一作品一窗口：已存在则聚焦，否则新建）
  openWorkWindow: (workId, workTitle) => ipcRenderer.invoke('open-work-window', { workId, workTitle }),
  
  // 🔥 通知主进程当前窗口展示的作品（维护 作品→窗口 映射）
  setWindowWork: (workId, workTitle) => ipcRenderer.invoke('window:set-work', { workId, workTitle }),
  
  // 打开文件夹选择对话框（defaultPath：作品库根目录，保证框里看到的就是库里有的）
  openDirectory: (defaultPath) => ipcRenderer.invoke('dialog:openDirectory', defaultPath),
  
  // 平台信息
  platform: process.platform,
  
  // 版本信息
  versions: {
    node: process.versions.node,
    chrome: process.versions.chrome,
    electron: process.versions.electron,
  },
  
  // ==================== 文件系统操作 ====================
  file: {
    // 创建文件
    create: (options) => ipcRenderer.invoke('file:create', options),
    
    // 读取文件
    read: (options) => ipcRenderer.invoke('file:read', options),
    
    // 更新文件
    update: (options) => ipcRenderer.invoke('file:update', options),
    
    // 删除文件
    delete: (options) => ipcRenderer.invoke('file:delete', options),
    
    // 列出目录
    list: (options) => ipcRenderer.invoke('file:list', options),
  },
  
  // ==================== 认证令牌安全存储（主进程 safeStorage 加密）====================
  auth: {
    saveRefreshToken: (token) => ipcRenderer.invoke('auth:saveRefreshToken', token),
    getRefreshToken: () => ipcRenderer.invoke('auth:getRefreshToken'),
    clearRefreshToken: () => ipcRenderer.invoke('auth:clearRefreshToken'),
  },
  
  // 打开系统浏览器（设备授权登录）
  openExternal: (url) => ipcRenderer.invoke('shell:openExternal', url),
})

