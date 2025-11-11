const { app, BrowserWindow, ipcMain } = require('electron')
const path = require('path')

// 是否为开发环境
const isDev = !app.isPackaged

let mainWindow

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 768,
    // titleBarStyle: 'hiddenInset', // 暂时禁用，避免无法拖动窗口
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  // 加载应用
  if (isDev) {
    mainWindow.loadURL('http://localhost:5173')
    // 开发环境自动打开开发者工具
    mainWindow.webContents.openDevTools()
  } else {
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'))
  }
  
  // 快捷键：Command/Ctrl + Shift + I 打开/关闭开发者工具
  mainWindow.webContents.on('before-input-event', (event, input) => {
    if (input.key === 'I' && input.shift && (input.meta || input.control)) {
      mainWindow.webContents.toggleDevTools()
    }
    // Command/Ctrl + R 刷新
    if (input.key === 'r' && (input.meta || input.control) && !input.shift) {
      mainWindow.webContents.reload()
    }
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

// 应用准备就绪
app.whenReady().then(() => {
  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow()
    }
  })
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

