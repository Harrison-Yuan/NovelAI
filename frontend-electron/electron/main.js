const { app, BrowserWindow, ipcMain, safeStorage, shell } = require('electron')
const path = require('path')
const BackendManager = require('./backend-manager')

// 是否为开发环境
const isDev = !app.isPackaged

// 🔥 修复：开发模式下对 auth.cosvast.com 的过期证书忽略验证
// 原因：auth.cosvast.com SSL 证书已过期，Electron 会拒绝跳转并显示白屏
// 生产模式不受影响（已打包后 isPackaged=true，此代码块不执行）
if (isDev) {
  app.on('certificate-error', (event, webContents, url, error, certificate, callback) => {
    if (url.includes('auth.cosvast.com') || url.includes('cosvast.com')) {
      // 忽略该域名的证书错误，允许继续加载
      event.preventDefault()
      callback(true)
    } else {
      // 其他域名保持默认行为（阻止）
      callback(false)
    }
  })
}

let mainWindow
// 🔥 多窗口：workId → BrowserWindow（一作品一窗口，避免同一本书被两个窗口双写）
// 两处都在守这条规矩，缺一处就漏：
//   · open-work-window（作者切作品）：已有窗口就聚焦，不再开第二个
//   · window:set-work（窗口报上自己展示的作品）：抢不到归属就让位，不转移映射
const editorWindows = new Map()

// 🔥 大纲画布窗口：workId → BrowserWindow。另一张表，**不并进上面那张**，两个理由：
//   · 画布窗口不认领作品归属（它只画 `outline.json` 那一格，不和水合、正文 autosave 那些事）。
//     并进 `editorWindows` 的话，正文那个窗口下一次报 `window:set-work` 会收到 `ownedElsewhere`
//     —— 它明明一直开着那本书。
//   · 但"一书一窗"这条规矩要照搬：两只画布窗口 = 同一份大纲的两份本地副本，
//     各自逐条落盘会互相覆盖而后写的那一条赢，作者只看见两块画布。
//     所以这里同样是"已有就调到前台"，只是那张表归自己管。
// 作者 2026-11-03 的原话：「我预期应该是以一个新窗口来展示大纲画布。
// 这样才有更大更灵活的空间编辑大纲画布」—— 前一版是应用内弹窗，同日撤掉。
const canvasWindows = new Map()
const backendManager = new BackendManager() // 后端管理器

/**
 * 创建窗口
 * @param {string} route 路由（主窗口传 ''；作品窗口传 `#/?work=xxx`，生产环境经 hash 传递）
 * @param {string} title 窗口标题
 * @param {string|null} workId 关联的作品 ID（null 表示非作品窗口）
 * @param {'editor'|'canvas'} kind 窗口种类：决定进哪张归属表、开多大
 */
function createWindow(route = '', title = '作家助手', workId = null, kind = 'editor') {
  const canvas = kind === 'canvas'
  const win = new BrowserWindow({
    // 画布窗口给一块更大的默认画布（作者要的就是"更大更灵活的空间"），
    // 地板也比编辑窗口高：泳道 + 卡片在 1024 宽里挤成一团，整理排版也救不回来
    width: canvas ? 1600 : 1400,
    height: canvas ? 1000 : 900,
    minWidth: canvas ? 1100 : 1024,
    minHeight: canvas ? 700 : 768,
    title: title,
    titleBarStyle: 'hiddenInset', // 隐藏标题栏，保留红绿灯按钮
    trafficLightPosition: { x: 10, y: 13 }, // 红绿灯按钮位置
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  const table = canvas ? canvasWindows : editorWindows
  win.__workId = workId
  win.__kind = kind
  if (workId) table.set(workId, win)

  // 加载应用
  if (isDev) {
    win.loadURL(`http://localhost:5888${route}`)
    // 开发环境自动打开开发者工具
    win.webContents.openDevTools()
  } else {
    // 生产环境：加载 index.html（作品窗口经 hash 传递 work 参数，loadFile 不支持 query）
    const indexPath = path.join(__dirname, '../dist/index.html')
    if (route && route.startsWith('#')) {
      win.loadFile(indexPath, { hash: route.slice(1) })
    } else {
      win.loadFile(indexPath)
    }
  }


  // 快捷键：Command/Ctrl + Shift + I 打开/关闭开发者工具
  win.webContents.on('before-input-event', (event, input) => {
    if (input.key === 'I' && input.shift && (input.meta || input.control)) {
      win.webContents.toggleDevTools()
    }
    // Command/Ctrl + R 刷新
    if (input.key === 'r' && (input.meta || input.control) && !input.shift) {
      win.webContents.reload()
    }
  })

  // 拦截所有新窗口请求：外部 http(s) 链接一律用系统浏览器打开，
  // 避免在 Electron 内打开新窗口（如设备授权登录官网页面）
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      shell.openExternal(url)
    }
    return { action: 'deny' }
  })

  // 拦截当前窗口内导航到外部站点的行为，同样走系统浏览器
  win.webContents.on('will-navigate', (event, url) => {
    const isSameApp =
      (isDev && url.startsWith('http://localhost:5888')) ||
      url.startsWith('file://')
    if (!isSameApp && (url.startsWith('http://') || url.startsWith('https://'))) {
      event.preventDefault()
      shell.openExternal(url)
    }
  })

  win.on('closed', () => {
    // 🔥 从**自己那张**表里移除（画布窗口在 canvasWindows，编辑窗口在 editorWindows）：
    // 移除错了表，作者关掉画布窗口后再点那枚按钮就永远开不出来（主进程还以为它活着）
    const table = win.__kind === 'canvas' ? canvasWindows : editorWindows
    if (win.__workId && table.get(win.__workId) === win) {
      table.delete(win.__workId)
    }
    if (win === mainWindow) {
      mainWindow = null
    }
  })

  return win
}

// 创建主窗口（启动窗口：默认直达编辑器，由前端按最近作品水合）
function createMainWindow() {
  mainWindow = createWindow('', '作家助手')
}

// 应用准备就绪
app.whenReady().then(async () => {
  // 开发环境默认不自动启动后端（需要手动启动）
  // 生产环境仍然自动启动后端
  const shouldAutoStartBackend = app.isPackaged || process.env.ENABLE_AUTO_BACKEND === 'true'

  if (!shouldAutoStartBackend) {
    console.log('ℹ️  开发模式：不自动启动后端服务')
    console.log('💡 提示：请手动启动后端服务（cd backend && ./start-dev.sh）')
    console.log('💡 如需自动启动，设置环境变量: ENABLE_AUTO_BACKEND=true')
    createMainWindow()
    return
  }

  try {
    // 1. 启动后端服务
    console.log('🚀 正在启动后端服务...')
    await backendManager.start()

    // 2. 等待后端就绪（不阻塞，超时后继续）
    console.log('⏳ 等待后端服务就绪...')
    try {
      await backendManager.waitForReady(10000) // 10秒超时
      console.log('✅ 后端服务已就绪')
    } catch (timeoutError) {
      console.warn('⚠️  后端服务启动超时，但应用将继续运行')
      console.warn('💡 提示：如果后端服务未运行，请手动启动后端服务')
    }

    // 3. 创建主窗口
    createMainWindow()

  } catch (error) {
    console.error('❌ 后端启动失败:', error.message)
    console.warn('⚠️  应用将继续运行，但后端服务可能不可用')
    console.warn('💡 提示：请检查后端服务是否已手动启动，或修复后端启动问题')
    // 即使后端启动失败，也创建窗口（可能用户想查看错误或手动启动后端）
    createMainWindow()
  }

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow()
    }
  })
})

// 应用退出前停止后端（仅当后端是由 Electron 启动的）
app.on('before-quit', () => {
  try {
    // 只有后端进程存在时才停止
    if (backendManager.process) {
      console.log('🛑 应用退出，停止后端服务...')
      backendManager.stop()
    }
  } catch (error) {
    // 忽略退出时的错误
  }
})

// 捕获未处理的异常
process.on('uncaughtException', (error) => {
  // 忽略 EPIPE 错误（后端进程已退出）
  if (error.code === 'EPIPE') {
    return
  }
  console.error('未捕获的异常:', error)
})

// 所有窗口关闭时退出应用（macOS 除外）
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

// ==================== IPC 通信 ====================

// 基础通信
ipcMain.handle('ping', () => {
  return 'pong'
})

// 获取应用路径
ipcMain.handle('get-app-path', () => {
  return app.getPath('userData')
})

// ==================== 多窗口作品管理 ====================

/**
 * 打开作品窗口：同一作品已存在窗口则聚焦，否则新建窗口（一作品一窗口）
 */
function openWorkWindowById(workId, workTitle) {
  if (!workId) return { success: false, error: '缺少 workId' }

  const existing = editorWindows.get(workId)
  if (existing && !existing.isDestroyed()) {
    if (existing.isMinimized()) existing.restore()
    existing.focus()
    return { success: true, focused: true }
  }

  createWindow(`#/?work=${encodeURIComponent(workId)}`, workTitle || '作家助手', workId)
  return { success: true, focused: false }
}

ipcMain.handle('open-work-window', (event, { workId, workTitle }) => {
  return openWorkWindowById(workId, workTitle)
})

/**
 * 渲染进程通知主进程：本窗口要展示 workId（启动恢复、切换、导入等场景）。
 *
 * 一作品一窗口是硬规矩，不是"尽量"：这部作品已有活窗口在展示时**不转移归属**，
 * 聚焦那个窗口，并把"你抢不到"回给调用方，让它自己退回无作品态。
 * 这里原先是"后报告者接管"（顺手把旧窗口的 __workId 抹成 null）：两个窗口并排编辑
 * 同一本书，各自的未保存内容轮流覆盖对方，主进程还替它们记着两个互相矛盾的归属，
 * 而这一切没有任何一处会告诉作者。
 */
ipcMain.handle('window:set-work', (event, { workId, workTitle }) => {
  try {
    const sender = event.sender
    const win = BrowserWindow.fromWebContents(sender)
    if (!win || !workId) return { success: false, error: '缺少 workId' }

    const owner = editorWindows.get(workId)
    if (owner && owner !== win && !owner.isDestroyed()) {
      if (owner.isMinimized()) owner.restore()
      owner.focus()
      return { success: false, ownedElsewhere: true }
    }

    const prevWorkId = win.__workId
    if (prevWorkId && prevWorkId !== workId && editorWindows.get(prevWorkId) === win) {
      editorWindows.delete(prevWorkId)
    }

    win.__workId = workId
    editorWindows.set(workId, win)
    if (workTitle) win.setTitle(workTitle)
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 兼容旧调用（preload 保留 openEditor）
ipcMain.handle('open-editor', (event, { workId, workTitle }) => {
  return openWorkWindowById(workId, workTitle)
})

/**
 * 打开大纲画布窗口（一书一画布窗）。
 *
 * ⚠️ 与 `open-work-window` 三处不同，都是刻意的：
 * · 它**不认领作品归属**（不进 `editorWindows`、不改任何窗口的 `__workId` 映射）：
 *   画布只读只写 `outline.json` 那一格，正文那条通路（水合、autosave、`window:set-work`）
 *   一概不参与 —— 否则正文窗口下一次报归属会收到 `ownedElsewhere`，而它明明一直开着那本书。
 * · 它**不要求"这本书已在某处开着"**：作者可以从作品库直接开画布看大纲。
 * · 路由是 `#/outline-canvas?work=xxx`，`main.tsx` 那一头据此**只挂画布**，不挂编辑台外壳
 *   （挂了两套启动副作用，就得到第二个不知道自己该保存什么的工作台）。
 */
ipcMain.handle('open-outline-canvas-window', (event, { workId, workTitle }) => {
  if (!workId) return { success: false, error: '缺少 workId' }

  const existing = canvasWindows.get(workId)
  if (existing && !existing.isDestroyed()) {
    if (existing.isMinimized()) existing.restore()
    existing.focus()
    return { success: true, focused: true }
  }

  createWindow(
    `#/outline-canvas?work=${encodeURIComponent(workId)}`,
    `${workTitle || '作品'} · 大纲画布`,
    workId,
    'canvas'
  )
  return { success: true, focused: false }
})

// ==================== 对话框与安全存储用的基础依赖 ====================

const fs = require('fs').promises
const { dialog } = require('electron')

// 打开文件夹选择对话框
// defaultPath 由渲染进程传入（作品库根目录）。不传的话 macOS 会开在"上次去过的地方"，
// 于是用户在框里看到的作品和列表里的作品不是同一批——实测过：列表 3 部、框里 2 部。
ipcMain.handle('dialog:openDirectory', async (_event, defaultPath) => {
  try {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ['openDirectory'],
      title: '选择作品目录',
      buttonLabel: '入库并打开',
      ...(typeof defaultPath === 'string' && defaultPath ? { defaultPath } : {})
    })

    return {
      canceled: result.canceled,
      filePaths: result.filePaths
    }
  } catch (error) {
    return {
      canceled: true,
      filePaths: [],
      error: error.message
    }
  }
})

// ==================== 认证令牌安全存储（safeStorage 加密）====================
// refresh token 明文不进 localStorage，由主进程加密持久化到用户数据目录，
// 渲染进程只能通过 IPC 存取，XSS 无法窃取明文。

const refreshTokenFile = () => path.join(app.getPath('userData'), 'auth', 'refresh_token.bin')

ipcMain.handle('auth:saveRefreshToken', async (_event, token) => {
  try {
    const filePath = refreshTokenFile()
    await fs.mkdir(path.dirname(filePath), { recursive: true })
    if (!token) {
      await fs.writeFile(filePath, Buffer.alloc(0))
      return { success: true }
    }
    if (safeStorage.isEncryptionAvailable()) {
      await fs.writeFile(filePath, safeStorage.encryptString(token))
    } else {
      // Linux 无 keyring 等场景降级为明文（仍在用户私有目录，优于 localStorage）
      await fs.writeFile(filePath, Buffer.from(token, 'utf8'))
    }
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

ipcMain.handle('auth:getRefreshToken', async () => {
  try {
    const data = await fs.readFile(refreshTokenFile())
    if (!data || data.length === 0) return { success: true, token: null }
    const token = safeStorage.isEncryptionAvailable()
      ? safeStorage.decryptString(data)
      : data.toString('utf8')
    return { success: true, token }
  } catch (error) {
    return { success: false, token: null, error: error.message }
  }
})

ipcMain.handle('auth:clearRefreshToken', async () => {
  try {
    await fs.writeFile(refreshTokenFile(), Buffer.alloc(0))
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 打开系统浏览器（设备授权登录用）
ipcMain.handle('shell:openExternal', async (_event, url) => {
  try {
    await shell.openExternal(url)
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

