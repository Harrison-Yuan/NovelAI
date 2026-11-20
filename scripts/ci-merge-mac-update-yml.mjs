#!/usr/bin/env node
/**
 * 合并两份 `latest-mac.yml`（Intel x64 + Apple 芯片 arm64），产出更新索引用一份。
 *
 * 为什么需要它：两台 mac runner 各自 publish 时，electron-builder 写出的 `latest-mac.yml`
 * 只列**自己那一个架构**的文件；第二次 publish 会覆盖第一次的那份。
 * 而 electron-updater 在 mac 上是按 url 里有没有 `arm64` 挑包的
 * （`app-updater` 的 `MacUpdater.filterFilesForArch`）：索引里缺了自己那个架构，
 * 更新器就认为"这一发没有我的包"，症状是另一侧永远收不到更新——而发布本身全绿。
 *
 * 这里只做一件事：**把两份索引的 `files:` 段合成一份**。
 * 哈希、大小、文件名全部原样取用，不重算、不改名（它们出自 electron-builder 的同一次产出）。
 * 顶层的 `version` / `path` / `sha512` / `releaseDate` 取第一份的：`path`/`sha512` 是给
 * "files 缺席"那类老索引用的，`files` 在时更新器走的是它。
 *
 * 用法：node scripts/ci-merge-mac-update-yml.mjs <a.yml> <b.yml> <输出.yml>
 */

import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'

function fail(message) {
  process.stderr.write(`❌ ${message}\n`)
  process.exit(1)
}

const [firstPath, secondPath, outPath] = process.argv.slice(2)
if (!firstPath || !secondPath || !outPath) {
  fail('用法：node scripts/ci-merge-mac-update-yml.mjs <a.yml> <b.yml> <输出.yml>')
}

/**
 * 只认 electron-builder 写出来的那种形状：顶层 `files:` + 一串 `  - url: …`。
 * 读不懂就红——"猜一段 YAML"在这里的下场是索引里少一个文件而没人喊。
 */
function parseIndex(text, name) {
  const lines = text.split(/\r?\n/)
  const at = lines.findIndex((line) => /^files:\s*$/.test(line))
  if (at === -1) {
    fail(`${name} 没有顶层 \`files:\` 段 ⇒ 它不是 electron-builder 的更新索引，先生成它再来合并`)
  }

  let end = at + 1
  while (end < lines.length && (lines[end].trim() === '' || /^\s/.test(lines[end]))) end += 1

  const entries = []
  let current = null
  for (const line of lines.slice(at + 1, end)) {
    if (/^\s*-\s/.test(line)) {
      if (current) entries.push(current)
      current = [line]
    } else if (current) {
      current.push(line)
    } else if (line.trim() !== '') {
      fail(`${name} 的 files: 段第一行不是列表项：${line}`)
    }
  }
  if (current) entries.push(current)
  if (entries.length === 0) fail(`${name} 的 files: 段是空的 ⇒ 合并出来的索引不会让任何人更新`)

  const urlOf = (entry) => {
    for (const line of entry) {
      const m = line.match(/(?:^|\s)url:\s*(.+?)\s*$/)
      if (m) return m[1]
    }
    fail(`${name} 里有一条 files 项没有 url：${entry.join(' / ')}`)
  }

  const head = lines.slice(0, at)
  const versionLine = head.find((line) => /^version:/.test(line))
  if (!versionLine) fail(`${name} 没有 version 行 ⇒ 合并后无法说明这一发是哪个版本`)

  return {
    name,
    version: versionLine.split(':').slice(1).join(':').trim(),
    head,
    entries: entries.map((entry) => ({ url: urlOf(entry), text: entry.join('\n') })),
    tail: lines.slice(end),
  }
}

const indexes = [firstPath, secondPath].map((p) => {
  let text
  try {
    text = readFileSync(p, 'utf8')
  } catch (error) {
    fail(`读不到 ${p}：${error.message}`)
  }
  return parseIndex(text, p)
})

const [base] = indexes
for (const other of indexes.slice(1)) {
  if (other.version !== base.version) {
    fail(`两份索引版本不一致：${base.name} 是 ${base.version}，${other.name} 是 ${other.version}`
      + ' —— 同一发 Release 里两种版本号，说明有一台 runner 拿错了树')
  }
}

const seen = new Map()
for (const index of indexes) {
  for (const entry of index.entries) {
    const prior = seen.get(entry.url)
    if (prior && prior !== entry.text) {
      fail(`同一个文件名在两份索引里内容不同：${entry.url}（sha512/大小漂开 ⇒ 不知道哪个才是真发出的包）`)
    }
    if (!prior) seen.set(entry.url, entry.text)
  }
}

const urls = [...seen.keys()]
if (!urls.some((url) => url.includes('arm64'))) {
  fail(`合并后的索引里没有 arm64 的包（${urls.join(', ')}）：Apple 芯片那一边会认为没有更新`)
}
if (!urls.some((url) => !url.includes('arm64'))) {
  fail(`合并后的索引里只有 arm64 的包（${urls.join(', ')}）：Intel 那一边会认为没有更新`)
}

const merged = [...base.head, 'files:', ...urls.map((url) => seen.get(url)), ...base.tail]
const text = `${merged.join('\n').replace(/\n+$/, '')}\n`

mkdirSync(dirname(outPath), { recursive: true })
writeFileSync(outPath, text, 'utf8')

process.stdout.write(`✅ ${outPath}：version ${base.version}，${urls.length} 个文件\n`)
for (const url of urls) process.stdout.write(`   - ${url}\n`)
