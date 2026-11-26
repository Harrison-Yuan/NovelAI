#!/usr/bin/env node
/**
 * 开发态的应用包（仅 macOS）—— 让程序坞里那只图标悬停时写着「神作」，而不是 Electron。
 *
 * 打包态的显示名由 electron-builder 写进 .app 的 Info.plist（`package.json` 的
 * `build.mac.extendInfo.CFBundleDisplayName`）；而 `pnpm dev` 跑的是
 * `node_modules/electron/dist/Electron.app` —— 那是一整只叫作 Electron 的应用包，
 * 系统读的正是包里的 CFBundleName / CFBundleDisplayName。
 *
 * Electron 没有改这个名字的 API：`app.setName()` 只改进程内部，官方文档原话是
 * "it does not affect the name that the OS uses"。所以只能在包这一层动手。
 *
 * 做法：把那只包复制到 `.dev-app/神作.app`，改掉 Info.plist 里那两个键，再从复制品启动。
 * **不碰 node_modules** —— pnpm 的 store 是硬链接共享的，就地改会污染所有用到这份
 * Electron 的项目。代价只在第一次（本机实测整只 Electron.app 复制出来 714MB）：
 * stamp 记着 Electron 版本与显示名，两者都没变就直接复用，
 * 任一变了下一次启动重做，并把改名留下的旧那份一并清掉。
 */
const fs = require('fs')
const path = require('path')
const { execFileSync } = require('child_process')

const APP_ROOT = path.resolve(__dirname, '..')
const CACHE_DIR = path.join(APP_ROOT, '.dev-app')
const STAMP_FILE = path.join(CACHE_DIR, 'stamp.json')

// 显示名不在这里另写一份：跟着打包配置走，两处才不会说法不一
const DISPLAY_NAME = require(path.join(APP_ROOT, 'package.json')).build.mac.extendInfo.CFBundleDisplayName

const BUNDLE_DIR = path.join(CACHE_DIR, `${DISPLAY_NAME}.app`)
const BUNDLE_EXE = path.join(BUNDLE_DIR, 'Contents', 'MacOS', 'Electron')

/** `require('electron')` 在 Node 里给出的是二进制的绝对路径 */
function sourceBundle() {
  const exe = require('electron')
  if (typeof exe !== 'string' || !exe.endsWith(path.join('Contents', 'MacOS', 'Electron'))) return null
  return path.resolve(path.dirname(exe), '..', '..')
}

function readStamp() {
  try {
    return JSON.parse(fs.readFileSync(STAMP_FILE, 'utf8'))
  } catch {
    return null
  }
}

/**
 * 确保 `.dev-app/神作.app` 存在，且与当前 Electron 版本、当前显示名一致。
 * @returns {string|null} 可直接 spawn 的二进制路径；非 macOS 或失败时 null（调用方回落到 Electron 自带）
 */
function ensureDevAppBundle() {
  if (process.platform !== 'darwin') return null

  const source = sourceBundle()
  if (!source) {
    console.warn('⚠️  开发态显示名：找不到 Electron.app，程序坞里仍会显示 Electron')
    return null
  }

  const stamp = {
    electronVersion: require('electron/package.json').version,
    displayName: DISPLAY_NAME,
    source,
  }
  const cached = readStamp()
  const reusable =
    cached &&
    cached.electronVersion === stamp.electronVersion &&
    cached.displayName === stamp.displayName &&
    cached.source === stamp.source &&
    fs.existsSync(BUNDLE_EXE)
  if (reusable) return BUNDLE_EXE

  try {
    console.log(`🎨 准备开发态应用包（首次要把整只 Electron.app 复制一份，本机实测 714MB）...`)
    fs.rmSync(BUNDLE_DIR, { recursive: true, force: true })
    fs.mkdirSync(CACHE_DIR, { recursive: true })
    // 改过一次显示名，旧名字那只包就再没人引用它了：`BUNDLE_DIR` 是按显示名算的，
    // 下一次的复制落在新名字上，旧的那份永远躺在 `.dev-app` 里，而这一族包
    // 只有本脚本会读 —— 删掉它们不可能是别人的东西（`.dev-app` 是本脚本私有的目录）。
    for (const entry of fs.readdirSync(CACHE_DIR, { withFileTypes: true })) {
      if (!entry.isDirectory() || !entry.name.endsWith('.app')) continue
      const stale = path.join(CACHE_DIR, entry.name)
      if (stale === BUNDLE_DIR) continue
      fs.rmSync(stale, { recursive: true, force: true })
      console.log(`🧹 清掉改名后留下的旧应用包：${entry.name}`)
    }
    // 用 /bin/cp -R 而不是 fs.cpSync：Electron.app 的 Frameworks 里全是符号链接，
    // cp -R 的保留方式与 macOS 自己的语义一致（已在 26.x 上实测可启动）
    execFileSync('/bin/cp', ['-R', source, BUNDLE_DIR])

    // CFBundleName 是程序坞 / 应用菜单上的名字；CFBundleDisplayName 是 Finder 里那个
    execFileSync('/usr/libexec/PlistBuddy', [
      '-c',
      `Set :CFBundleName ${DISPLAY_NAME}`,
      '-c',
      `Set :CFBundleDisplayName ${DISPLAY_NAME}`,
      path.join(BUNDLE_DIR, 'Contents', 'Info.plist'),
    ])

    fs.writeFileSync(STAMP_FILE, JSON.stringify(stamp, null, 2))
    console.log(`✅ 开发态应用包就绪：${BUNDLE_DIR}`)
    return BUNDLE_EXE
  } catch (error) {
    console.warn(`⚠️  开发态应用包准备失败（程序坞里会显示 Electron）：${error.message}`)
    return null
  }
}

module.exports = { ensureDevAppBundle }

// 允许单独跑一次预先生成（排查问题时不用起整个 dev）
if (require.main === module) {
  console.log(ensureDevAppBundle() || '未生成（非 macOS 或失败）')
}
