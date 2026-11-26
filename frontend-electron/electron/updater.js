// 自动更新（electron-updater）
//
// 为什么要有这一格：交付的形状是「GitHub Actions 打包装机 → 产物传到匿名可读的下载源」，
// 而没有 updater 时，"用户直接下载使用"只在那一次下载里成立——下一次修了 bug，
// 老用户手里那份包不会自己变新，而我们对外说"更新即可拿到"就成了假话。
//
// 三条例子在文件里各自钉着，改的时候请一起改判据（`backend/tests/test_windows_delivery.py` R 组）：
//
// ① **只在打包态跑**。`electron-updater` 读的是打包时由 electron-builder 生成的
//    `resources/app-update.yml`（它的产地是 package.json 的 `build.publish`，见下）。
//    开发态没有那份文件 ⇒ 一调就抛，症状是"dev 启动就红"，而红会被当成 updater 本身的错。
//    所以这里第一行就 `isDev` 拦住。
//
// ② **更新源不许在这里写第二遍**。那个地址的产地只有一个：`package.json` 的
//    `build.publish`（今天是 provider generic + url）。electron-builder 把它抄进
//    `app-update.yml`，electron-updater 读那份文件。
//    在这里再 `setFeedURL` 一次就是第二个家——将来换下载源时改一处忘一处，
//    而"忘了的那一处"永远是被抄的那份（本仓那条律）。
//    这个文件里因此不许出现**任何**对外地址、域名或桶名（R 组按这条判）。
//
// ③ **装新版之前必须先停后端**。包里躺着 `resources/backend/novelai-backend.exe`
//    （`extraResources` 按目录打包，见 package.json），它是个**正在运行的进程**。
//    Windows 上文件被占用时 NSIS 的安装器会失败在半途，留下一个半新半旧的目录——
//    那种状态比"没更新上"贵得多：下一次启动它可能既跑不了新版也回不去旧版。
//    所以 `quitAndInstall()` 之前一定要先拿到 `stopBackend` 这条命令的执行结果，
//    而不是指望 `before-quit`（那条是兜底，不是主路径：见 main.js 的 `app.on('before-quit')`）。
//
// 下载失败/检查失败**只记日志，不打扰作者**：更新是一条旁路，它坏不许把写作这条路一起带崩。
//
// ④ **先问再下**（`autoDownload = false`）。后台静默拉整包等于在作者不知情时占带宽与磁盘，
//    而"装不装"更该由他决定；所以整条链是：发现新版 → 弹窗说明版本与更新摘要 →
//    作者点「下载并安装」才 `downloadUpdate()` → 下载完再问一次是否重启安装。
//    选「稍后」只记下这一版，本次运行不再重复打扰（下次启动再问）。
//
// ⑤ **两条"更新不了"的路要当场说出来，而不是让作者点了没反应**：
//    · 便携版（portable）没有安装目录，electron-updater 根本装不上 ⇒ 不挂检查，状态给
//      `unsupported`，入口按钮直接变成"去官网下载"；
//    · 未签名/签名不一致的包在 macOS 上会被 Squirrel 拒绝 ⇒ 把错误翻成一句人话，并把入口
//      同样指向下载页。以前这两条只会 `console.warn` 到用户机器的日志里，等于没有。
//
// ⑥ **标题栏那个入口要的是"状态"，不是"再弹一次框"**：本模块对外只暴露三样——
//    `getUpdaterState()` / `checkForUpdates()` / `installUpdate()`，渲染进程按 `action`
//    决定点下去该检查、该安装、还是该去下载页。状态的产地只在这里，界面不解析文案。
//
// ⑦ **下载中断分两层处理，不自己写 HTTP 下载器**：
//    · **跨次运行的差分**靠 electron-builder 的 `*.blockmap`。mac 与 win 两边都会先试
//      `differentialDownloadInstaller`，拿不到上一次那份缓存包才整包重下
//      （MacUpdater.js:101-103，退路写在 :95-96）——别以为 zip 就没有差分。
//      前提是下载源**真的带上了 blockmap**：`ci-r2-publish.mjs` 按 `latest*.yml` 里那些
//      `blockMapSize` 逐个要求实到，缺一个就红（不许手拼产物那条律在新介质上的形式）。
//    · **同一次运行内的网络闪断**：electron-updater 自己不重试，所以下面用
//      `downloadWithRetry` 做两次退避重试。⚠️ 重试是**整包重来**，不是接着上次那些字节——
//      库每次下载前都会 `removeFileIfAny()` 把 pending 清掉（AppUpdater.js:617-624 →
//      `DownloadedUpdateHelper.clear()`）。所以进度必须归零，否则界面念的是上一次的 87%。
//    · 不做的事：不自己实现 Range 请求与进度持久化。那等于重写一遍差分下载器，
//      而它要处理的边界（代理、重定向、块校验）这里一个都省不掉。

const { app, dialog, BrowserWindow } = require('electron')
const { autoUpdater } = require('electron-updater')
const fs = require('fs')
const path = require('path')
const { isDev } = require('./runtime')
const locale = require('./locale')
// 下载页的产地仍是 package.json（`homepage`），不在这里写死域名：换了官网只改那一处
const { homepage } = require('../package.json')

// 检查节奏：启动后推迟一会儿再查（不占冷启动那几秒），之后每隔一天查一次。
const FIRST_CHECK_DELAY_MS = 15_000
const RECHECK_EVERY_MS = 24 * 60 * 60 * 1000

let started = false
let promptShown = false
//: 作者点过「稍后」的那一版：本次运行不再为它弹第二次，但仍会在下一次启动再问。
let dismissedVersion = null
/** startAutoUpdate 传进来的宿主钩子（停后端、取父窗口），由这里保存供手动检查复用。 */
let hooks = null

/** 标题栏入口读的就是这一份。`action` 让界面不必解析文案去猜"点下去该做什么"。 */
const state = {
  status: 'idle',
  version: '',
  percent: 0,
  message: '',
  action: 'check',
  currentVersion: '',
  downloadUrl: homepage || '',
}

function snapshot() {
  return { ...state }
}

/** 状态一改就推给所有窗口；入口按钮据此变色/转圈，不需要额外问一次。 */
function setState(patch) {
  Object.assign(state, patch)
  const payload = snapshot()
  for (const win of BrowserWindow.getAllWindows()) {
    if (!win.isDestroyed()) {
      try {
        win.webContents.send('updater:state', payload)
      } catch (error) {
        // 窗口正在销毁：这一帧丢了没关系，下一次打开设置会走 getState 拿全量
      }
    }
  }
}

function getUpdaterState() {
  if (!state.currentVersion) state.currentVersion = app.getVersion()
  return snapshot()
}

/** 更新摘要收成对话框能读的一段纯文本。
 *  摘要的产地随介质变过：GitHub provider 时它是那条 Release 的正文，
 *  generic 下载源时它是 `latest*.yml` 里的 `notes` 字段（今天没写 ⇒ 空）。
 *  空是一段正常读数（下面按它有无决定文案），所以这里只负责"有就洗干净"，
 *  不负责编一句出来——为了对话框好看而造一段更新说明，正是本仓那条"对外不许说假话"。 */
function releaseNotesText(notes) {
  const raw = Array.isArray(notes)
    ? notes.map((item) => (item && item.note) || '').join('\n')
    : notes || ''
  const text = String(raw)
    .replace(/<[^>]+>/g, '')
    .replace(/[#*_>`~]/g, '')
    .replace(/\r/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  return text.length > 500 ? `${text.slice(0, 500)}…` : text
}

/** 把字节数说成人话：作者要的是"还差多少"，不是 1073741824。 */
function formatBytes(bytes) {
  const value = Number(bytes)
  if (!Number.isFinite(value) || value <= 0) return ''
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(1)} GB`
  return `${Math.max(1, Math.round(value / 1024 ** 2))} MB`
}

/**
 * 往上找到第一个真的存在的目录。
 *
 * 为什么要这一层：`statfs` 问的是**路径所在的那块卷**，而路径不存在时它会直接抛。
 * 第一次更新之前 `<缓存根>/pending` 根本还没建出来（库是在下载那一刻才 `mkdir`），
 * 于是"先问磁盘"会在最需要它的时候退化成"什么都没问"。根目录还没建 ≠ 这块卷没有余量。
 * 顺着父目录走到第一个存在的，问到的就是同一块卷。
 */
function nearestExistingPath(target) {
  const fallback = app.getPath('userData')
  let current = target && path.isAbsolute(target) ? path.normalize(target) : ''
  while (current && current !== path.parse(current).root) {
    try {
      if (fs.existsSync(current)) return current
    } catch {
      break
    }
    current = path.dirname(current)
  }
  return fallback
}

/**
 * 这次更新要落盘多少字节。拿不到 `size` 就不猜（预检退回"不拦"）。
 *
 * ⚠️ **只算这一台机器会下的那一个文件**，不许把 `files` 全加起来。`latest-mac.yml` 里
 * 同时挂着 zip 与 dmg，win 那份同时挂着 setup 与 portable（`files` 是"这个 channel 的
 * 全部产物"，不是"这次要下的东西"），而库每平台只取一个：MacUpdater 用
 * `findFile(files, "zip", ["pkg", "dmg"])`，NsisUpdater 用 `findFile(files, "exe")`。
 * 全加起来报出的数字恰好是真实下载量的 2 倍，再乘预检那个 ×2 ⇒ 要 4 倍，
 * 结果是余量本来够的人被一句"磁盘空间不够，这次没下载"拦在门外，
 * 而那句是假的 —— 我们没下过，也没试过。
 */
function updateDownloadSize(info) {
  const files = Array.isArray(info && info.files) ? info.files : []
  // 与库同一条挑选规则：按本机要用的扩展名取，取不到再退到"任何一个正数"
  const preferred =
    process.platform === 'darwin' ? ['.zip']
      : process.platform === 'win32' ? ['.exe']
        : ['.appimage', '.deb', '.tar.gz', '.zip']
  const sizeOf = (file) => {
    const size = Number(file && file.size)
    return Number.isFinite(size) && size > 0 ? size : 0
  }
  const urlOf = (file) => String((file && (file.url || file.path)) || '').toLowerCase()

  for (const suffix of preferred) {
    const hit = files.find((file) => urlOf(file).endsWith(suffix))
    if (hit) {
      const size = sizeOf(hit)
      if (size) return size
    }
  }
  // 认不出扩展名（generic 下载源上改了 artifactName、或索引里那条 url 没有后缀）：
  // 退回**最大那一个**而不是求和，
  // 因为一次下载只会下一个文件，求和一定是高估
  return files.reduce((max, file) => Math.max(max, sizeOf(file)), 0) || null
}

/**
 * 下载前先问磁盘：装完要同时留新旧两份，所以按"下载体积 × 2"要空间。
 *
 * 话术按作者读到的顺序写：**这次要多少 → 现在还剩多少 → 还差多少 → 下一步做什么**。
 * 只说"空间不足"等于让他自己去算，而那正是他刚点"下载并安装"时以为已经解决的事。
 */
async function ensureDiskSpace(info) {
  const size = updateDownloadSize(info)
  if (!size) return true

  let free = null
  try {
    // ⚠️ 探的是**这次真的会落盘的那块卷**，不是 `userData`。更新包住在
    // `<缓存根>/pending`（Windows = `%LOCALAPPDATA%`，mac = `~/Library/Caches`），
    // 而 `userData` 在 Windows 是 `%APPDATA%`（Roaming）——那一头可以被域策略重定向到
    // 网络盘或设配额（本仓在 `backend-manager.js` 里就为"Roaming 可能只读"记过一条）。
    // 探错了卷有两种假：网络盘余量为 0 ⇒ 拦住本来装得下的更新；本地盘满了 ⇒ 放过然后
    // 在下载到一半时 ENOSPC。取缓存根最近的那个**已存在**的父目录来问。
    const probe = nearestExistingPath(hooks && hooks.getCacheRoot ? hooks.getCacheRoot() : '')
    const stats = await fs.promises.statfs(probe)
    free = stats.bavail * stats.bsize
  } catch (error) {
    // 问不到磁盘就不拦：真不够时下载会失败，那边还有一次 ENOSPC 的翻译
    return true
  }

  // 一份下载 + 一份缓存副本 + 一份解出来的新版。**mac 尤其不止两倍**：库在下完之后
  // 会把整包再抄一份到缓存根供下次差分（MacUpdater.js:111-112），Squirrel 随后还要把
  // zip 解成一整只新版 .app。按两倍估会放行一次注定写到一半 ENOSPC 的下载 ——
  // 而"预检说够、下到一半说不够"比预检严一点代价大得多（流量、半截包、作者的耐心）。
  const required = size * (process.platform === 'linux' ? 2 : 3)
  if (free >= required) return true

  const message =
    `这次更新要下载 ${formatBytes(size)}，安装时还要再占一份，至少得空出 ${formatBytes(required)}；` +
    `现在只剩 ${formatBytes(free)}。`
  console.warn(`⚠️ 磁盘空间不够，本次不下载：需要 ${required} 字节，可用 ${free} 字节`)
  setState({ status: 'error', message, action: 'check' })
  await showMessage({
    type: 'warning',
    buttons: ['知道了'],
    title: '磁盘空间不够，这次没下载',
    message,
    detail:
      `再腾出 ${formatBytes(required - free)} 就能更新。清理一下磁盘，` +
      '然后点标题栏那枚更新图标重试。\n\n这一次没有开始下载，不会留下半截文件。',
    noLink: true,
  })
  return false
}

/**
 * 把 electron-updater 的错误翻成"入口上能显示的一句话 + 该做什么"。
 *
 * 这两类必须分开：**签名**这一类自动更新永远修不好，只能去下载；网络这一类等一会就好。
 * 合成一句"更新失败"会让作者反复点同一个不会成功的按钮。
 */
function humanizeError(error) {
  const raw = String((error && error.message) || error || '')
  const low = raw.toLowerCase()
  if (low.includes('code signature') || low.includes('signature') || low.includes('not signed')) {
    return {
      message: '这个安装包没有签名（或新旧签名不一致），系统不允许自动更新。请到官网下载新版安装包。',
      action: 'download',
    }
  }
  if (
    low.includes('net::') ||
    low.includes('enotfound') ||
    low.includes('etimedout') ||
    low.includes('econn') ||
    low.includes('timeout')
  ) {
    return { message: '连不上更新服务器（可能是网络或代理）。稍后再试一次。', action: 'check' }
  }
  if (low.includes('enospc') || low.includes('no space')) {
    return { message: '磁盘满了，更新包没下下来。清理一些空间后再点更新。', action: 'check' }
  }
  return { message: `更新出错了：${raw.slice(0, 160)}`, action: 'check' }
}

function parentWindow() {
  return hooks && hooks.getParentWindow ? hooks.getParentWindow() : undefined
}

function clearProgress() {
  const win = parentWindow()
  if (win && !win.isDestroyed()) win.setProgressBar(-1)
}

async function showMessage(options) {
  try {
    return await dialog.showMessageBox(parentWindow(), options)
  } catch (error) {
    console.warn('⚠️ 更新提示没弹出来：', (error && error.message) || error)
    return null
  }
}

//: 同一次运行内的下载重试次数。见下面 `downloadWithRetry` 那条：库在失败时清空 pending，
// 所以这几次重试**每次都从 0 开始**，不是续传。
const DOWNLOAD_RETRIES = 2

async function downloadWithRetry() {
  let attempt = 0
  for (;;) {
    try {
      await autoUpdater.downloadUpdate()
      return
    } catch (error) {
      if (attempt >= DOWNLOAD_RETRIES) throw error
      attempt += 1
      console.warn(`⚠️ 更新包下载中断，第 ${attempt} 次重试：`, (error && error.message) || error)
      // ⚠️ `percent` 必须归零：`updaterLook('downloading')` 念的是"正在下载更新 {percent}%"，
      // 不复位就会在重下之后仍然显示上一次那个 87%，作者以为快好了，其实在从 0 开始。
      setState({
        status: 'downloading',
        percent: 0,
        message: `下载中断，正在重试（${attempt}/${DOWNLOAD_RETRIES}，从头开始下载）…`,
        action: 'none',
      })
      await new Promise((resolve) => setTimeout(resolve, 1500 * attempt))
    }
  }
}

// ④：先问再下。作者点头之前一个字节都不落盘。
async function askAndDownload(info) {
  if (dismissedVersion === info.version) {
    console.log(`🔁 新版本 ${info.version} 本次已选过「稍后」，不再重复提示`)
    setState({ status: 'idle', version: '', action: 'check' })
    return
  }
  // 先问磁盘再弹"下载并安装"：不能用一颗必然失败的按钮去换作者的期待
  if (!(await ensureDiskSpace(info))) return
  const notes = releaseNotesText(info.releaseNotes)
  console.log(`🔁 发现新版本 ${info.version}，等待作者确认是否下载`)

  const answer = await showMessage({
    type: 'info',
    buttons: ['下载并安装', '稍后'],
    defaultId: 0,
    cancelId: 1,
    title: `发现新版本 ${info.version}`,
    message: `当前版本 ${app.getVersion()}，新版本 ${info.version} 可用。`,
    detail: (notes ? `${notes}\n\n` : '') + '下载完成后会再问一次是否重启安装。',
    noLink: true,
  })
  if (!answer) {
    // 框没弹出来（`showMessage` 抛错时给 null）。状态停在 `available` 是有下文的：
    // 标题栏那颗按钮在 `available` 档是**置灰**的，而定时检查又不会重问同一个版本
    // （`BUSY_OR_SETTLED`），于是这一次运行再也没有任何出口，只能重启应用。
    // 退回可点的 idle 是唯一不自相矛盾的说法：作者随时能自己点一次。
    console.warn('⚠️ 更新提示框没能弹出，这一轮当作没提示')
    setState({ status: 'idle', version: '', action: 'check' })
    return
  }

  if (answer.response === 1) {
    dismissedVersion = info.version
    console.log(`⏭️ 作者选择稍后（${info.version}），本次运行不再提示`)
    setState({ status: 'idle', version: '', action: 'check' })
    return
  }

  try {
    await downloadWithRetry()
  } catch (error) {
    console.warn('⚠️ 更新包下载失败（不影响使用）：', (error && error.message) || error)
    const verdict = humanizeError(error)
    setState({ status: 'error', message: verdict.message, action: verdict.action })
  }
}

/**
 * 下载完成后那一次确认。提取成函数是因为入口按钮也要能重新唤起它
 * （作者关掉对话框之后仍然可以从标题栏点"重启以完成更新"）。
 */
async function promptInstall(info) {
  if (promptShown) return
  promptShown = true
  const version = (info && info.version) || state.version || ''
  const answer = await showMessage({
    type: 'info',
    buttons: ['立即重启并更新', '稍后'],
    defaultId: 0,
    cancelId: 1,
    title: `${locale.dict().appName} ${version} 已下载`,
    message: `新版本 ${version} 已准备好。`,
    // ⚠️ 这一句不能说"退出时更新"：那个动作我们做不到，做到它的只有 electron-updater
    // 自己注册的退出钩子，而**那个钩子只在下载完成那一刻按当时的 `autoInstallOnAppQuit`
    // 决定装不装**（BaseUpdater.js:69-73：旗子是 false 就直接 return，不补注册）。
    // 我们把旗子设为 false（文件头 ④：不许在作者写东西时让机器自己重启），下载完再把
    // 它改成 true 只是一次对库的内部状态赋值 —— Windows 上没人再读它，mac 上 MacUpdater
    // 根本不走 `addQuitHandler` 这条路。于是那一档在两端都是假的：作者按对话框的承诺
    // 关掉应用，下次启动仍是旧版本。真实的形状是"包已经就绪，随时从那枚入口按钮装"，
    // 而入口按钮在 `downloaded` 这一档本来就是可点的（`updaterLook`），不需要新写一套
    // 退出期生命周期去兑一个本来就没有的承诺。
    detail: '更新会重启应用。正在编辑的内容请先保存——已自动落盘的部分不会丢。\n'
      + '选「稍后」不会丢东西：新版本已经下好，随时可以点标题栏那枚更新图标装它。',
    noLink: true,
  })
  if (!answer) return

  if (answer.response === 1) {
    // "稍后"= 本次不装，但**状态留在 `downloaded`**：标题栏那枚入口由此继续是
    // "点此重启安装"（`action: 'install'`），作者随时能回来装。不改旗子（理由见上面那段）。
    console.log(`⏭️ 作者选择稍后安装（${version}），入口保持"可安装"`)
    return
  }
  await stopBackendAndInstall(version)
}

/** ③：作者点头之后，**先停后端，再让安装器动文件**。顺序反了就是半新半旧。 */
async function stopBackendAndInstall(version) {
  const verdict = hooks && hooks.stopBackend ? await hooks.stopBackend() : null
  if (verdict && verdict.stopped === false) {
    console.warn(`⚠️ 后端没确认退出（${verdict.reason}），本次不安装更新`)
    await showMessage({
      type: 'warning',
      buttons: ['知道了'],
      title: '更新暂未安装',
      message: '后台服务没能正常退出，这次没有安装新版本。',
      detail: `原因：${verdict.reason}。\n\n已下载的更新包还在，重启应用后再选"立即重启并更新"即可。`,
      noLink: true,
    })
    setState({ status: 'downloaded', version, action: 'install', message: '后台服务没能退出，这次没有安装。' })
    return
  }
  autoUpdater.quitAndInstall(true, true)
}

/**
 * 走一次检查。`manual` 只决定"已是最新"要不要弹给作者。
 *
 * ⚠️ 定时那一条 (`check(false)`) 走的是这里，**绕过了 `checkForUpdates()` 的入口守卫**，
 * 所以"现在能不能开始一次检查"必须在这一层自己判。上一版没有：每一天的那一跳会
 *
 * · 把已经下好待装的 `downloaded` 压成 `checking` ⇒ 入口变灰（`updaterLook`），作者眼看
 *   着能点的"重启安装"没了，而那 300 MB 的包还躺在 pending 里；
 * · 在一次 `downloading` 中间重开检查 ⇒ 再弹一次"发现新版本 / 下载并安装"。
 *
 * 这几档都是**已经有结论**的状态：定时检查换不来新信息（同一个版本），所以直接跳过。
 * `available` 也在其列 —— 那一版还等着作者点头，不必替他重问一次。
 */
const BUSY_OR_SETTLED = new Set(['checking', 'downloading', 'downloaded', 'available'])

function check(manual) {
  if (!manual && BUSY_OR_SETTLED.has(state.status)) return
  setState({ status: 'checking', message: '', action: 'none' })
  // 一轮检查收尾后叫宿主回收一次陈年更新包。**为什么不在启动路上直接扫**：
  // 那一刻 `getUpdaterState()` 恒是 idle，"正在下/等着装"那层内存保护形同不存在，
  // 而库要跑完这一轮才会把上一次下好的那包重新认回来 —— 提前扫等于把作者的「稍后」
  // 变成第八天的整包重下（磁盘上那份 `pending/update-info.json` 还另有一道兜底）。
  const settled = () => {
    if (hooks && hooks.onSettled) {
      try {
        hooks.onSettled()
      } catch (error) {
        console.warn('⚠️ 更新缓存回收失败（不影响更新本身）：', (error && error.message) || error)
      }
    }
  }
  Promise.resolve(autoUpdater.checkForUpdates())
    .then((result) => {
      // 手动检查时 `checkForUpdates` 的返回值里带着"有没有新版"，但事件也会来，
      // 两处都改状态会互相覆盖；这里什么都不做，只兜住 rejection。
      settled()
      return result
    })
    .catch((error) => {
      console.warn('⚠️ 检查更新抛了：', (error && error.message) || error)
      const verdict = humanizeError(error)
      setState({ status: 'error', message: verdict.message, action: verdict.action })
      settled()
    })
  // 让事件回调知道"这一次是不是作者点的"，只有手动检查才弹"已是最新"
  manualCheck = !!manual
}

let manualCheck = false

/**
 * 手动检查：标题栏入口在 `status=idle/up-to-date/error` 时调它。
 *
 * 会清掉「稍后」的记忆——作者主动点了一次，说明他想再看到那一版；
 * 不清的话，他点了按钮而界面毫无反应，那正是这次改动要消灭的形状。
 *
 * ⚠️ 但这一切的前提是 `startAutoUpdate()` 已经跑过。那两行
 * `autoDownload = false` / `autoInstallOnAppQuit = false` 住在 `startAutoUpdate` 里，
 * 而它排在 `backendManager.waitForReady(10000)` **之后**（后端起不来还要等满 10 秒），
 * `ipcMain.handle('updater:check')` 却在模块加载期就挂上了。窗口在那之前已经创建完毕，
 * 作者完全可能在这段空窗里点一次 —— 那一刻 `autoDownload` 还是库默认的 `true`，
 * 于是**未经询问整包开下**（文件头 ④ 明令禁止的那件事），而监听器还没挂、
 * `update-available`/`download-progress` 全部没人接，界面停在 `checking` 转圈。
 * 所以这里认的是"这条路准备好了没有"，不是"作者点没点"。
 */
function checkForUpdates() {
  if (!started) return snapshot()
  if (state.status === 'checking' || state.status === 'downloading') return snapshot()
  dismissedVersion = null
  promptShown = false
  check(true)
  return snapshot()
}

/** 入口按钮在 `action=install` 时调它；其它状态退化成"检查一次"，避免误触发安装。 */
function installUpdate() {
  if (state.status === 'downloaded') {
    promptShown = false
    void promptInstall()
    return snapshot()
  }
  return checkForUpdates()
}

function startAutoUpdate(hostHooks) {
  hooks = hostHooks
  getUpdaterState()

  // ⑤：便携版没有安装目录，装不上。与其让作者点一次"检查更新"看到一句 Squirrel 的英文，
  // 不如进来就说清楚，并把入口指向下载页。
  if (process.env.PORTABLE_EXECUTABLE_DIR) {
    setState({
      status: 'unsupported',
      action: 'download',
      message: '便携版不能自动更新。想升级请下载安装版覆盖安装。',
    })
    return { enabled: false, reason: 'portable' }
  }

  if (isDev) {
    // ①：开发态直接退出，连监听都不挂。
    setState({ status: 'unsupported', action: 'none', message: '' })
    return { enabled: false, reason: 'dev' }
  }
  if (started) return { enabled: true }
  started = true

  // ④：发现新版只提示，不替作者下载；下载完也不自动重启（"作者正在写第 12 章时机器自己重启"）。
  autoUpdater.autoDownload = false
  autoUpdater.autoInstallOnAppQuit = false

  autoUpdater.on('error', (error) => {
    clearProgress()
    console.warn('⚠️ 自动更新这旁路出错了（不影响使用）：', (error && error.message) || error)
    const verdict = humanizeError(error)
    setState({ status: 'error', message: verdict.message, action: verdict.action })
  })

  // 下载中的进度画在任务栏/Dock 上：不额外弹一个会挡住写作的窗口。
  autoUpdater.on('download-progress', (progress) => {
    const win = parentWindow()
    if (win && !win.isDestroyed() && Number.isFinite(progress && progress.percent)) {
      win.setProgressBar(Math.min(1, Math.max(0, progress.percent / 100)))
    }
    const percent = Number.isFinite(progress && progress.percent)
      ? Math.min(100, Math.max(0, Math.round(progress.percent)))
      : 0
    setState({ status: 'downloading', percent, action: 'none' })
  })

  autoUpdater.on('update-available', (info) => {
    setState({ status: 'available', version: info.version, action: 'none' })
    void askAndDownload(info)
  })

  autoUpdater.on('update-not-available', () => {
    // 一天一次的静默检查，念出来是给日志看，不弹给作者；手动点的才需要一句反馈
    console.log('✅ 已是最新版本')
    setState({ status: 'up-to-date', version: '', action: 'check' })
    if (manualCheck) {
      void showMessage({
        type: 'info',
        buttons: ['好'],
        title: '已是最新版本',
        message: `当前版本 ${app.getVersion()} 已经是最新。`,
        noLink: true,
      })
    }
    manualCheck = false
  })

  autoUpdater.on('update-downloaded', (info) => {
    clearProgress()
    setState({ status: 'downloaded', version: info.version, action: 'install' })
    void promptInstall(info)
  })

  // 冷启动那几秒不去敲下载源（作者点开应用不是为了看更新框）。
  setTimeout(() => check(false), FIRST_CHECK_DELAY_MS)
  const timer = setInterval(() => check(false), RECHECK_EVERY_MS)
  timer.unref?.()

  return { enabled: true }
}

module.exports = {
  startAutoUpdate,
  getUpdaterState,
  checkForUpdates,
  installUpdate,
  // 字节→人话只有一个产地：主进程里要念数字的地方（回收日志）用它，别再抄一份单位表
  formatBytes,
}
