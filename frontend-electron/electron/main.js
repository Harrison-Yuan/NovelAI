const { app, BrowserWindow, ipcMain, Menu, nativeImage, safeStorage, session, shell, net } = require('electron')
const path = require('path')
// 同步 API 用这个名字：模块下方另有一份 `const fs = require('fs').promises`，
// 两者同名会在解析期直接报 "Identifier 'fs' has already been declared"。
const fileSystem = require('fs')
const BackendManager = require('./backend-manager')
const updater = require('./updater')
const snapshot = require('./snapshot')
const { isDev } = require('./runtime')
const locale = require('./locale')

// `--snapshot <目录> --demo`：离屏把每面窗口渲染成 PNG 后退出（入口与四条约束见 snapshot.js）。
// ⚠️ 必须在 `app ready` 之前改路径：晚一步 Chromium 就把 cache / localStorage 写进真实
// userData 了，而快照的第一条约束是"一个字节都不碰作者的数据"。
const snapshotOptions = snapshot.prepare(process.argv)

// Chromium 的 HTTP 缓存默认落在 userData（Windows 上是 Roaming），会涨到几百 MB，
// 而它**可再生成**——所以单独指到 LocalAppData 并设上限。
// localStorage / cookies / 登录态仍留在 userData：那是设置与身份，不是垃圾。
// 这两个 switch 必须在 app ready 之前给，之后再给就只对下一次启动生效。
if (process.platform === 'win32' && process.env.LOCALAPPDATA) {
  app.commandLine.appendSwitch(
    'disk-cache-dir',
    path.join(process.env.LOCALAPPDATA, 'NovelAI', 'cache')
  )
}
app.commandLine.appendSwitch('disk-cache-size', String(128 * 1024 * 1024))

// 开发态的应用图标。打包态的图标是 electron-builder 从 build 段的
// `resources/icon.{icns,ico,png}` 写进**应用包**的；而 dev 跑的是 Electron 自己的包，
// 不显式设就是 Electron 默认图标（Dock / 任务栏都是）。
// 图标同源：`scripts/make_icons.py` 生成的 `resources/icon.png`。
// ⚠️ `build.files` 只含 dist / electron / package.json，不含 resources/ —— 所以这条路径
//    **只在开发态有效**，打包态不要读它（那时图标已由 .app / .exe 自带）。
//
// 程序坞里那个**名字**同理，但连运行时 API 都没有：系统读的是应用包里的
// CFBundleName / CFBundleDisplayName，`app.setName()` 只改进程内部。开发态由
// `scripts/dev-app-bundle.js` 复制并改名 Electron.app 解决，不在主进程里动手。
const APP_ICON = path.join(__dirname, '../resources/icon.png')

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
 * 窗口标题：作品窗口是「作品名 - 产品名」，主窗口只有产品名。
 * 产品名跟着语言走，所以这里每次现取，不在建窗时算死。
 * @param {string|null} baseTitle 标题前半段（作品名/画布名）；null 表示主窗口
 */
function windowTitle(baseTitle) {
  const appName = locale.dict().appName
  return baseTitle ? `${baseTitle} - ${appName}` : appName
}

// ==================== 自绘标题栏（三个平台各走一条，互不影响）====================
//
// macOS：`hiddenInset` —— 系统把红绿灯画在左上，渲染进程在左边让出 70px。
// Windows：`hidden` + `titleBarOverlay` —— 系统把最小化/最大化/关闭画在右上，
//   颜色与高度由这里给，渲染进程在右边留出按钮位；菜单栏因此不再占一行，
//   应用菜单改由标题栏上的「菜单」按钮弹出（IPC：`menu:popup`）。
// Linux：**不藏**系统标题栏（Electron 只在 macOS/Windows 认 `titleBarStyle`，那边传进来是空操作）。
//   所以这里给的是个空对象、菜单栏也保留原生的：套一份 hidden 只会让系统标题栏与自绘的那条
//   叠在一起。代价是与另外两个平台的观感不同，但不需要自绘窗控——Linux 这一版只求能用。
//
// 两个值必须和渲染进程对齐：高度 = `TabBar` / 画布标题条的 `h-10`（40px）；
// 背景色 = 那两条各自的底色（`--paper-field` / `--paper-card`），否则右上角会有一块色差。
const isMac = process.platform === 'darwin'
const isLinux = process.platform === 'linux'
const TITLEBAR_HEIGHT = 40
const TITLEBAR_BACKGROUND = { editor: '#f2efe8', canvas: '#fbfaf6' }
const TITLEBAR_SYMBOL_COLOR = '#282318'

/** 各平台各自的标题栏形状；渲染进程那一侧的让位见 lib/titleBar.ts。 */
function titleBarOptions(kind) {
  if (isMac) {
    return {
      titleBarStyle: 'hiddenInset', // 隐藏标题栏，保留红绿灯按钮
      trafficLightPosition: { x: 10, y: 13 }, // 红绿灯按钮位置
    }
  }
  if (isLinux) {
    // Linux 不支持 titleBarStyle / titleBarOverlay（Electron 的文档只标 macOS、Windows）。
    // 用系统原生标题栏与菜单栏：窗口控件、菜单都有，渲染进程也不需要额外让位。
    return {}
  }
  return {
    titleBarStyle: 'hidden',
    titleBarOverlay: {
      color: TITLEBAR_BACKGROUND[kind] || TITLEBAR_BACKGROUND.editor,
      symbolColor: TITLEBAR_SYMBOL_COLOR,
      height: TITLEBAR_HEIGHT,
    },
  }
}

/**
 * 创建窗口
 * @param {string} route 路由（主窗口传 ''；作品窗口传 `#/?work=xxx`，生产环境经 hash 传递）
 * @param {string|null} baseTitle 标题前半段（作品名）；null 表示主窗口（标题只有产品名）
 * @param {string|null} workId 关联的作品 ID（null 表示非作品窗口）
 * @param {'editor'|'canvas'} kind 窗口种类：决定进哪张归属表、开多大
 */
function createWindow(route = '', baseTitle = null, workId = null, kind = 'editor') {
  const canvas = kind === 'canvas'
  const win = new BrowserWindow({
    // 画布窗口给一块更大的默认画布（作者要的就是"更大更灵活的空间"），
    // 地板也比编辑窗口高：泳道 + 卡片在 1024 宽里挤成一团，整理排版也救不回来
    width: canvas ? 1600 : 1400,
    height: canvas ? 1000 : 900,
    minWidth: canvas ? 1100 : 1024,
    minHeight: canvas ? 700 : 768,
    title: windowTitle(baseTitle),
    ...titleBarOptions(kind),
    // 开发态：Windows/Linux 的窗口与任务栏图标取这里（macOS 这个选项不生效，
    // Dock 图标走 whenReady 里的 `app.dock.setIcon`）
    ...(isDev && !isMac ? { icon: APP_ICON } : {}),
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  const table = canvas ? canvasWindows : editorWindows
  win.__workId = workId
  win.__kind = kind
  // 标题前半段留着：切换语言时要用它重算「作品名 - 产品名」
  win.__baseTitle = baseTitle
  if (workId) table.set(workId, win)

  // 标题由主进程管：页面里的 `<title>` 不许覆盖窗口标题。
  // 否则界面标题永远压在"语言切换"上（Web 页一加载就把标题改回 index.html 那份）。
  win.on('page-title-updated', (event) => event.preventDefault())

  // Windows 的标题栏已由 titleBarOverlay 接管：菜单不再占一行，
  // 入口是标题栏上的「菜单」按钮（渲染进程 → IPC `menu:popup`）。
  // macOS 的菜单必须是屏幕顶端的全局菜单栏（apply menu bar），没有"窗口菜单栏"可藏；
  // Linux 用的是系统原生标题栏与菜单栏（见 titleBarOptions），菜单要留着。
  if (!isMac && !isLinux) win.setMenuBarVisibility(false)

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
  mainWindow = createWindow('', null)
}

/**
 * 原生菜单（Windows 上就是窗口顶部那条系统栏）。
 *
 * 为什么要自己建：Electron 的默认菜单是英文的 File / Edit / View / Window / Help，
 * 而这款应用界面全中文 —— 用户第一眼看到的就是四个英文单词。
 * 菜单里带「语言」一项：切换后立即重建菜单，并把主窗口标题一起换掉。
 */
function buildMenuTemplate() {
  const t = locale.dict().menu
  const template = [
    { label: t.file, submenu: [{ role: 'quit', label: t.quit }] },
    {
      label: t.edit,
      submenu: [
        { role: 'undo', label: t.undo },
        { role: 'redo', label: t.redo },
        { type: 'separator' },
        { role: 'cut', label: t.cut },
        { role: 'copy', label: t.copy },
        { role: 'paste', label: t.paste },
        { role: 'selectAll', label: t.selectAll },
      ],
    },
    {
      label: t.view,
      submenu: [
        { role: 'reload', label: t.reload },
        { role: 'toggleDevTools', label: t.devTools },
        { type: 'separator' },
        { role: 'resetZoom', label: t.resetZoom },
        { role: 'zoomIn', label: t.zoomIn },
        { role: 'zoomOut', label: t.zoomOut },
        { type: 'separator' },
        { role: 'togglefullscreen', label: t.fullscreen },
      ],
    },
    {
      label: t.window,
      submenu: [
        { role: 'minimize', label: t.minimize },
        { role: 'close', label: t.close },
      ],
    },
    {
      label: t.language,
      submenu: [
        {
          label: t.chinese,
          type: 'radio',
          checked: locale.get() === 'zh',
          click: () => switchLocale('zh'),
        },
        {
          label: t.english,
          type: 'radio',
          checked: locale.get() === 'en',
          click: () => switchLocale('en'),
        },
      ],
    },
    { label: t.help, submenu: [{ label: t.about, click: showAboutDialog }] },
  ]

  // macOS 的第一项必须是应用菜单（Cmd+Q / 隐藏 / 关于都在它下面）。
  // label 跟着语言走：不写的话它会用包名（英文 NovelAI），与「神作」不一致。
  if (process.platform === 'darwin') {
    template.unshift({ role: 'appMenu', label: locale.dict().appName })
  }

  return template
}

function installMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate(buildMenuTemplate()))
}

function switchLocale(next) {
  if (next === locale.get()) return
  locale.set(next)
  installMenu()
  // 标题里的产品名也要跟着换：作品窗口保留自己的前半段
  for (const win of BrowserWindow.getAllWindows()) {
    if (!win.isDestroyed()) win.setTitle(windowTitle(win.__baseTitle))
  }
}

function showAboutDialog() {
  const { dialog } = require('electron')
  const t = locale.dict()
  dialog.showMessageBox({
    type: 'info',
    title: t.menu.about,
    message: t.appName,
    detail: `版本 ${app.getVersion()}\nElectron ${process.versions.electron}`,
  })
}

// 应用准备就绪
app.whenReady().then(async () => {
  // 快照模式：不装菜单、不开正常窗口、不挂自动更新 —— 整场只有"起临时后端 → 拍图 → 退"。
  if (snapshotOptions) {
    if (snapshotOptions.error) {
      app.exit(2)
      return
    }
    const code = await snapshot.run(snapshotOptions, { backendManager })
    app.exit(code)
    return
  }

  // 开发态：把 Electron 的默认 Dock 图标换成产品图标（macOS）。
  // 打包态的 Dock 图标来自 .app 包里的 icns，与"运行时 Dock 显示什么"是两件事
  // ——不在这里设，dev 跑起来永远是 Electron 默认图标。
  if (isDev && isMac) {
    const icon = nativeImage.createFromPath(APP_ICON)
    if (icon.isEmpty()) {
      console.warn(`⚠️  开发态图标读不到：${APP_ICON}（Dock 会显示 Electron 默认图标）`)
    } else {
      app.dock.setIcon(icon)
    }
  }

  // 先把原生文案定下来：后面创建的窗口标题与菜单都用这一份
  locale.load()
  installMenu()

  // 开发期：认证服务的证书已过期（见文件头那段放行）。
  // `app.on('certificate-error')` 只对 webContents 生效，而主进程的 `net.fetch`
  // 走 Chromium 网络栈、不吃那一条 —— 所以这里给默认 session 装一个只对认证域名放行的校验
  // （其他域名 `callback(-3)`，仍走 Chromium 的默认判断）。
  if (isDev) {
    session.defaultSession.setCertificateVerifyProc((request, callback) => {
      const host = request.hostname || ''
      if (host === 'auth.cosvast.com' || host.endsWith('.cosvast.com')) callback(0)
      else callback(-3)
    })
  }

  // 开发环境默认由 Electron 拉起后端：与打包态走同一条启动路径（BackendManager），
  // 这样启动参数、就绪判断、退出清理都只有一份实现。
  // 需要自己起后端调试时，用 `pnpm dev:frontend`（或设 ENABLE_AUTO_BACKEND=false）显式关掉。
  const shouldAutoStartBackend = !isDev || process.env.ENABLE_AUTO_BACKEND !== 'false'

  if (!shouldAutoStartBackend) {
    console.log('ℹ️  开发模式：已关闭后端自动启动（ENABLE_AUTO_BACKEND=false）')
    console.log('💡 提示：请手动启动后端服务（pnpm dev:backend）')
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

  // 自动更新（打包态才生效；开发态直接不挂监听，见 electron/updater.js 文件头①）。
  // 放在后端启动那段 try/catch **之外**：后端起不来时更新这条路仍然要走
  // ——它坏不许把写作这条路一起带崩，反过来也不许。
  updater.startAutoUpdate({
    stopBackend: () => backendManager.stopAndWait(5000),
    getParentWindow: () => mainWindow,
    // "下载前先问磁盘"要问的是**更新包真的会落盘的那块卷**，判据（缓存根）只有下面
    // `updaterCacheRoots` 这一处，所以由这里递给 updater，而不是它自己再拼一遍路径。
    getCacheRoot: () => updaterCacheRoots()[0] || '',
    // 更新包残留超过 7 天就删：它们是可再生成的，不该在作者盘里常驻。
    // 挂在"一轮检查收尾"之后而不是启动路上 —— 见 `updater.js` 里那段注释。
    onSettled: () => {
      const freed = pruneUpdaterCache()
      if (freed) console.log(`🧹 已回收陈年更新包残留 ${updater.formatBytes(freed)}`)
    },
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

// 标题栏那个更新入口（案头左侧）的三条口子。
// 状态的产地在 `updater.js`，这里只做搬运：界面拿到 `action` 再决定点下去该做什么。
ipcMain.handle('updater:state', () => updater.getUpdaterState())
ipcMain.handle('updater:check', () => updater.checkForUpdates())
ipcMain.handle('updater:install', () => updater.installUpdate())

// ==================== 本机缓存（可再生成的那一类）====================
//
// 盘上分三类：作品与设置（`userData` / `.novelai`，**绝不在这里删**）、
// 可再生成的缓存（Chromium HTTP 缓存、更新包残留）。这个入口只碰第二类，
// 并把"删了多少"如实报出来——作者点的是"清理"，不是"清空"。
const UPDATE_CACHE_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000

/**
 * electron-updater 真正使用的缓存根。
 *
 * ⚠️ 判据不许在这里第二遍猜。库算的是 `getAppCacheDir() + updaterCacheDirName`：
 * 前者的**基础目录按平台不同**（win = LOCALAPPDATA / mac = ~/Library/Caches /
 * linux = XDG_CACHE_HOME 或 ~/.cache，见 electron-updater/out/AppAdapter.js），
 * 后者是 **package.json 的 `name` 消毒后小写加 `-updater`**（app-builder-lib/out/appInfo.js:127），
 * 打包时由 electron-builder 抄进 `resources/app-update.yml`。
 * 上一版拿 `app.getPath('userData')` 当基础目录、拿 `app.getName()`（= productName）当名字，
 * 于是在 mac 与 linux 上这两个候选**从定义上就不可能命中**：统计恒为 0、清理恒为空转。
 */
function updaterCacheRoots() {
  const candidates = []
  // 1) 权威产地：打包资源里那份 app-update.yml 的 `updaterCacheDirName`。
  try {
    const yml = fileSystem.readFileSync(path.join(process.resourcesPath || '', 'app-update.yml'), 'utf8')
    const match = /^updaterCacheDirName:\s*(\S+)\s*$/m.exec(yml)
    // 只收"一个路径段"。这不是洁癖：这个名字下面要接 `path.join(base, name)` 再删文件，
    // 而库对同一个字段的判据也正是 `path.basename(name) === name`（DownloadedUpdateHelper.js:108）。
    if (match && match[1] === path.basename(match[1]) && match[1] !== '.' && match[1] !== '..') {
      candidates.push(match[1])
    }
  } catch {
    // 开发态没有那份文件：走下面的推导
  }
  // 2) 与库同一条推导：package.json 的 `name`（**不是** productName）消毒后小写。
  try {
    const pkgName = require(path.join(app.getAppPath(), 'package.json')).name
    if (typeof pkgName === 'string' && pkgName) {
      // `sanitize-filename` 默认是把非法字符**删掉**（replacement = ''），不是换成 `-`
      // （app-builder-lib/out/appInfo.js:127 用的就是它）。当前这个 name 两种写法算出同一个串，
      // 但照着库写才不会在改名那天漂成"两个候选都不命中"。
      const sanitized = pkgName.replace(/[<>:"/\\|?*\u0000-\u001F]/g, '').toLowerCase()
      if (sanitized) candidates.push(`${sanitized}-updater`)
    }
  } catch {
    // 读不到 package.json 就只剩候选 1
  }
  const base = updaterBaseCachePath()
  return [...new Set(candidates.map((name) => path.join(base, name)))]
}

/** 基础缓存目录按平台不同——这条判据的家在库里，这里只是取不到时的同规则兜底。 */
function updaterBaseCachePath() {
  try {
    // 库自己的那个函数：它是唯一权威，命中时不必在这里重复平台分支
    return require('electron-updater/out/AppAdapter').getAppCacheDir()
  } catch {
    // 内部路径随版本变了也不能让设置页崩：退成与库同规则的本地推导
  }
  const home = require('os').homedir()
  if (process.platform === 'win32') {
    return process.env.LOCALAPPDATA || path.join(home, 'AppData', 'Local')
  }
  if (process.platform === 'darwin') {
    return path.join(home, 'Library', 'Caches')
  }
  return process.env.XDG_CACHE_HOME || path.join(home, '.cache')
}

/**
 * 一次更新在缓存根里落的东西。**统计与清理必须共用这一份枚举** —— 分成两份扫法，
 * 就长成"显示 670 MB、一键清理释放 0 字节"，而那正是这一格该消灭的形状。
 *
 * 形状（照 `node_modules/electron-updater/out` 的实现读，不是猜的）：
 * · `<root>/pending/` 是**扁平的**：安装包、`update-info.json`、`current.blockmap`、
 *   `temp-*` 全是这一层的直接子项（AppUpdater.js:586-590 在 `mkdir(cacheDirForPendingUpdate)`
 *   之后直接 `path.join(cacheDir, updateFileName)`，中间**没有版本号那一层**。上一版按
 *   `pending/<version>/<file>` 两层走，对每个文件 readdirSync 抛 ENOTDIR 被 catch 吞掉
 *   ⇒ `freed` 恒 0，"7 天回收"与"一键清理"这两件事从没有发生过。
 * · **根这一层也留一整包**：mac 下完把 zip 再抄一份 `update.zip`（MacUpdater.js:111-112），
 *   win 留 `installer.exe` 与 `current.blockmap`（AppUpdater.js:686 / :592）—— 都只服务于
 *   "下次差分下载"，删了最多退化成整包重下（MacUpdater.js:95-96 明写这条退路）。
 *   上一版只枚举 pending/，于是这部分**永远清不掉**：清理完仍报几百 MB。
 */
function updateCacheFiles(root) {
  const found = []
  const walk = (dir) => {
    let entries = []
    try {
      entries = fileSystem.readdirSync(dir, { withFileTypes: true })
    } catch {
      return
    }
    for (const entry of entries) {
      const target = path.join(dir, entry.name)
      if (entry.isDirectory()) walk(target)
      else if (entry.isFile()) found.push(target)
      // 符号链接既不跟随也不算普通文件：删别人的目标不是这个函数的职权
    }
  }
  walk(root)
  return found
}

/**
 * 这一家缓存里有没有**下好等着装**的一包。
 *
 * 判据照抄库自己那条：`pending/update-info.json` 里的 `fileName` 非空且是一个路径段
 * （DownloadedUpdateHelper.js:107-113）。为什么不能只看内存态：`pruneUpdaterCache` 有
 * 一半的调用发生在启动路上，那一刻 `getUpdaterState()` 恒是 `idle` —— 作者上一次选了
 * 「稍后」的那一包既没在写、也没人在等，第八天就会被"7 天回收"整包删掉，
 * 而界面上那颗"点此重启安装"还挂着。
 */
function pendingUpdateWaits(root) {
  let info
  try {
    info = JSON.parse(
      fileSystem.readFileSync(path.join(root, 'pending', 'update-info.json'), 'utf8')
    )
  } catch {
    return false
  }
  const name = info && info.fileName
  return typeof name === 'string' && name.length > 0 && path.basename(name) === name
}

/**
 * 删更新包残留。默认只删超过 7 天的；`all` 是作者主动点"清理"时才用的。
 *
 * ⚠️ 保护的是**正在用的那一份**，两种都算：
 * · `downloading` —— 正在往 pending 里写，删掉等于打断这次下载；
 * · `downloaded` —— 整包已经下好躺在 pending 里等重启安装。作者主动点清理时最可能
 *   撞上的恰恰是这一档：删了它，"点此重启安装"就 ENOENT，只能整包重下一遍流量。
 * 跨重启那一档由 `pendingUpdateWaits` 兜（内存态在那一刻必然是 idle）。
 * 只有那种"既没在下、也没等着装"的陈年残留才是垃圾。
 */
function pruneUpdaterCache({ all = false } = {}) {
  // ⚠️ 只在打包态动手。缓存根里有一个候选是从 `package.json` 的 `name` 推导的，
  // 而这个 name 在开发态与打包态是**同一个字符串** —— 少了这道闸，开发者跑一次
  // `pnpm dev`（或点一次设置页的"清理"）就会去动那台机器上正式安装版的更新缓存，
  // 而 dev 态 `getUpdaterState()` 恒是 `unsupported`，"正在下/等着装"那层保护在这里形同不存在。
  if (!app.isPackaged) return 0
  const busy = new Set(['downloading', 'downloaded'])
  if (busy.has(updater.getUpdaterState().status)) return 0
  const now = Date.now()
  const pendingDir = (root) => path.join(root, 'pending') + path.sep
  let freed = 0
  for (const root of updaterCacheRoots()) {
    const waiting = pendingUpdateWaits(root)
    for (const target of updateCacheFiles(root)) {
      // 等装的那一包（连同它的 `update-info.json` 与 blockmap）一个字节都不许动
      if (waiting && target.startsWith(pendingDir(root))) continue
      try {
        const stat = fileSystem.statSync(target)
        if (all || now - stat.mtimeMs > UPDATE_CACHE_MAX_AGE_MS) {
          fileSystem.rmSync(target, { force: true })
          freed += stat.size
        }
      } catch {
        // 单个文件删不掉不影响其它
      }
    }
  }
  return freed
}

/** 更新缓存占多少字节。清单来自 `updateCacheFiles`——与清理删的是同一份，见那里的注释。 */
function updateCacheBytes() {
  let total = 0
  for (const root of updaterCacheRoots()) {
    for (const target of updateCacheFiles(root)) {
      try {
        total += fileSystem.statSync(target).size
      } catch {
        // 扫到一半文件没了：那一格按 0 算，不让整次统计失败
      }
    }
  }
  return total
}

async function browserCacheBytes() {
  try {
    return await session.defaultSession.getCacheSize()
  } catch {
    return 0
  }
}

/**
 * 这一格能不能被本构建管理。**dev 态恒为 false**（`pruneUpdaterCache` 那里不动手，
 * 免得 `pnpm dev` 去清那台机器上正式安装版的更新缓存）。
 *
 * ⚠️ 少了这个旗子，设置页就会长成"数得出 670 MB、清理释放 0 字节、然后当面说
 * 没有可清理的缓存"——显示走一条判据、动手走另一条，是这一格反复犯过的病。
 * 读到与做对必须是同一个答案，所以事实递到界面，由界面说实话。
 */
function updaterCacheManaged() {
  return !!app.isPackaged
}

ipcMain.handle('storage:stats', async () => {
  const browser = await browserCacheBytes()
  const managed = updaterCacheManaged()
  const update = managed ? updateCacheBytes() : 0
  return {
    cacheBytes: browser + update,
    browserBytes: browser,
    updateBytes: update,
    updateManaged: managed,
  }
})

ipcMain.handle('storage:clean', async () => {
  const before = await browserCacheBytes()
  try {
    await session.defaultSession.clearCache()
  } catch {
    // 清不掉不算失败：它会在下次启动按上限重写
  }
  const freedUpdate = updaterCacheManaged() ? pruneUpdaterCache({ all: true }) : 0
  const after = await browserCacheBytes()
  const update = updaterCacheManaged() ? updateCacheBytes() : 0
  return {
    freedBytes: Math.max(0, before - after) + freedUpdate,
    cacheBytes: after + update,
    browserBytes: after,
    updateBytes: update,
    updateManaged: updaterCacheManaged(),
  }
})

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

  createWindow(`#/?work=${encodeURIComponent(workId)}`, workTitle || '作品', workId)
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
    if (workTitle) {
      win.__baseTitle = workTitle
      win.setTitle(windowTitle(workTitle))
    }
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
 *
 * 模板预览（2026-11-23）：模板库点中一个模板也要走进这扇窗，而不是在主区另开一页。
 * · 新开的窗把模板带在路由里（`&template=xxx`），容器开机即进预览；
 * · 那本书的画布窗**已经开着**时不另开第二扇（两扇窗会争同一份 outline.json），
 *   而是把"看哪个模板"推给已经开着的那一扇（`canvas:show-template`，`null` = 退出预览）。
 */
ipcMain.handle('open-outline-canvas-window', (event, { workId, workTitle, templateId }) => {
  if (!workId) return { success: false, error: '缺少 workId' }

  const existing = canvasWindows.get(workId)
  if (existing && !existing.isDestroyed()) {
    if (existing.isMinimized()) existing.restore()
    existing.focus()
    // 窗还在加载时监听器尚未挂上，这一条会丢 —— 等它加载完再推一次
    const pushTemplate = () =>
      existing.webContents.send('canvas:show-template', { templateId: templateId || null })
    if (existing.webContents.isLoading()) existing.webContents.once('did-finish-load', pushTemplate)
    else pushTemplate()
    return { success: true, focused: true }
  }

  const templateQuery = templateId ? `&template=${encodeURIComponent(templateId)}` : ''
  createWindow(
    `#/outline-canvas?work=${encodeURIComponent(workId)}${templateQuery}`,
    `${workTitle || '作品'} · 大纲画布`,
    workId,
    'canvas'
  )
  return { success: true, focused: false }
})

// ==================== 对话框与安全存储用的基础依赖 ====================

const fs = require('fs').promises
const { dialog } = require('electron')

/**
 * 自绘标题栏上的「菜单」按钮（Windows/Linux）：把应用菜单当上下文菜单弹出来。
 *
 * 为什么需要它：`titleBarStyle: 'hidden'` 之后，Windows 上那条原生菜单栏没有位置了，
 * 而「语言 / 关于」这些入口只在菜单里 —— 不搬过来，它们就只剩快捷键能到达。
 * macOS 不调：那边的菜单本来就是屏幕顶端的全局菜单栏，一直在。
 */
ipcMain.handle('menu:popup', (event) => {
  const win = BrowserWindow.fromWebContents(event.sender)
  const menu = Menu.getApplicationMenu()
  if (!win || !menu) return { success: false }
  menu.popup({ window: win })
  return { success: true }
})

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

// ==================== 认证会话（safeStorage 加密 + 主进程统一刷新）====================
// refresh token 明文不进 localStorage，由主进程加密持久化到用户数据目录，
// 渲染进程只能通过 IPC 存取，XSS 无法窃取明文。
//
// ⚠️ **刷新只在这里做一次**（全局 single-flight）。曾经是每个渲染进程各刷各的：
// 编辑台、画布窗口、每个作品窗口各有一个 `isRefreshing`，却共用同一个 refresh token 文件。
// 两个窗口同时恢复会话时，第一个轮换成功、第二个拿旧令牌被后端判成 reuse detection
// （整族吊销），而第二个那个 401 还会 `clear()` 掉第一个刚写好的新令牌 ——
// 表现就是"更新/重开之后所有窗口一起掉登录"。
//
// access token 在这里留一份**缓存**：新窗口、页面重载时先复用它，不到临期不轮换。
// 于是"打开画布窗口"不再等于"再刷一次令牌"，也不会与别的窗口撞车。
//
// 认证服务地址：渲染进程那份来自 `VITE_AUTH_API_BASE_URL`（Vite 在构建时内联），
// 主进程读不到它，所以这里给同一个缺省值，并允许用 `AUTH_API_BASE_URL` 覆盖。
const AUTH_API_BASE_URL = (process.env.AUTH_API_BASE_URL || 'https://auth.cosvast.com').replace(/\/+$/, '')
/** 提前多久算"临期"（access token 有效期 60 分钟）。 */
const ACCESS_TOKEN_MARGIN_MS = 5 * 60 * 1000

const refreshTokenFile = () => path.join(app.getPath('userData'), 'auth', 'refresh_token.bin')

/** 写盘：登录、轮换、退出三处共用（轮换直接走这里，不经过 IPC，免得清掉刚缓存的令牌）。 */
async function writeRefreshToken(token) {
  const filePath = refreshTokenFile()
  await fs.mkdir(path.dirname(filePath), { recursive: true })
  if (!token) {
    await fs.writeFile(filePath, Buffer.alloc(0))
    return
  }
  if (safeStorage.isEncryptionAvailable()) {
    await fs.writeFile(filePath, safeStorage.encryptString(token))
  } else {
    // Linux 无 keyring 等场景降级为明文（仍在用户私有目录，优于 localStorage）
    await fs.writeFile(filePath, Buffer.from(token, 'utf8'))
  }
}

/**
 * 所有写盘排成一条链；读之前先等这条链落完。
 *
 * 挡的是一个很窄但真会发生的窗口：刚登录时 `setAuth` 先发起"保存 refresh token"，
 * 紧接着（同一轮渲染）定时器就可能发起"恢复会话"；如果读跑在写前面，
 * 读到的会是**上一个账号**的令牌 —— 那不只是掉登录，是串号。
 */
let persistInFlight = Promise.resolve()

function queueWrite(token) {
  const next = persistInFlight.catch(() => {}).then(() => writeRefreshToken(token))
  persistInFlight = next
  return next
}

/**
 * 登录 / 退出都会 +1。刷新途中若被换代，这一次结果就作废 ——
 * 否则"退出登录"刚清完盘，一个还在路上的刷新会把新令牌又写回来，下次启动就幽灵登录。
 */
let sessionGeneration = 0

/**
 * 读盘。**三种结果，不是"有/没有"两种**：
 * · 文件不存在 / 是空的 ⇒ `{ token: null }`（从没登录过）；
 * · 解不开 ⇒ `{ token: null, reason: 'undecryptable' }`（macOS 上签名或包名变过、
 *   或上一次是无 keyring 时写的明文）—— 这一种**必须**能和"没登过"分开，
 *   否则界面上只有一句"请重新登录"，而真正的原因每次更新都会再犯。
 */
async function readRefreshToken() {
  let data
  try {
    data = await fs.readFile(refreshTokenFile())
  } catch (error) {
    if (error.code === 'ENOENT') return { token: null }
    return { token: null, reason: 'unreadable', message: error.message }
  }
  if (!data || data.length === 0) return { token: null }
  try {
    const token = safeStorage.isEncryptionAvailable()
      ? safeStorage.decryptString(data)
      : data.toString('utf8')
    return token ? { token } : { token: null }
  } catch (error) {
    return { token: null, reason: 'undecryptable', message: error.message }
  }
}

/** 主进程里最近一次刷新拿到的 access token（只在这个进程的内存里，不落盘）。 */
let sessionCache = { accessToken: null, expiresAt: 0, user: null }
/** 进行中的那一次刷新：并发来问的窗口共用它（这就是跨窗口的 single-flight）。 */
let refreshInFlight = null

/** access token 的到期时刻：优先读 JWT 的 `exp`，读不到按 50 分钟算。 */
function accessTokenExpiry(token) {
  try {
    const payload = JSON.parse(Buffer.from(String(token).split('.')[1], 'base64url').toString('utf8'))
    if (typeof payload.exp === 'number') return payload.exp * 1000
  } catch {
    /* 不是标准 JWT：走下面的兜底 */
  }
  return Date.now() + 50 * 60 * 1000
}

/**
 * 一个最小的 JSON POST。
 *
 * 用 Electron 的 `net.fetch` 而不是 Node 的全局 `fetch`/`https.request`：
 * 它走 Chromium 的网络栈，**系统代理**（Clash/公司代理那类）与证书策略都和渲染进程一致；
 * Node 那一套默认不认系统代理，会让"开着代理才连得上认证服务"的用户在更新后掉登录。
 * 开发期的过期证书由上面那条 `setCertificateVerifyProc` 放行。
 */
async function postJson(urlString, body) {
  const response = await net.fetch(urlString, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(20000),
  })
  const text = await response.text()
  let json = null
  try {
    json = text ? JSON.parse(text) : null
  } catch {
    /* 非 JSON：交给调用方按状态码说一句 */
  }
  return { status: response.status, json, text }
}

/** 真去刷一次（不查缓存）。失败也说得出是哪一种失败。 */
async function performRefresh() {
  // 先等盘上那一次写落完（见 `queueWrite`），否则可能读到上一个账号的令牌
  await persistInFlight.catch(() => {})
  const generation = sessionGeneration
  const read = await readRefreshToken()
  if (!read.token) {
    return { ok: false, reason: read.reason || 'missing', message: read.message }
  }

  let response
  try {
    response = await postJson(`${AUTH_API_BASE_URL}/api/auth/refresh`, { refresh_token: read.token })
  } catch (error) {
    return { ok: false, reason: 'network', message: error.message }
  }

  // 刷新途中有人登录/退出：这一次的结果不属于当前会话，一个字节都不许落地
  if (generation !== sessionGeneration) {
    return { ok: false, reason: 'cancelled', message: '会话在刷新途中被重新登录或退出' }
  }

  const body = response.json || {}
  if (response.status < 200 || response.status >= 300) {
    return {
      ok: false,
      reason: 'rejected',
      status: response.status,
      message: body.detail || body.message || body.error || `刷新失败（HTTP ${response.status}）`,
    }
  }

  const data = body.data || body
  const accessToken = data.access_token
  if (!accessToken) {
    return { ok: false, reason: 'malformed', message: '刷新响应里没有 access_token' }
  }

  // rotation：新 refresh token 必须写回（旧的那一枚在服务端已经作废）
  if (data.refresh_token) {
    try {
      await queueWrite(data.refresh_token)
    } catch (error) {
      console.warn('[auth] 新的 refresh token 没写进盘（这一次仍可用，下次启动要重新登录）:', error.message)
    }
  }

  sessionCache = {
    accessToken,
    expiresAt: accessTokenExpiry(accessToken),
    user: data.user || null,
  }
  return { ok: true, accessToken, user: sessionCache.user }
}

/**
 * 恢复/续期：临期才算真刷新，其余情况直接给缓存。
 * 并发的调用（不管来自几个窗口）共用同一个 promise。
 *
 * `force` = 手上这枚 access token 已被服务端拒了（401），缓存救不了，必须真轮换。
 * 但"正在刷"的时候仍然join 那一次，不许因为 force 而多转一次。
 */
async function refreshSession(force = false) {
  if (!force && sessionCache.accessToken && Date.now() < sessionCache.expiresAt - ACCESS_TOKEN_MARGIN_MS) {
    return { ok: true, accessToken: sessionCache.accessToken, user: sessionCache.user, cached: true }
  }
  if (!refreshInFlight) {
    refreshInFlight = performRefresh()
      .then((result) => {
        if (result.ok) {
          console.log('[auth] 会话已刷新（主进程统一轮换）')
        } else {
          console.warn('[auth] 会话刷新失败:', result.reason, result.status || '', result.message || '')
        }
        return result
      })
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

ipcMain.handle('auth:saveRefreshToken', async (_event, token) => {
  try {
    sessionGeneration += 1
    await queueWrite(token)
    // 登录/换人：旧缓存立刻作废，下一次要按新令牌刷
    sessionCache = { accessToken: null, expiresAt: 0, user: null }
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

ipcMain.handle('auth:getRefreshToken', async () => {
  const read = await readRefreshToken()
  return {
    success: !read.reason,
    token: read.token,
    reason: read.reason,
    error: read.message,
  }
})

ipcMain.handle('auth:clearRefreshToken', async () => {
  try {
    sessionGeneration += 1
    await queueWrite(null)
    sessionCache = { accessToken: null, expiresAt: 0, user: null }
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

/** 渲染进程**只**调这一个来拿 access token；它看不到 refresh token 的明文。 */
ipcMain.handle('auth:refreshSession', async (_event, force) => refreshSession(!!force))

// 打开系统浏览器（设备授权登录用）
ipcMain.handle('shell:openExternal', async (_event, url) => {
  try {
    await shell.openExternal(url)
    return { success: true }
  } catch (error) {
    return { success: false, error: error.message }
  }
})

