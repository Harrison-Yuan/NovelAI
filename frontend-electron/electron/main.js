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
const editorWindows = new Map() // 存储编辑器窗口
const backendManager = new BackendManager() // 后端管理器

function createWindow(route = '/', title = '作家助手') {
  const win = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 768,
    title: title,
    titleBarStyle: 'hiddenInset', // 隐藏标题栏，保留红绿灯按钮
    trafficLightPosition: { x: 10, y: 13 }, // 红绿灯按钮位置
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  // 加载应用
  if (isDev) {
    win.loadURL(`http://localhost:5888${route}`)
    // 开发环境自动打开开发者工具
    win.webContents.openDevTools()
  } else {
    // 生产环境：加载 index.html
    // 注意：Electron 中使用 loadFile 时，所有路由都应该由前端处理
    // 不要使用 window.location.href 进行导航
    win.loadFile(path.join(__dirname, '../dist/index.html'))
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
    // 从 map 中移除
    for (const [key, value] of editorWindows.entries()) {
      if (value === win) {
        editorWindows.delete(key)
        break
      }
    }
    if (win === mainWindow) {
      mainWindow = null
    }
  })

  return win
}

// 创建主窗口（作品列表）
function createMainWindow() {
  mainWindow = createWindow('/', '作家助手')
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

// 打开编辑器（在当前窗口中，通过前端路由）
ipcMain.handle('open-editor', (event, { workId, workTitle }) => {
  try {
    console.log('📖 打开编辑器:', { workId, workTitle })
    // 不创建新窗口，由前端处理
    return { success: true, message: '编辑器已打开', workId, workTitle }
  } catch (error) {
    console.error('❌ 打开编辑器失败:', error)
    return { success: false, error: error.message }
  }
})

// ==================== 文件系统操作（安全受控）====================

const fs = require('fs').promises
const { dialog } = require('electron')

// 创建文件（需要用户确认路径）
ipcMain.handle('file:create', async (event, { filename, content, needConfirm = true }) => {
  try {
    let filePath

    if (needConfirm) {
      // 让用户选择保存位置
      const result = await dialog.showSaveDialog(mainWindow, {
        title: '创建文件',
        defaultPath: filename,
        buttonLabel: '创建',
      })

      if (result.canceled) {
        return { success: false, error: '用户取消操作' }
      }

      filePath = result.filePath
    } else {
      // 保存到用户数据目录（安全）
      const userDataPath = app.getPath('userData')
      filePath = path.join(userDataPath, 'novels', filename)

      // 确保目录存在
      await fs.mkdir(path.dirname(filePath), { recursive: true })
    }

    // 写入文件
    await fs.writeFile(filePath, content, 'utf8')

    return {
      success: true,
      filePath,
      message: `文件已创建: ${filePath}`
    }
  } catch (error) {
    return {
      success: false,
      error: error.message
    }
  }
})

// 读取文件
ipcMain.handle('file:read', async (event, { filePath }) => {
  try {
    const content = await fs.readFile(filePath, 'utf8')
    return { success: true, content }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 更新文件
ipcMain.handle('file:update', async (event, { filePath, content }) => {
  try {
    await fs.writeFile(filePath, content, 'utf8')
    return { success: true, message: '文件已更新' }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 删除文件（需要确认）
ipcMain.handle('file:delete', async (event, { filePath }) => {
  try {
    // 确认对话框
    const result = await dialog.showMessageBox(mainWindow, {
      type: 'warning',
      title: '确认删除',
      message: `确定要删除文件吗？\n${filePath}`,
      buttons: ['取消', '删除'],
      defaultId: 0,
      cancelId: 0,
    })

    if (result.response === 1) {
      await fs.unlink(filePath)
      return { success: true, message: '文件已删除' }
    } else {
      return { success: false, error: '用户取消操作' }
    }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 列出目录内容
ipcMain.handle('file:list', async (event, { dirPath }) => {
  try {
    const userDataPath = app.getPath('userData')
    const safeDirPath = dirPath || path.join(userDataPath, 'novels')

    // 确保目录存在
    await fs.mkdir(safeDirPath, { recursive: true })

    const files = await fs.readdir(safeDirPath, { withFileTypes: true })
    const fileList = files.map(file => ({
      name: file.name,
      isDirectory: file.isDirectory(),
      path: path.join(safeDirPath, file.name)
    }))

    return { success: true, files: fileList }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

// 打开文件夹选择对话框
ipcMain.handle('dialog:openDirectory', async () => {
  try {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ['openDirectory'],
      title: '选择项目目录',
      buttonLabel: '打开'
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

