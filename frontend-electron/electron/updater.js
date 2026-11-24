// 自动更新（electron-updater）
//
// 为什么要有这一格：交付面已经改成「GitHub Actions 打包装机 → 公开发布仓挂产物」，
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
// ② **更新源不许在这里写第二遍**。owner/repo 的产地只有一个：`package.json` 的
//    `build.publish`。electron-builder 把它抄进 `app-update.yml`，electron-updater 读那份文件。
//    在这里再 `setFeedURL` 一次就是第二个家——将来改发布仓时改一处忘一处，
//    而"忘了的那一处"永远是被抄的那份（本仓那条律）。这个文件里因此不许出现任何仓库名。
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
//    · **跨次运行续传**靠 electron-builder 的 `*.blockmap` + 差分下载。electron-updater 会把
//      已经落盘的块留在 updater 的 pending 目录里，下一次检查同一个版本时只补缺的块，
//      而不是从零再拉一遍（mac 的 zip 没有差分，那一侧只能整包重下——这是格式决定的）。
//      前提是发布面**真的带上了 blockmap**：release.yml 里那条注释钉着"不许手拼产物"。
//    · **同一次运行内的网络闪断**：electron-updater 自己不重试，所以下面用
//      `downloadWithRetry` 做两次退避重试。重试复用的是同一份 pending 块，不是重新开始。
//    · 不做的事：不自己实现 Range 请求与进度持久化。那等于重写一遍差分下载器，
//      而它要处理的边界（代理、重定向、块校验）这里一个都省不掉。

const { app, dialog, BrowserWindow } = require('electron')
const { autoUpdater } = require('electron-updater')
const fs = require('fs')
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

/** 更新摘要收成对话框能读的一段纯文本（GitHub 生成的 notes 可能带 HTML / Markdown）。 */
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

/** 这次更新要落盘多少字节。拿不到 `size` 就不猜（预检退回"不拦"）。 */
function updateDownloadSize(info) {
  const files = Array.isArray(info && info.files) ? info.files : []
  let total = 0
  for (const file of files) {
    const size = Number(file && file.size)
    if (Number.isFinite(size) && size > 0) total += size
  }
  return total > 0 ? total : null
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
    const stats = await fs.promises.statfs(app.getPath('userData'))
    free = stats.bavail * stats.bsize
  } catch (error) {
    // 问不到磁盘就不拦：真不够时下载会失败，那边还有一次 ENOSPC 的翻译
    return true
  }

  const required = size * 2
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

//: 同一次运行内的下载重试次数。跨次运行的续传由差分下载负责（见文件头 ⑦）。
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
      setState({
        status: 'downloading',
        message: `下载中断，正在重试（${attempt}/${DOWNLOAD_RETRIES}）…`,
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
  if (!answer) return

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
    buttons: ['立即重启并更新', '稍后（退出时更新）'],
    defaultId: 0,
    cancelId: 1,
    title: `${locale.dict().appName} ${version} 已下载`,
    message: `新版本 ${version} 已准备好。`,
    detail: '更新会重启应用。正在编辑的内容请先保存——已自动落盘的部分不会丢。',
    noLink: true,
  })
  if (!answer) return

  if (answer.response === 1) {
    // "稍后"不等于"不装"：交给 electron-updater 在下次退出时装。
    // 那条路上停后端**不在这里再写一遍**——`main.js` 的 `app.on('before-quit')` 已经
    // 负责停后端，两处都停就是两个家（而"忘的那一处"永远是被抄的那份）。
    autoUpdater.autoInstallOnAppQuit = true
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

function check(manual) {
  setState({ status: 'checking', message: '', action: 'none' })
  Promise.resolve(autoUpdater.checkForUpdates())
    .then((result) => {
      // 手动检查时 `checkForUpdates` 的返回值里带着"有没有新版"，但事件也会来，
      // 两处都改状态会互相覆盖；这里什么都不做，只兜住 rejection。
      return result
    })
    .catch((error) => {
      console.warn('⚠️ 检查更新抛了：', (error && error.message) || error)
      const verdict = humanizeError(error)
      setState({ status: 'error', message: verdict.message, action: verdict.action })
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
 */
function checkForUpdates() {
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

  // 冷启动那几秒不去敲发布面（作者点开应用不是为了看更新框）。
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
}
