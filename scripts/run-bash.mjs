#!/usr/bin/env node
/**
 * 跨平台 bash 启动器。
 *
 * 打包与发布只有一套事实源：仓库里的 .sh 脚本（CI 也跑同一份）。
 * Windows 的 PowerShell 默认没有 `bash` 在 PATH 里，但装了 Git for Windows 就有
 * `C:\Program Files\Git\bin\bash.exe`。这里只负责找到它并把参数原样转过去，
 * 不复制任何打包逻辑 —— 否则就会长出第二套会漂移的真相。
 *
 * 用法：
 *   node scripts/run-bash.mjs scripts/build-electron.sh [--clean]
 *   node scripts/run-bash.mjs scripts/mirror_to_github.sh --remote <url> --push --release
 */

import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const [script, ...args] = process.argv.slice(2)

if (!script) {
  console.error('用法: node scripts/run-bash.mjs <script.sh> [...args]')
  process.exit(2)
}

function findBash() {
  if (process.platform !== 'win32') return 'bash'

  const programFiles = process.env.ProgramFiles || 'C:\\Program Files'
  const programFilesX86 = process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)'
  const candidates = [
    process.env.BASH_PATH,
    path.join(programFiles, 'Git', 'bin', 'bash.exe'),
    path.join(programFilesX86, 'Git', 'bin', 'bash.exe'),
  ].filter(Boolean)

  const found = candidates.find((candidate) => existsSync(candidate))
  return found || 'bash'
}

const bash = findBash()
const scriptPath = path.resolve(repoRoot, script).replace(/\\/g, '/')

// Git Bash 不自带 rsync；MSYS2 装了就把它挂到 PATH 前面（rsync.exe 的 DLL 就在同一个目录）。
// ⚠️ 两边的 /tmp 不是同一个目录：Git Bash 的 mktemp 会产出 MSYS2 看不见的路径。
// 所以同时把 TMPDIR 钉到 MSYS2 的临时目录（POSIX 写法，rsync 才不会把 C: 当远端主机名）。
const msysRoot = 'C:/msys64'
const msysBin = `${msysRoot}/usr/bin`
const env = { ...process.env }
if (existsSync(path.join(msysBin, 'rsync.exe'))) {
  env.PATH = [msysBin, process.env.PATH || ''].filter(Boolean).join(path.delimiter)
  if (existsSync(path.join(msysRoot, 'tmp'))) {
    env.TMPDIR = '/c/msys64/tmp'
  }
}

const result = spawnSync(bash, [scriptPath, ...args], {
  cwd: repoRoot,
  env,
  stdio: 'inherit',
})

if (result.error) {
  if (result.error.code === 'ENOENT') {
    console.error('❌ 找不到 bash。')
    console.error('   Windows：安装 Git for Windows（自带 Git Bash），或设置 BASH_PATH 指向 bash.exe。')
    console.error('   macOS / Linux：确认 bash 在 PATH 里。')
  } else {
    console.error(`❌ 启动 ${script} 失败: ${result.error.message}`)
  }
  process.exit(1)
}

process.exit(result.status ?? 1)
