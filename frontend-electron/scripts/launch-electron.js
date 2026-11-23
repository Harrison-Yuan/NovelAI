#!/usr/bin/env node
/**
 * 开发态的 Electron 启动器（`pnpm dev` 走它，替掉原来的 `electron .`）
 *
 * macOS 上先备好「神作.app」那份复制品，再从它启动 —— 程序坞悬停才会显示产品名
 * （原因见 scripts/dev-app-bundle.js）。其余平台、或准备失败时，原样用 Electron
 * 自带的那只二进制：名字不对只是观感问题，起不来才是问题。
 *
 * 参数原样转交（`--no-sandbox` 等），"." 是本应用目录。
 */
const { spawn } = require('child_process')
const { ensureDevAppBundle } = require('./dev-app-bundle')

const forwarded = process.argv.slice(2)
const bin = ensureDevAppBundle() || require('electron')

const child = spawn(bin, ['.', ...forwarded], { stdio: 'inherit' })

child.on('error', (error) => {
  console.error(`❌ Electron 启动失败: ${error.message}`)
  process.exit(1)
})
child.on('exit', (code, signal) => process.exit(signal ? 1 : code ?? 0))

// Ctrl+C / kill 落在启动器上时，把信号递给真正的 Electron 进程
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => child.kill(signal))
}
