/**
 * 作品加载工具（多窗口共享）
 *
 * 职责：
 * 1. 按 path / workId 打开作品并水合到 store（open_project → 章节列表 → setCurrentNovel → 恢复上次 tab）
 * 2. 维护本地缓存 workId → path（作品切换下拉/离线可用，不必每次都请求列表）
 * 3. 通知主进程维护「作品 → 窗口」映射（window:set-work）
 * 4. 切换作品窗口前先冲刷当前未保存内容，避免跨窗口双写
 */

import { apiClient } from '@/api/client'
import { projectApi } from '@/api/project.api'
import { useNovelStore, type Novel, type Chapter } from '@/stores/novel.store'
import { toast } from '@/stores/toast.store'

export interface WorkMeta {
  workId: string
  title: string
  path: string
  updatedAt?: string
}

// workId → 项目路径/标题 的**离线快照**（localStorage）。
// 它不是作品清单的第二来源：/list 成功时整表覆盖它、只返回 /list 的结果；
// 只有 /list 打不通（未登录 / 后端没起）才拿它兜底。
// 之前它是"并进结果里的一份"，于是服务端已经删掉的作品还留在下拉里，点它就是
// 「项目目录不存在」——缓存和被缓存的东西平起平坐，必然漂移。
const WORK_PATHS_KEY = 'novel.workPaths'

export interface CachedWork {
  path: string
  title: string
}

function readWorkCache(): Record<string, CachedWork> {
  try {
    const raw = JSON.parse(localStorage.getItem(WORK_PATHS_KEY) || '{}')
    const map: Record<string, CachedWork> = {}
    for (const [id, v] of Object.entries(raw)) {
      if (v && typeof v === 'object' && (v as any).path) {
        map[id] = { path: (v as any).path, title: (v as any).title || id }
      }
    }
    return map
  } catch {
    return {}
  }
}

function writeWorkCache(map: Record<string, CachedWork>) {
  try {
    localStorage.setItem(WORK_PATHS_KEY, JSON.stringify(map))
  } catch {
    /* 快照写不进去不影响任何功能：它只是断网时的备用视图 */
  }
}

/** 用服务端结果整表覆盖快照：服务端少了一部，快照里就没有它 */
function replaceWorkCache(works: WorkMeta[]) {
  const map: Record<string, CachedWork> = {}
  for (const w of works) map[w.workId] = { path: w.path, title: w.title }
  writeWorkCache(map)
}

/** 打开成功后补一条（服务端此刻可能还没来得及把它列进 /list，比如刚新建） */
function cacheWorkPath(workId: string, path: string, title = '') {
  if (!workId || !path) return
  const map = readWorkCache()
  map[workId] = { path, title: title || map[workId]?.title || workId }
  writeWorkCache(map)
}

/** 本地已知作品（离线快照），只在 /list 不可达时使用 */
function getCachedWorks(): WorkMeta[] {
  return Object.entries(readWorkCache()).map(([workId, v]) => ({
    workId,
    title: v.title || workId,
    path: v.path,
  }))
}

function dedupeByPath(works: WorkMeta[]): WorkMeta[] {
  const byPath = new Map<string, WorkMeta>()
  for (const w of works) {
    if (w.workId && w.path && !byPath.has(w.path)) byPath.set(w.path, w)
  }
  return Array.from(byPath.values())
}

/**
 * 向服务端要作品清单；拿不到就返回 null（**不**在这里悄悄退回快照）。
 *
 * 分成两个函数是为了让"能不能拿过期数据兜底"这件事由调用方决定：
 * 下拉展示可以兜（看得见总比空白好），启动时"自动替用户打开一部书"不可以——
 * 拿一份不知道多久以前的路径去 /open，失败就是用户眼里的"作品打不开"。
 */
export async function listServerWorks(): Promise<WorkMeta[] | null> {
  try {
    const data = await projectApi.listProjects()
    if (!data?.success) return null
    const works = dedupeByPath(
      (data.data || [])
        .map((p: any) => ({
          workId: p.projectId || '',
          title: p.title || '',
          path: p.path || '',
          updatedAt: p.updatedAt,
        }))
        .filter((w: WorkMeta) => w.workId && w.path) // 无 ID / 无路径没法切换
    )
    replaceWorkCache(works) // 服务端整表覆盖快照：它少了一部，快照里就没有它
    return works
  } catch (err) {
    console.error('作品列表不可达:', err)
    return null
  }
}

/**
 * 作品清单：服务端是唯一来源；只有服务端不可达时才退回本地快照。
 *
 * 快照此前是"并进结果里的一份"，于是服务端已经删掉的作品还留在下拉里，
 * 点它就是「项目目录不存在」——缓存和被缓存的东西平起平坐，必然漂移。
 */
export async function listWorks(): Promise<WorkMeta[]> {
  const server = await listServerWorks()
  return server ?? dedupeByPath(getCachedWorks())
}

/** 根据打开的项目响应 + 章节列表，构造 Novel 并写入 store */
function hydrateNovel(project: any, chaptersData: any): Novel {
  // /chapters 只给元数据：正文留给 openChapter 单章拉取，这里不填占位空串，
  // 否则"未加载"和"这一章真是空的"在 store 里就分不出来了
  const chapters: Chapter[] = (chaptersData?.chapters || []).map((ch: any) => ({
    id: ch.id,
    title: ch.title,
    order: ch.order,
    wordCount: ch.word_count || 0,
    updatedAt: ch.updated_at,
  }))

  return {
    id: project.work_id,
    work_name: project.work_name,
    novel_genre: '',
    status: project.metadata?.status || 'draft',
    total_words: chapters.reduce((sum: number, ch: Chapter) => sum + ch.wordCount, 0),
    cover_image: undefined,
    chapters,
  }
}

/**
 * 向主进程认领「本窗口展示这部作品」。
 *
 * 返回 false = 这本书已经有活的窗口在展示了：主进程顺手聚焦了那个窗口，本窗口必须让位
 * （一作品一窗口）。此时还没水合 store、还没恢复 tab，让位是干净的。
 * 浏览器里没有多窗口，一律算认领成功。
 * 问不到归属（IPC 异常）也照常打开：宁可多开一个窗口，也不要把作品挡在门外。
 */
async function claimWindowWork(workId: string, workTitle: string): Promise<boolean> {
  const electronAPI = window.electronAPI
  if (!workId || !electronAPI?.setWindowWork) return true
  try {
    const res = (await electronAPI.setWindowWork(workId, workTitle)) as
      | { ownedElsewhere?: boolean }
      | undefined
    return !res?.ownedElsewhere
  } catch (err) {
    console.warn('认领作品窗口归属失败，按无冲突处理:', err)
    return true
  }
}

/** 按项目路径打开作品并水合到当前窗口 */
export async function loadWorkByPath(path: string): Promise<Novel | null> {
  try {
    const openRes = await apiClient.post('/api/project/open', { project_path: path })
    if (!openRes.data?.success || !openRes.data?.project) {
      const detail = openRes.data?.detail || openRes.data?.message
      toast.error(detail || '打开作品失败')
      return null
    }

    const project = openRes.data.project
    // 🔥 认领必须赶在写 store 之前：这本书归别人，本窗口就什么都别改。
    // 上一步的 /open 已经把后端的"当前作品"换成了它（那是进程级单例），
    // 归位靠主进程刚才那次 focus()：那个窗口收到焦点后按自己的路径再 sync 一次。
    if (!(await claimWindowWork(project.work_id, project.work_name))) {
      toast.info(`《${project.work_name || '这部作品'}》已在另一个窗口打开，已切到那个窗口`)
      return null
    }

    const chaptersRes = await projectApi.getChapters()
    // 🔥 getChapters 返回的即是 {success, chapters} 本体（无嵌套 .data），直接传入
    const novel = hydrateNovel(project, chaptersRes)

    const store = useNovelStore.getState()
    store.setLastOpenedProjectPath(path)
    store.setCurrentNovel(novel)
    // 🔥 恢复上次会话开着的章节 tab（关掉应用再打开，还是原来那几格）。
    // 必须在 setCurrentNovel 之后：快照按 work_id 取，而"这本书有哪些章"要等新作品进 store
    // 才知道 —— 拿旧作品的章节 id 去过滤，会把该恢复的全滤掉。
    // 不等正文：激活那一章由 openChapter 补拉，其余等点到时再拉，开应用不该压十几次请求。
    void store.restoreTabs()

    // 缓存 workId → path（作品下拉与断网兜底用）；窗口归属已在上面认领过
    cacheWorkPath(novel.id, path, novel.work_name)

    console.log(`✅ 已打开作品: ${novel.work_name}（${novel.chapters.length} 章）`)
    return novel
  } catch (err: any) {
    console.error('打开作品失败:', err)
    const detail = err?.response?.data?.detail || err?.message
    toast.error(detail || '打开作品失败')
    return null
  }
}

/**
 * 按作品 ID 打开：路径只从 /list 解析（列表不可达时才是本地快照）。
 *
 * 这里原本"优先本地缓存"，于是服务端已经把一部作品移走/删掉了，
 * 缓存里那条路径还在，切换就变成一次必然失败的 /open。
 */
export async function loadWorkById(workId: string): Promise<Novel | null> {
  const works = await listWorks()
  const target = works.find((w) => w.workId === workId)
  if (!target) {
    toast.error('未找到该作品，请从作品下拉里重新打开')
    return null
  }
  return loadWorkByPath(target.path)
}

/**
 * 「入库 / 找回作品」：选一个作品目录 → 收进作品库唯一根 → 打开它。
 *
 * 目录框开在作品库根目录，而不是 macOS 记住的"上次去过的地方"：开在别处时框里能看见的
 * 作品和下拉里的不是同一批（实测：列表 3 部、框里 2 部），作者以为丢了作品，其实只是没看见。
 * 选中库外目录时后端会把它移动进来（目录名换成 work_id）并顺手改掉绑定里的路径 ——
 * "作品有两个根"这件事从此没有来源：唯一的入口就是这里，而它只往一个地方收。
 */
export async function ingestAndOpenWork(): Promise<Novel | null> {
  const electronAPI = window.electronAPI
  if (!electronAPI?.openDirectory) {
    toast.error('当前环境不能选择目录，请把作品放进作品库后再打开')
    return null
  }

  let root = ''
  try {
    root = (await projectApi.getProjectsRoot()).path || ''
  } catch {
    // 拿不到根目录就退回系统默认位置：入库那一步仍然会把它收到正确的根里
  }

  const picked: string | undefined = (await electronAPI.openDirectory(root))?.filePaths?.[0]
  if (!picked) return null // 用户取消，不是错误

  let target = picked
  try {
    const res = await projectApi.ingestProject(picked)
    if (!res?.success || !res.path) {
      toast.error('入库失败：这个目录不是作品目录')
      return null
    }
    target = res.path
    if (res.moved) toast.success(`《${res.work_name || target}》已收入作品库`)
  } catch (err: any) {
    toast.error(err?.response?.data?.detail || '入库失败')
    return null
  }

  return loadWorkByPath(target)
}

/** 冲刷当前窗口未保存内容（切换作品窗口前调用，防止跨窗口双写） */
export async function flushPendingSave(): Promise<void> {
  const { currentChapter, saveChapterNow } = useNovelStore.getState()
  if (!currentChapter) return
  // 🔥 交给 saveChapterNow 判脏：它看的是「这一章的内容与磁盘是否一致」，
  // 而不是旧的 isEditing 计时器标记——防抖未到期时那个标记还是 false，会漏存。
  await saveChapterNow(currentChapter.id)
}

/**
 * 窗口获得焦点时同步后端「当前项目」为本窗口的作品
 *
 * 后端 project_context 是全局单例：多窗口共享一个后端时，只有聚焦窗口是"活动编辑者"。
 * 该调用轻量幂等（仅重新读取 project.json），不重新拉取章节，避免打断编辑状态。
 */
export async function syncBackendProject(): Promise<void> {
  const { currentNovel, lastOpenedProjectPath } = useNovelStore.getState()
  if (!currentNovel || !lastOpenedProjectPath) return
  try {
    await apiClient.post('/api/project/open', { project_path: lastOpenedProjectPath })
  } catch (err) {
    console.warn('聚焦同步项目失败:', err)
  }
}

/** 切换作品：冲刷保存后，让主进程聚焦已有窗口或新开窗口 */
export async function openWorkWindow(workId: string, workTitle: string): Promise<void> {
  if (workId === useNovelStore.getState().currentNovel?.id) return
  await flushPendingSave()
  const electronAPI = window.electronAPI
  if (electronAPI?.openWorkWindow) {
    await electronAPI.openWorkWindow(workId, workTitle)
  } else {
    // 浏览器兜底：直接当前窗口加载
    await loadWorkById(workId)
  }
}

/**
 * 重命名当前作品。成功返回 true。
 *
 * 后端只改 project.json 的 work_name，目录与 work_id 都不动；这里负责把新名字
 * 推给其余三个持有旧名的地方：store（标题栏/侧栏）、workId→title 缓存、窗口标题。
 * 少同步一处，就会出现"改了名字但某处还是旧的"——那正是这个功能之前的缺失形态。
 */
export async function renameCurrentWork(newName: string): Promise<boolean> {
  const name = newName.trim()
  const { currentNovel } = useNovelStore.getState()
  if (!currentNovel) {
    toast.error('请先打开一个作品')
    return false
  }
  if (!name) {
    toast.error('作品名称不能为空')
    return false
  }
  if (name === currentNovel.work_name) return true

  try {
    const res = await projectApi.renameWork(name)
    if (!res?.success) {
      toast.error(res?.detail || res?.message || '重命名作品失败')
      return false
    }

    useNovelStore.getState().renameCurrentNovel(name)
    const path = useNovelStore.getState().lastOpenedProjectPath
    if (path) cacheWorkPath(currentNovel.id, path, name)

    const electronAPI = window.electronAPI
    if (electronAPI?.setWindowWork) {
      electronAPI.setWindowWork(currentNovel.id, name).catch(() => {})
    }
    toast.success(`作品已重命名为《${name}》`)
    return true
  } catch (err: any) {
    console.error('重命名作品失败:', err)
    toast.error(err?.response?.data?.detail || err?.message || '重命名作品失败')
    return false
  }
}
