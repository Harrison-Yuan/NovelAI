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
//    所以这里第一行就 `app.isPackaged` 拦住。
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

const { app, dialog } = require('electron')
const { autoUpdater } = require('electron-updater')
const { isDev } = require('./runtime')
const locale = require('./locale')

// 检查节奏：启动后推迟一会儿再查（不占冷启动那几秒），之后每隔一天查一次。
const FIRST_CHECK_DELAY_MS = 15_000
const RECHECK_EVERY_MS = 24 * 60 * 60 * 1000

let started = false
let promptShown = false
//: 作者点过「稍后」的那一版：本次运行不再为它弹第二次，但仍会在下一次启动再问。
let dismissedVersion = null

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

/**
 * @param {{ stopBackend: () => Promise<void> | void, getParentWindow: () => import('electron').BrowserWindow | undefined }} hooks
 *   `stopBackend` 必须是**可等待**的那一条（装新版前的顺序靠它，不靠 best-effort 的退出钩子）。
 */
function startAutoUpdate(hooks) {
  if (isDev) {
    // ①：开发态直接退出，连监听都不挂。
    return { enabled: false }
  }
  if (started) return { enabled: true }
  started = true

  // ④：发现新版只提示，不替作者下载；下载完也不自动重启（"作者正在写第 12 章时机器自己重启"）。
  autoUpdater.autoDownload = false
  autoUpdater.autoInstallOnAppQuit = false

  const clearProgress = () => {
    const win = hooks.getParentWindow()
    if (win && !win.isDestroyed()) win.setProgressBar(-1)
  }

  autoUpdater.on('error', (error) => {
    clearProgress()
    console.warn('⚠️ 自动更新这旁路出错了（不影响使用）：', error?.message || error)
  })

  // 下载中的进度画在任务栏/Dock 上：不额外弹一个会挡住写作的窗口。
  autoUpdater.on('download-progress', (progress) => {
    const win = hooks.getParentWindow()
    if (win && !win.isDestroyed() && Number.isFinite(progress?.percent)) {
      win.setProgressBar(Math.min(1, Math.max(0, progress.percent / 100)))
    }
  })

  // ④：先问再下。作者点头之前一个字节都不落盘。
  const askAndDownload = async (info) => {
    if (dismissedVersion === info.version) {
      console.log(`🔁 新版本 ${info.version} 本次已选过「稍后」，不再重复提示`)
      return
    }
    const notes = releaseNotesText(info.releaseNotes)
    console.log(`🔁 发现新版本 ${info.version}，等待作者确认是否下载`)

    let response = 1
    try {
      const answer = await dialog.showMessageBox(hooks.getParentWindow(), {
        type: 'info',
        buttons: ['下载并安装', '稍后'],
        defaultId: 0,
        cancelId: 1,
        title: `发现新版本 ${info.version}`,
        message: `当前版本 ${app.getVersion()}，新版本 ${info.version} 可用。`,
        detail: (notes ? `${notes}\n\n` : '') + '下载完成后会再问一次是否重启安装。',
        noLink: true,
      })
      response = answer.response
    } catch (error) {
      console.warn('⚠️ 更新提示没弹出来：', error?.message || error)
      return
    }

    if (response === 1) {
      dismissedVersion = info.version
      console.log(`⏭️ 作者选择稍后（${info.version}），本次运行不再提示`)
      return
    }

    try {
      await autoUpdater.downloadUpdate()
    } catch (error) {
      console.warn('⚠️ 更新包下载失败（不影响使用）：', error?.message || error)
    }
  }

  autoUpdater.on('update-available', (info) => {
    void askAndDownload(info)
  })

  autoUpdater.on('update-not-available', () => {
    // 一天一次的静默检查，念出来是给日志看，不弹给作者
    console.log('✅ 已是最新版本')
  })

  autoUpdater.on('update-downloaded', (info) => {
    clearProgress()
    if (promptShown) return
    promptShown = true
    // ③：作者点头之后，**先停后端，再让安装器动文件**。顺序反了就是半新半旧。
    dialog
      .showMessageBox(hooks.getParentWindow(), {
        type: 'info',
        buttons: ['立即重启并更新', '稍后（退出时更新）'],
        defaultId: 0,
        cancelId: 1,
        title: `${locale.dict().appName} ${info.version} 已下载`,
        message: `新版本 ${info.version} 已准备好。`,
        detail: '更新会重启应用。正在编辑的内容请先保存——已自动落盘的部分不会丢。',
        noLink: true,
      })
      .then(async ({ response }) => {
        if (response === 1) {
          // "稍后"不等于"不装"：交给 electron-updater 在下次退出时装。
          // 那条路上停后端**不在这里再写一遍**——`main.js` 的 `app.on('before-quit')` 已经
          // 负责停后端，两处都停就是两个家（而"忘的那一处"永远是被抄的那份）。
          autoUpdater.autoInstallOnAppQuit = true
          return
        }
        // ③立即这条路必须显式停并**等到进程真退出**：`quitAndInstall` 走的退出序列里那个
        // 兜底钩子是 best-effort（它 catch 掉所有错误），而安装器只认"文件不被占用"这个事实。
        const verdict = await hooks.stopBackend()
        if (verdict && verdict.stopped === false) {
          // 后端没停下来就**不装**。半新半旧的安装目录比"这一版没更新上"贵得多：
          // 下一次启动可能既跑不了新版也回不去旧版，而那时没人知道是这次装的。
          console.warn(`⚠️ 后端没确认退出（${verdict.reason}），本次不安装更新`)
          await dialog.showMessageBox(hooks.getParentWindow(), {
            type: 'warning',
            buttons: ['知道了'],
            title: '更新暂未安装',
            message: '后台服务没能正常退出，这次没有安装新版本。',
            detail: `原因：${verdict.reason}。\n\n已下载的更新包还在，重启应用后再选"立即重启并更新"即可。`,
            noLink: true,
          })
          return
        }
        autoUpdater.quitAndInstall(true, true)
      })
      .catch((error) => console.warn('⚠️ 更新提示没弹出来：', error?.message || error))
  })

  const check = () => {
    // `checkForUpdates` 自己吞错误并走 'error' 事件，这里再兜一层防 unhandled rejection。
    Promise.resolve(autoUpdater.checkForUpdates()).catch((error) => {
      console.warn('⚠️ 检查更新抛了：', error?.message || error)
    })
  }

  // 冷启动那几秒不去敲发布面（作者点开应用不是为了看更新框）。
  setTimeout(check, FIRST_CHECK_DELAY_MS)
  const timer = setInterval(check, RECHECK_EVERY_MS)
  timer.unref?.()

  return { enabled: true }
}

module.exports = { startAutoUpdate }
