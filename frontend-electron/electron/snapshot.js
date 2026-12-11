/**
 * `NovelAI --snapshot <目录> --demo`：把每一面窗口**离屏**渲染成 PNG，然后退出。
 *
 * 它回答的是"界面长什么样"，而不是"功能对不对"：
 * 不需要桌面、不需要作者的书、不需要一块能看见的屏幕 —— CI 的 Linux/macOS runner 都能跑。
 * 形态借自 huiyi 的 `HuiYi --snapshot`（`src/HuiYi.Mac/Snapshot.cs`）：每一面窗口一个有名字的
 * 状态、逐张落盘、以"拍到几张"决定退出码。
 *
 * 四条硬约束，每一条都有现跑读数或台账撑着：
 * ① **绝不碰作者的书**：整场只用一个 `mkdtemp` 出来的临时根，`USER_DATA_DIR` 与 Chromium 的
 *    `userData` 都指进去；`--demo` 的作品也建在里面（走 `/api/project/create` 与
 *    `/api/outline/entry` 两条真通路，不是直接往盘上写 JSON —— 那会成为大纲形状的第二个家）。
 * ② **端口被占就响亮失败**：本机跑着一个正常 app 时 18888 上有人在听，此时再启一个后端要么
 *    起来的是别人的数据、要么绑不上端口。宁可红，也不许在这条路上动到作者的真实作品。
 * ③ **就绪判定看屏幕上的字**，不看固定 sleep：每张图给一条 DOM 谓词（等待它变成 true），
 *    超时也照样落盘一张，但那一张记为"未就绪"并以非 0 退出 —— 空白图不能伪装成证据。
 * ④ **离屏渲染在这台机器上已证**（2026-12-11 探针 `PROBE_OK 22435 bytes 1280x744`：
 *    `show:false` + `capturePage()` 能出真图）；`disableHardwareAcceleration()` 是为了
 *    runner 上没有 GPU 的场合，软件光栅化一样出图。
 *
 * ⚠️ 今天只支持 `--demo`。huiyi 那条"不给 --demo 就拷一份真实数据"的形态这里**没做**：
 *    本仓的作品目录可能带版本历史与整本书，拷一份既慢又容易把"快照"变成"半个备份"。
 *    要拍真书的那一天再单独立一条，别把默认值悄悄换掉。
 *
 * 用法（在 `frontend-electron/` 下，先 `pnpm build` 出 dist）：
 *   pnpm snapshot /tmp/novelai-shots --demo
 * 产物：`<目录>/01-editor.png`、`02-canvas-empty.png`、`03-canvas-grid.png`、`04-work-switcher.png`
 */
const { app, BrowserWindow } = require('electron')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const SETTLE_MS = 400
const SHOT_TIMEOUT_MS = 20000
const TOTAL_TIMEOUT_MS = 240000

/** 只认 `--snapshot <目录>` 这一种形状；没有就返回 null（正常启动）。 */
function parse(argv) {
  const at = argv.indexOf('--snapshot')
  if (at < 0) return null
  const folder = argv[at + 1]
  if (!folder || folder.startsWith('--')) {
    console.error('❌ --snapshot 后面要跟一个目录：NovelAI --snapshot <目录> --demo')
    return { error: true }
  }
  return { folder: path.resolve(folder), demo: argv.includes('--demo') }
}

/**
 * 在 `app ready` 之前把路径改掉 —— 晚一步 Chromium 就已经把 cache / localStorage
 * 写进真实 userData 了。返回 null 表示这次是正常启动。
 */
function prepare(argv) {
  const opts = parse(argv)
  if (!opts) return null
  if (opts.error) return opts
  app.disableHardwareAcceleration()
  const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'novelai-snapshot-'))
  app.setPath('userData', path.join(tempRoot, 'userdata'))
  // 后端只看这一个变量（产地 `app/core/settings.py`，Electron 侧不复制路径规则）。
  process.env.USER_DATA_DIR = path.join(tempRoot, 'data')
  return { ...opts, tempRoot }
}

// ─────────────────────────────────────────────────────────────
// demo 数据：作品、正文、大纲都走真实端点，产物住在临时根里。
// 名字与正文都是编的，不引用任何作者的作品。
// ─────────────────────────────────────────────────────────────
const DEMO_GRID_NAME = '潮汐之上'
const DEMO_EMPTY_NAME = '未展的卷'
const DEMO_CHAPTER = [
  '潮水漫过堤岸的时候，渡口还没有醒。',
  '沈砚把最后一盏灯挂上桅杆，看见水面上浮着一层碎银。父亲留下的旧船簿摊在舵旁，最后一页写着同一个日子：霜降，东南风，勿渡。',
  '她翻过那一页，在空白处补了一行新的字：今日渡。',
  '船离岸时，岸上的钟敲了三下。第三下没有响完，像是被人按住了。',
].join('\n\n')

/** 九场戏：happen 是唯一必填，其余给足画布可读的细节。 */
const DEMO_EVENTS = [
  { happen: '潮水漫过堤岸，沈砚在渡口挂上最后一盏灯，决定顶替父亲出船。', hook_out: '旧船簿上「勿渡」那页被翻了过去。', emotion_beat: '决意' },
  { happen: '船离岸，岸上的钟敲到第三下突然停住，码头上没人敢抬头。', hook_out: '钟声为什么断在半拍上？', emotion_beat: '不安' },
  { happen: '江心起了雾，一张空船从雾里横过来，船头刻着沈家的旧记号。', hook_out: '那条船早在十年前就沉了。', emotion_beat: '惊疑' },
  { happen: '沈砚登船查看，舱里只有一只上了锁的木匣，锁孔里塞着半枚铜钱。', hook_out: '铜钱的另半枚在她父亲手里。', emotion_beat: '逼近' },
  { happen: '渡口管事追来，逼她交还船簿，说这一趟渡的不是货，是人。', hook_out: '要渡的那个人就藏在她的船上。', emotion_beat: '对峙' },
  { happen: '雾散一线，沈砚看见船尾坐着一个湿透的陌生人，正数着她船簿上的名字。', hook_out: '那串名字里有一个还没死。', emotion_beat: '寒意' },
  { happen: '陌生人开口，说钟是他按停的，因为再响一声，对岸就会知道船到了。', hook_out: '对岸在等什么？', emotion_beat: '疑虑' },
  { happen: '沈砚打开木匣，里面是一张旧航线图，终点被墨涂死，落款是她的父亲。', hook_out: '父亲十年前也走过这条线。', emotion_beat: '震动' },
  { happen: '天将亮，她调转船头驶向被涂死的终点，把船簿最后一页撕下来留在水面。', hook_out: '那页纸顺流而下，被另一只手捞了起来。', emotion_beat: '开闸' },
]

function baseUrl() {
  return `http://127.0.0.1:${Number(process.env.AINOVEL_PORT || 18888)}`
}

async function getJson(pathname) {
  const response = await fetch(baseUrl() + pathname)
  const text = await response.text()
  if (!response.ok) {
    throw new Error(`GET ${pathname} → HTTP ${response.status}：${text.slice(0, 300)}`)
  }
  return text ? JSON.parse(text) : null
}

async function postJson(pathname, body) {
  const response = await fetch(baseUrl() + pathname, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  })
  const text = await response.text()
  if (!response.ok) {
    throw new Error(`POST ${pathname} → HTTP ${response.status}：${text.slice(0, 300)}`)
  }
  return text ? JSON.parse(text) : null
}

async function backendIsUp() {
  try {
    const response = await fetch(baseUrl() + '/health')
    return response.ok
  } catch {
    return false
  }
}

/** 建作品 → 写首章正文 → 建第二部空作品 → 给第一部种九场戏与主线边。 */
async function seedDemo() {
  const created = await postJson('/api/project/create', { work_name: DEMO_GRID_NAME })
  const grid = created?.project
  if (!grid?.work_id || !grid?.path) {
    throw new Error(`/api/project/create 没交回 project.work_id / project.path：${JSON.stringify(created).slice(0, 300)}`)
  }

  const chapters = await getJson('/api/project/chapters')
  const first = chapters?.chapters?.[0]
  if (first?.id) {
    await postJson('/api/project/chapters/save', {
      chapter_id: first.id,
      content: DEMO_CHAPTER,
      force_version: true,
    })
  }

  const empty = await postJson('/api/project/create', { work_name: DEMO_EMPTY_NAME })
  const emptyWork = empty?.project
  if (!emptyWork?.work_id) {
    throw new Error(`第二部作品没交回 work_id：${JSON.stringify(empty).slice(0, 300)}`)
  }

  const query = `?project_path=${encodeURIComponent(grid.path)}`
  const ids = []
  for (let index = 0; index < DEMO_EVENTS.length; index += 1) {
    const receipt = await postJson(`/api/outline/entry${query}`, {
      collection: 'events',
      action: 'create',
      fields: DEMO_EVENTS[index],
      to_index: index,
    })
    const id = receipt?.data?.entry_id
    if (!id) {
      throw new Error(`第 ${index + 1} 场戏没交回 entry_id：${JSON.stringify(receipt).slice(0, 300)}`)
    }
    ids.push(id)
  }
  for (let index = 0; index + 1 < ids.length; index += 1) {
    await postJson(`/api/outline/entry${query}`, {
      collection: 'edges',
      action: 'create',
      fields: { from_id: ids[index], to_id: ids[index + 1], main: true },
    })
  }
  return { grid, empty: emptyWork }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** 等屏幕上的字出现 —— 就绪的唯一判据是**渲染结果**，不是"请求发完了"。 */
async function waitFor(win, expression, timeoutMs) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    const ok = await win.webContents.executeJavaScript(expression).catch(() => false)
    if (ok) return true
    await sleep(200)
  }
  return false
}

/** 字体与两帧之后再拍：否则常拍到"字还没换好"的那一瞬。 */
async function settle(win) {
  await win.webContents
    .executeJavaScript('document.fonts && document.fonts.ready ? document.fonts.ready.then(() => true) : true')
    .catch(() => {})
  await win.webContents
    .executeJavaScript('new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))')
    .catch(() => {})
  await sleep(SETTLE_MS)
}

function shotPlan(works) {
  const index = path.join(__dirname, '../dist/index.html')
  const gridHash = `/?work=${encodeURIComponent(works.grid.work_id)}`
  const emptyHash = `/outline-canvas?work=${encodeURIComponent(works.empty.work_id)}`
  const gridCanvasHash = `/outline-canvas?work=${encodeURIComponent(works.grid.work_id)}`
  return [
    {
      // 编辑台不在启动时自动开章（屏幕上先是"欢迎使用"），所以这里要像作者那样点一下左栏
      // 那一章 —— 快照要拍的是"有正文的编辑台"，不是引导页。
      name: '01-editor',
      width: 1400,
      height: 900,
      hash: gridHash,
      act: `(() => {
        const row = [...document.querySelectorAll('button')].find((b) => (b.getAttribute('title') || '').startsWith('第一章'))
        if (row) row.click()
        return !!row
      })()`,
      ready: `!!document.querySelector('.ProseMirror') && document.querySelector('.ProseMirror').innerText.includes('潮水漫过堤岸')`,
      indexFile: index,
    },
    {
      name: '02-canvas-empty',
      width: 1600,
      height: 1000,
      hash: emptyHash,
      ready: `document.body.innerText.includes('还没有大纲文件')`,
      indexFile: index,
    },
    {
      name: '03-canvas-grid',
      width: 1600,
      height: 1000,
      hash: gridCanvasHash,
      ready: `document.body.innerText.includes('潮水漫过堤岸')`,
      indexFile: index,
    },
    {
      // 作品切换下拉 = 产品里"作品库"真正的落点（没有单独一页作品列表）。
      name: '04-work-switcher',
      width: 1400,
      height: 900,
      hash: gridHash,
      act: `(() => {
        const btn = [...document.querySelectorAll('button')].find((b) => b.innerText.trim().startsWith(${JSON.stringify(DEMO_GRID_NAME)}))
        if (btn) btn.click()
        return !!btn
      })()`,
      ready: `document.body.innerText.includes(${JSON.stringify(DEMO_EMPTY_NAME)})`,
      indexFile: index,
    },
  ]
}

/**
 * 跑一场完整快照。调用方（`main.js`）负责：`prepare()` 已改好路径、这一条不再走正常启动。
 * 返回进程退出码，不在这里 `app.exit` —— 退出这条路由调用方统一收。
 */
async function run(options, { backendManager }) {
  const { folder, demo, tempRoot } = options
  let exitCode = 0
  const timer = setTimeout(() => {
    console.error(`❌ 整场超过 ${Math.round(TOTAL_TIMEOUT_MS / 1000)} 秒还没拍完，判失败`)
    app.exit(1)
  }, TOTAL_TIMEOUT_MS)

  try {
    if (!demo) {
      throw new Error('今天只支持 --demo：不拷作者的真实数据（理由见本文件头部第 ① 与末尾那条注）')
    }
    const indexFile = path.join(__dirname, '../dist/index.html')
    if (!fs.existsSync(indexFile)) {
      throw new Error(`没有 ${indexFile} —— 先跑 pnpm build，快照拍的是构建产物，不是 dev server`)
    }
    fs.mkdirSync(folder, { recursive: true })
    console.log(`📸 快照目录: ${folder}`)
    console.log(`   临时数据根: ${tempRoot}（作者的真实数据一个字节都不会被读写）`)

    if (await backendIsUp()) {
      throw new Error(
        `${baseUrl()} 上已经有一个后端在跑（你还有一个 app 开着？）。` +
          '快照必须自己起一个临时后端，否则读写的可能是真实作品 —— 请先关掉它再跑。'
      )
    }

    await backendManager.start()
    await backendManager.waitForReady(30000)

    const works = await seedDemo()
    const plan = shotPlan(works)
    let taken = 0
    let notReady = 0

    for (const shot of plan) {
      const win = new BrowserWindow({
        width: shot.width,
        height: shot.height,
        show: false,
        webPreferences: {
          nodeIntegration: false,
          contextIsolation: true,
          preload: path.join(__dirname, 'preload.js'),
        },
      })
      win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
      const file = path.join(folder, `${shot.name}.png`)
      try {
        if (shot.hash) await win.loadFile(shot.indexFile, { hash: shot.hash })
        else await win.loadFile(shot.indexFile)
        // 有些状态要先"像作者那样点一下"（开一章、拉开作品下拉）。
        // ⚠️ 要**重试**：`loadFile` 在 did-finish-load 就 resolve 了，那一刻 React 还没挂完、
        // 清单也还没从后端回来，控件根本不在 DOM 里 —— 只点一次会静默点空。
        if (shot.act) {
          const acted = await waitFor(win, shot.act, SHOT_TIMEOUT_MS)
          if (!acted) console.warn(`⚠️ ${shot.name}: 该点的控件没找到，仍按就绪谓词判`)
        }
        const ready = await waitFor(win, shot.ready, SHOT_TIMEOUT_MS)
        await settle(win)
        const image = await win.webContents.capturePage()
        fs.writeFileSync(file, image.toPNG())
        const { width, height } = image.getSize()
        const bytes = fs.statSync(file).size
        console.log(`snapshot: ${path.basename(file)} (${width}x${height}, ${bytes} bytes)${ready ? '' : '  ⚠️ 未就绪'}`)
        if (!ready) notReady += 1
        taken += 1
      } catch (error) {
        console.error(`❌ ${shot.name} 拍失败: ${error && error.message}`)
        exitCode = 1
      } finally {
        if (!win.isDestroyed()) win.destroy()
      }
    }

    if (taken === 0) {
      throw new Error('一张都没拍成')
    }
    if (notReady > 0) {
      console.error(`❌ ${notReady} 张未就绪（上面标了 ⚠️）：空白图不算证据，判失败`)
      exitCode = 1
    }
    console.log(`✅ 共 ${taken} 张，未就绪 ${notReady} 张`)
  } catch (error) {
    console.error(`❌ 快照失败: ${error && error.message}`)
    exitCode = 1
  } finally {
    clearTimeout(timer)
    try {
      backendManager.stop()
    } catch {
      // 退出路径上不值得再抛一次
    }
  }
  return exitCode
}

module.exports = { prepare, run }
