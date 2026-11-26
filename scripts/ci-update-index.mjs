/**
 * 读 electron-builder 那份更新索引（`latest.yml` / `latest-mac.yml` / `latest-linux.yml`）。
 *
 * 为什么单独一个模块而不是各写各的：这份索引里列的**就是这一发必须出现在下载源上的文件**。
 * 合并两台 mac runner 的索引要读它，把产物传到 R2 之前核对「要传哪些」也要读它。
 * 两处各写一个解析器，就是给「索引与实发文件」这条对账留两个家 —— 而它坏起来是静默的：
 * 少传一个 blockmap 或少一个架构的包，CI 全绿，只有装了旧版本的人收不到更新。
 *
 * ⚠️ 只认 electron-builder 写出来的那种形状，读不懂就红。在这里「宽容解析」的下场
 * 是索引里少一个文件而没人喊（`ci-merge-mac-update-yml.mjs` 原先的注释记着同一条）。
 */

/** 一个解析失败：调用方决定是红着退出还是抛出去。 */
export class UpdateIndexError extends Error {}

/**
 * 取一个列表项里某个键的值（`url:` / `sha512:` / `size:` / `blockMapSize:`）。
 * 键不存在返回 `null`；标了 `required` 就读不到算红。
 */
function fieldOf(entry, key, name, { required = false } = {}) {
  let found = null
  for (const line of entry) {
    const m = line.match(new RegExp(`(?:^|\\s)${key}:\\s*(.+?)\\s*$`))
    if (m) found = m[1]
  }
  if (found === null) {
    if (required) {
      throw new UpdateIndexError(`${name} 里有一条 files 项没有 ${key}：${entry.join(' / ')}`)
    }
    return null
  }
  return found
}

/**
 * 解析一份索引。
 *
 * `files` 在时更新器走的是它（顶层 `path` / `sha512` 是给「files 缺席」那类老索引用的），
 * 所以这里只认 `files:` 段，缺段就是读不懂 —— 宁可红，不许把「没解析出来」当成「没有文件」。
 */
export function parseUpdateIndex(text, name) {
  const lines = text.split(/\r?\n/)
  const at = lines.findIndex((line) => /^files:\s*$/.test(line))
  if (at === -1) {
    throw new UpdateIndexError(`${name} 没有顶层 \`files:\` 段 ⇒ 它不是 electron-builder 的更新索引`)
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
      throw new UpdateIndexError(`${name} 的 files: 段第一行不是列表项：${line}`)
    }
  }
  if (current) entries.push(current)
  if (entries.length === 0) {
    throw new UpdateIndexError(`${name} 的 files: 段是空的 ⇒ 对着它发不出去任何更新`)
  }

  const versionLine = lines.slice(0, at).find((line) => /^version:/.test(line))
  if (!versionLine) {
    throw new UpdateIndexError(`${name} 没有 version 行 ⇒ 无法说明这一发是哪个版本`)
  }

  const num = (value) => (value === null ? null : Number(value))
  const files = entries.map((entry) => ({
    url: fieldOf(entry, 'url', name, { required: true }),
    sha512: fieldOf(entry, 'sha512', name),
    size: num(fieldOf(entry, 'size', name)),
    // blockMapSize 在 ⇒ electron-builder 认为旁边躺着一个 `<url>.blockmap`。
    // 上传时少它那一个字节，增量下载就红在用户机器上，而发布全绿。
    blockMapSize: num(fieldOf(entry, 'blockMapSize', name)),
    text: entry.join('\n'),
  }))

  return {
    name,
    version: versionLine.split(':').slice(1).join(':').trim(),
    head: lines.slice(0, at),
    tail: lines.slice(end),
    files,
    /** 索引条目原样（合并时不许重排、不许重算哈希） */
    entries: files.map((file) => file.text),
  }
}

/**
 * 这一份索引要求下载源上存在的文件名。
 *
 * 它是「该传哪些文件」的唯一产地：包名与 blockmap 名都出自 electron-builder 那一次产出，
 * 而不是有人在 CI 里照着扩展名再列一遍。
 */
export function requiredFilesOf(index) {
  const names = []
  for (const file of index.files) {
    names.push(file.url)
    if (file.blockMapSize !== null) names.push(`${file.url}.blockmap`)
  }
  return names
}
