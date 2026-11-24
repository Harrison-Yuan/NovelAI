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
  // `templateId` 有值时那扇窗开在模板预览（点模板库里的模板走这条）。
  openOutlineCanvasWindow: (workId, workTitle, templateId) =>
    ipcRenderer.invoke('open-outline-canvas-window', { workId, workTitle, templateId }),

  // 画布窗已经开着时，主进程不另开第二扇窗，直接把"要看哪个模板"推给那一扇
  // （`null` = 退出模板预览，回到这本书自己的大纲）。
  onCanvasShowTemplate: (callback) => {
    const handler = (_event, payload) => callback(payload)
    ipcRenderer.on('canvas:show-template', handler)
    return () => ipcRenderer.removeListener('canvas:show-template', handler)
  },
  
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

  // 标题栏那个更新入口。状态由主进程的 updater.js 产出（`action` 决定点下去做什么），
  // 界面只渲染，不解析文案、不自己判断"有没有新版"。
  updater: {
    getState: () => ipcRenderer.invoke('updater:state'),
    check: () => ipcRenderer.invoke('updater:check'),
    install: () => ipcRenderer.invoke('updater:install'),
    onState: (callback) => {
      const handler = (_event, payload) => callback(payload)
      ipcRenderer.on('updater:state', handler)
      return () => ipcRenderer.removeListener('updater:state', handler)
    },
  },

  // 本机缓存：只含可再生成的那一类（Chromium HTTP 缓存 / 更新包残留）。
  // 作品、日志、账号设置不在这条路上，清理不会碰它们。
  storage: {
    stats: () => ipcRenderer.invoke('storage:stats'),
    clean: () => ipcRenderer.invoke('storage:clean'),
  },
})

