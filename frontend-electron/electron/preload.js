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

  // 🔥 大纲画布窗口（一书一画布窗：已开则调到前台）。它**不进** 作品→窗口 那张表：
  // 画布不认领作品归属，正文窗口的映射不能被它抢走（理由见 main.js 那条 handler 的注释）。
  openOutlineCanvasWindow: (workId, workTitle) =>
    ipcRenderer.invoke('open-outline-canvas-window', { workId, workTitle }),
  
  // 打开文件夹选择对话框（defaultPath：作品库根目录，保证框里看到的就是库里有的）
  openDirectory: (defaultPath) => ipcRenderer.invoke('dialog:openDirectory', defaultPath),

  // 自绘标题栏上的「菜单」按钮（Windows/Linux）：把应用菜单弹出来（语言/关于在里面）
  popupMenu: () => ipcRenderer.invoke('menu:popup'),
  
  // 平台信息
  platform: process.platform,
  
  // 版本信息
  versions: {
    node: process.versions.node,
    chrome: process.versions.chrome,
    electron: process.versions.electron,
  },
  
  // 作品数据只有后端那一条路（唯一根 ~/.novelai/projects）：主进程不开"直接写文件"的口子，
  // 否则章节就会落到 {userData}/novels 这种没人索引的地方去——那正是"作品有两个根"。
  
  // ==================== 认证令牌安全存储（主进程 safeStorage 加密）====================
  auth: {
    saveRefreshToken: (token) => ipcRenderer.invoke('auth:saveRefreshToken', token),
    getRefreshToken: () => ipcRenderer.invoke('auth:getRefreshToken'),
    clearRefreshToken: () => ipcRenderer.invoke('auth:clearRefreshToken'),
    // 刷新/轮换只在主进程做（跨窗口 single-flight）；渲染进程只拿 access token
    refreshSession: (force) => ipcRenderer.invoke('auth:refreshSession', !!force),
  },
  
  // 打开系统浏览器（设备授权登录）
  openExternal: (url) => ipcRenderer.invoke('shell:openExternal', url),
})

