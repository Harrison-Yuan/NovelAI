#!/usr/bin/env node
/**
 * 把这一发的产物交出去：核对要传哪些文件、生成对外清单、传上 R2。
 *
 * 为什么不再由 electron-builder 发（旧形状：`build.publish` = provider github，
 * 它自己把包与 `latest*.yml` 贴到发布面仓的 Release 上）：那个额度到了上限，
 * 而那一格对本仓的意义从头到尾只是"产物托管"，不是"版本说明"。
 *
 * ⚠️ 换介质的代价是：**「该传哪些文件」从此需要一个产地**。旧形状里 electron-builder
 * 一边生成索引、一边把索引点名的东西都传了，两者不会漂；现在传什么由这里决定，
 * 所以这一格把索引本身当成清单的产地（`ci-update-index.mjs` 那份解析）：
 *   · `latest*.yml` 里每个 `files[].url`（mac 的 zip、linux 的 AppImage、win 的 Setup）；
 *   · 每个带 `blockMapSize` 的条目旁边那个 `<url>.blockmap`。
 *     这一条是换了介质才冒出来的：`ARTIFACTS.txt` 按**扩展名**列安装包，
 *     `.blockmap` 从来不在那份名单上（旧通路里 electron-builder 自己传，用不着它）。
 *     漏了 blockmap 的症状是增量下载红在用户机器上，而发布全绿。
 *   · 索引没列的那些（`.dmg`、portable `.exe`、`.deb`）也传：那是第一次装的时候要下的文件。
 *     自动更新用不到它们，所以只有这一格会漏，而漏了是"下载按钮 404"。
 *
 * 域名与路径只有一个产地：`frontend-electron/package.json` 的 `build.publish.url`。
 * 它同时是 electron-builder 烤进每个安装包 `app-update.yml` 的那个地址 —— 这里从它推出
 * s3 的 key 前缀，而不是在 CI 里再写一遍 `s3://<桶>/…` 的目录形状。
 *
 * 用法：
 *   node scripts/ci-r2-publish.mjs --dl dl [--merged-mac merged/latest-mac.yml]
 *                                  [--tag v1.1.0] [--out out]   # 默认：只核对 + 生成清单
 *   node scripts/ci-r2-publish.mjs --dl dl ... --push           # 再真传（要凭据）
 * 判据跑的是不带 `--push` 的那一半：不联网、不要凭据，只验「该传什么」与「清单写了什么」。
 */

import { createHash } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import { createReadStream, copyFileSync, rmSync } from 'node:fs'
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs'
import { basename, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { parseUpdateIndex, requiredFilesOf } from './ci-update-index.mjs'

const PROJECT_ROOT = resolve(fileURLToPath(new URL('..', import.meta.url)))
const PKG = join(PROJECT_ROOT, 'frontend-electron', 'package.json')
const INDEX_RE = /^latest.*\.yml$/

function fail(message) {
  process.stderr.write(`❌ ${message}\n`)
  process.exit(1)
}

// ── 参数 ───────────────────────────────────────────────────────
const argv = process.argv.slice(2)
const flag = (name) => argv.includes(name)
const opt = (name) => {
  const hit = argv.find((item) => item.startsWith(`${name}=`))
  return hit === undefined ? null : hit.slice(name.length + 1)
}

const DL_DIR = resolve(opt('--dl') ?? 'dl')
const MERGED_MAC = opt('--merged-mac') === null ? null : resolve(opt('--merged-mac'))
const OUT_DIR = resolve(opt('--out') ?? 'out')
const PUSH = flag('--push')
const TAG = opt('--tag') ?? process.env.GITHUB_REF_NAME ?? ''

if (!existsSync(DL_DIR)) {
  fail(`${DL_DIR} 不存在 ⇒ 没有任何产物可交出去。（CI 里它是 download-artifact 的落点）`)
}

// ── 1. 对外地址：只有一个产地 ──────────────────────────────────
const publish = JSON.parse(readFileSync(PKG, 'utf8')).build?.publish
if (!publish || publish.provider !== 'generic' || !publish.url) {
  fail(`产地不对：${PKG} 的 build.publish 必须是 { provider: "generic", url }，`
    + `读到的是 ${JSON.stringify(publish ?? null)}。安装包里那条更新源就出自这一格。`)
}
let feed
try {
  feed = new URL(publish.url)
} catch (error) {
  fail(`build.publish.url 解析不出来：${publish.url}（${error.message}）`)
}
if (feed.protocol !== 'https:') {
  fail(`build.publish.url 必须是 https（更新器要拿它下载可执行文件）：${publish.url}`)
}
const BASE = `${feed.origin}${feed.pathname}`.replace(/\/+$/, '')
const PREFIX = feed.pathname.replace(/^\/+|\/+$/g, '')

// ── 2. 扫产物树（`dl/<job 名>/<文件>`）─────────────────────────
const localFiles = new Map() // 文件名 → 本地路径
const indexesByName = new Map() // 索引名 → [{ path, text }]
const signings = []

function walk(dir, depth) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    const st = statSync(path)
    if (st.isDirectory()) {
      if (depth > 1) walk(path, depth - 1)
      continue
    }
    if (name === 'SIGNING.json') {
      signings.push(path)
      continue
    }
    if (INDEX_RE.test(name)) {
      if (!indexesByName.has(name)) indexesByName.set(name, [])
      indexesByName.get(name).push({ path, text: readFileSync(path, 'utf8') })
      continue
    }
    if (name.startsWith('.')) continue
    const prior = localFiles.get(name)
    if (prior !== undefined && prior !== path) {
      // 同名两份：这一发的"那个文件"有两个答案，传哪一个都是猜
      fail(`${name} 在 ${prior} 与 ${path} 各有一份 ⇒ 要交出去的那一份没有产地。`)
    }
    localFiles.set(name, path)
  }
}
walk(DL_DIR, 2)

// ── 3. 更新索引：每个名字最多一份 ─────────────────────────────
// 唯一合法的"两份"是 mac 那两个架构，而它们的合并结果由
// `ci-merge-mac-update-yml.mjs` 产出、经 `--merged-mac` 交进来。
// 其余任何同名两都不行：下载源上每个名字只有一个位置，选一份就是"取第一份"那个错法。
const indices = []
for (const [name, copies] of indexesByName) {
  if (name === 'latest-mac.yml' && MERGED_MAC !== null) {
    if (!existsSync(MERGED_MAC)) fail(`--merged-mac 指向 ${MERGED_MAC}，那个文件不在`)
    indices.push({ name, path: MERGED_MAC, text: readFileSync(MERGED_MAC, 'utf8') })
    continue
  }
  const differ = copies.filter((item) => item.text !== copies[0].text)
  if (differ.length > 0) {
    fail(`${name} 有 ${copies.length} 份而内容不一致（${[copies[0], ...differ].map((c) => c.path).join('、')}）。`
      + '\n   mac 那两个架构该先合并（产地：scripts/ci-merge-mac-update-yml.mjs → --merged-mac）；'
      + '\n   其它索引出现两份不同答案 = 两台 runner 各决定了一次，这里不许替它们挑。')
  }
  indices.push({ name, path: copies[0].path, text: copies[0].text })
}
if (indices.length === 0) {
  fail(`${DL_DIR} 里一个 latest*.yml 都没有 ⇒ 对外不会有更新元数据：`
    + '包能下载，但装上旧版本的人不知道有新包（"会自动更新"当场成为假话）。')
}

function parseOrDie(item) {
  try {
    return parseUpdateIndex(item.text, item.name)
  } catch (error) {
    fail(error.message) // fail 里 exit，走不到下面
  }
}
const parsed = indices.map((item) => ({ ...item, index: parseOrDie(item) }))

// 索引说的版本必须与版本产地一致。`ci-preflight.sh` 对的是 tag ↔ package.json，
// 这一格对的是索引 ↔ package.json：它漂了，更新器比出的是一个不存在的版本关系。
const pkgVersion = JSON.parse(readFileSync(PKG, 'utf8')).version
for (const item of parsed) {
  if (item.index.version !== pkgVersion) {
    fail(`${item.name} 写的是 ${item.index.version}，而 ${PKG} 的 version 是 ${pkgVersion}`
      + ' ⇒ 更新器会比出一个不存在的版本关系')
  }
}

// ── 4. 该交出去的文件 = 索引点名的 + 人手要下的 ────────────────
const plan = [] // { local, name, why }
const missing = []
const named = new Set()

for (const item of parsed) {
  plan.push({ local: item.path, name: item.name, why: '更新索引本身' })
  named.add(item.name)
  for (const name of requiredFilesOf(item.index)) {
    named.add(name)
    const local = localFiles.get(name)
    if (local === undefined) {
      missing.push(`${item.name} 要求下载源上有 ${name}，而 ${DL_DIR} 里没有`)
      continue
    }
    plan.push({ local, name, why: `${item.name} 点名` })
  }
}
for (const [name, local] of localFiles) {
  if (named.has(name) || INDEX_RE.test(name)) continue
  plan.push({ local, name, why: '手动下载（不在任何索引里）' })
}
if (missing.length > 0) {
  fail(`少 ${missing.length} 个必须交出去的文件：\n   ${missing.join('\n   ')}`
    + '\n   最可能是收集那一步没把它搬进产物（产地：scripts/ci-collect-artifacts.sh 读 ARTIFACTS.txt）。')
}

// ── 5. 签名读数（平台 × 架构 两维）───────────────────────────
// 与旧的 Release 正文同一条律：缺读数不许被读成「签了」，也不许被读成「没签」，
// 要念成「读不到」——那是第三种真话，而它指向的是通路坏了。
const readings = new Map()
for (const path of signings) {
  let reading
  try {
    reading = JSON.parse(readFileSync(path, 'utf8'))
  } catch (error) {
    fail(`读不懂 ${path}：${error.message}`)
  }
  if (typeof reading.platform !== 'string' || typeof reading.backend_signing !== 'string') {
    fail(`${path} 缺 platform 或 backend_signing ⇒ 签名状态没有产地`)
  }
  const key = `${reading.platform}/${reading.arch ?? ''}`
  const prior = readings.get(key)
  if (prior !== undefined && prior !== reading.backend_signing) {
    fail(`${key} 有两份不同的签名读数（${prior} 与 ${reading.backend_signing}）—— 两个家`)
  }
  readings.set(key, reading.backend_signing)
}

// ── 6. 校验和：流式算（安装包几百 MB，整份读进内存是白烧 runner 的额度）──
function sha256(path) {
  return new Promise((done, reject) => {
    const hash = createHash('sha256')
    const stream = createReadStream(path)
    stream.on('error', reject)
    stream.on('data', (chunk) => hash.update(chunk))
    stream.on('close', () => done(hash.digest('hex')))
  })
}

const sourceCommitNote = (() => {
  try {
    return execFileSync('git', ['log', '-1', '--pretty=%B'], { cwd: PROJECT_ROOT, encoding: 'utf8' }).trim()
  } catch {
    // 读不到"这一发对应源仓哪次 commit" ≠ 没有产物。留 null，让看的人知道这里没核过，
    // 而不是拼一句"大概是最新那次"糊过去。
    return null
  }
})()
const sourceCommit = (() => {
  try {
    return execFileSync('git', ['rev-parse', '--short=7', 'HEAD'], { cwd: PROJECT_ROOT, encoding: 'utf8' }).trim()
  } catch {
    return null
  }
})()

const files = []
for (const item of plan) {
  files.push({
    name: item.name,
    url: `${BASE}/${encodeURIComponent(item.name)}`,
    size: statSync(item.local).size,
    sha256: await sha256(item.local),
    reason: item.why,
  })
}

const manifest = {
  schema: 1,
  // 抄自产地（package.json 的 build.publish.url），不是这里第二个决定对外叫什么地址
  base: BASE,
  version: pkgVersion,
  tag: TAG,
  generatedBy: 'scripts/ci-r2-publish.mjs',
  // 这一发是从哪棵树来的：号 + 它自己的说明（产地是那颗镜像 commit，mirror_to_github.sh 写的）
  sourceCommit,
  sourceCommitNote,
  signing: [...readings.entries()].map(([key, verdict]) => ({
    key,
    platform: key.split('/')[0],
    arch: key.split('/')[1] === '' ? null : key.split('/')[1],
    verdict,
  })),
  files,
}

mkdirSync(OUT_DIR, { recursive: true })
const manifestPath = join(OUT_DIR, 'manifest.json')
writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8')

process.stdout.write(`📦 这一发要交出去 ${plan.length} 个文件（版本 ${pkgVersion} → ${BASE}）\n`)
for (const item of plan) process.stdout.write(`   ${item.name}  ← ${item.why}\n`)
process.stdout.write(`🧾 清单写到 ${manifestPath}（签名读数 ${readings.size} 条）\n`)

// ── 6b. 给 GitHub Release 的资产目录（与 R2 同一批文件）───────
// R2 与 GitHub Releases 是同一发的两个出口，必须交同一份东西：这里按 plan + manifest
// 整理出一份给 softprops/action-gh-release 上传的资产目录，workflow 不再另行 glob
// （否则「该交哪些文件」就有了第二个产地）。
const assetsDir = join(OUT_DIR, 'assets')
rmSync(assetsDir, { recursive: true, force: true })
mkdirSync(assetsDir, { recursive: true })
for (const item of plan) copyFileSync(item.local, join(assetsDir, item.name))
copyFileSync(manifestPath, join(assetsDir, 'manifest.json'))
process.stdout.write(`📁 GitHub Release 资产已整理到 ${assetsDir}（${plan.length + 1} 个文件）\n`)

if (!PUSH) {
  process.stdout.write('ℹ️ 只核对、没有往外发（要真传加 --push）。\n')
  process.exit(0)
}

// ── 7. 真传 ──────────────────────────────────────────────────
const BUCKET = process.env.R2_BUCKET ?? ''
const credentials = {
  R2_BUCKET: BUCKET,
  AWS_ACCESS_KEY_ID: process.env.AWS_ACCESS_KEY_ID,
  AWS_SECRET_ACCESS_KEY: process.env.AWS_SECRET_ACCESS_KEY,
  AWS_ENDPOINT_URL: process.env.AWS_ENDPOINT_URL,
}
const absent = Object.entries(credentials).filter(([, value]) => !value).map(([key]) => key)
if (absent.length > 0) {
  fail(`--push 需要这些环境变量，缺：${absent.join('、')}。`
    + '\n   CI 里它们出自 secrets（R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY / R2_ENDPOINT）与 vars（R2_BUCKET）。')
}
// 往外写之前先确认这一发有号可记。对象存储没有 Release 那一层可以把文件挂到某次 commit 上，
// `manifest.json` 里的 `tag` 就是「下载源上这批东西属于哪一发」唯一的记录；它空着，
// 传上去的东西事后对不上任何一次发布。形状出自 workflow 的触发器（`on.push.tags: ['v*']`）。
// ⚠️ 这里**只判形状**：号与 package.json 对不对的产地是 `ci-preflight.sh`，两处不是同一件事。
if (!/^v\d/.test(TAG)) {
  fail(`--push 需要一个形如 v1.2.3 的 tag，读到的是 "${TAG}"。`
    + '\n   非 tag 触发（`workflow_dispatch`）不该带 --push：它照常核对，但一个字节都不往外发。')
}
if (PREFIX === '') {
  fail('s3 前缀是空的（build.publish.url 没有 path）⇒ 会把产物倒进桶根，与清单上那个地址不是同一件事')
}
// ⚠️ 这里不许加 `--acl public-read`：R2 不支持对象级 ACL，公开读是在桶与自定义域上设的。
// 带上它的下场是"以为已经设了权限"，而那比没设更难查。
const outgoing = [...plan.map((item) => item.local), manifestPath]
for (const local of outgoing) {
  const name = basename(local)
  process.stdout.write(`⬆️  ${name}\n`)
  execFileSync('aws', ['s3', 'cp', local, `s3://${BUCKET}/${PREFIX}/${name}`,
    '--no-progress', '--only-show-errors'], { stdio: 'inherit', env: process.env })
}

// ── 8. 传完匿名回读 ──────────────────────────────────────────
// 「传上去了」与「用户下得到」不是一件事：桶没开公开读时，带凭据的请求读起来完全正常。
// 所以这一眼**不带任何凭据**，与旧预检 2b 那条「不许带 token」同一个道理。
// ⚠️ 红了不要去改成"重试到 200 为止"：那会把"这一发没交出去"改写成"过一会儿大概会好"。
// （实测 R2 的自定义域默认不缓存：cf-cache-status 是 DYNAMIC，所以传完立刻读得到就是真读到。）
// 探针名单的产地是**这一发真交出去的索引**，不是写死的 `latest.yml`：
// 2026-12-04 那条写死的读法是四平台时代的形状，而本机发布只出 mac 一族 ⇒ 盘上根本没有
// `latest.yml`，那一格被 `continue` 跳过，于是**"桌面端能不能读到更新数据"这件事一次匿名
// 读数都没有**——恰好是本机方案唯一要保的那件事。索引本身才是更新通路的入口，逐个核。
const shipped = new Set(outgoing.map((local) => basename(local)))
const probes = ['manifest.json', ...indices.map((item) => item.name)].filter((name) => shipped.has(name))
for (const probe of probes) {
  const url = `${BASE}/${probe}`
  let status = 0
  try {
    const response = await fetch(url, { method: 'GET', cache: 'no-store' })
    status = response.status
  } catch (error) {
    fail(`传完之后匿名读 ${url} 直接失败：${error.message}`
      + '\n   可能是域名还没指到桶，也可能是这台 runner 出不了网 —— 两者都不等于「用户能下到」。')
  }
  if (status !== 200) {
    fail(`匿名读 ${url} 得到 HTTP ${status} ⇒ 文件传上去了，但对外读不到。`
      + '\n   去查 R2 桶的公开访问与自定义域绑定：这一步没带任何凭据，判的就是匿名那一眼。')
  }
  process.stdout.write(`🔓 匿名可读：${url}\n`)
}
process.stdout.write(`✅ 已交到 ${BASE}（${outgoing.length} 个文件）\n`)
