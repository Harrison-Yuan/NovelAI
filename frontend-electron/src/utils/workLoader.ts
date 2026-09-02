/**
 * 作品加载工具（多窗口共享）
 *
 * 职责：
 * 1. 按 path / workId 打开作品并水合到 store（open_project → 章节列表 → setCurrentNovel）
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

interface CachedWork {
  path: string
  title: string
}

// workId → 项目路径/标题 缓存（localStorage）
// 离线 / 未登录时，作品切换下拉仍能展示本地已知作品
const WORK_PATHS_KEY = 'novel.workPaths'

export function getCachedWorkMap(): Record<string, CachedWork> {
  try {
    const raw = JSON.parse(localStorage.getItem(WORK_PATHS_KEY) || '{}')
    const map: Record<string, CachedWork> = {}
    for (const [id, v] of Object.entries(raw)) {
      if (typeof v === 'string') {
        map[id] = { path: v, title: id } // 兼容旧格式（仅存路径）
      } else if (v && typeof v === 'object' && (v as any).path) {
        map[id] = { path: (v as any).path, title: (v as any).title || id }
      }
    }
    return map
  } catch {
    return {}
  }
}

export function cacheWorkPath(workId: string, path: string, title = '') {
  if (!workId || !path) return
  const map = getCachedWorkMap()
  // 🔥 同一路径已映射到其他 workId（重复导入生成了新 id）→ 移除旧键，避免同一作品出现两条
  for (const [id, v] of Object.entries(map)) {
    if (id !== workId && v.path === path) delete map[id]
  }
  map[workId] = { path, title: title || map[workId]?.title || workId }
  try {
    localStorage.setItem(WORK_PATHS_KEY, JSON.stringify(map))
  } catch {
    /* 忽略存储失败 */
  }
}

export function getWorkPathById(workId: string): string | undefined {
  return getCachedWorkMap()[workId]?.path
}

/** 本地已知作品（缓存），按最近写入顺序 */
export function getCachedWorks(): WorkMeta[] {
  return Object.entries(getCachedWorkMap()).map(([workId, v]) => ({
    workId,
    title: v.title || workId,
    path: v.path,
  }))
}

/**
 * 列出账号作品（API 优先）并合并本地缓存：
 * - 已登录：API 返回绑定的作品 + 缓存中尚未绑定的本地作品（如未登录时导入的）
 * - 未登录/离线：仅返回本地缓存，作品列表不为空
 */
export async function listWorks(): Promise<WorkMeta[]> {
  const cached = getCachedWorks()
  try {
    const data = await projectApi.listProjects()
    if (data?.success) {
      const apiWorks: WorkMeta[] = (data.data || [])
        .map((p: any) => ({
          workId: p.projectId || '',
          title: p.title || '',
          path: p.path || '',
          updatedAt: p.updatedAt,
        }))
        .filter((w: WorkMeta) => w.workId && w.path) // 过滤无效条目（无 ID / 无路径无法切换）
      // 防御性去重（按 workId）
      const uniqueApi = Array.from(
        new Map(apiWorks.map((w: WorkMeta) => [w.workId, w])).values()
      )
      const seen = new Set(uniqueApi.map((w: WorkMeta) => w.workId))
      const merged = [...uniqueApi, ...cached.filter((w) => w.workId && w.path && !seen.has(w.workId))]
      // 🔥 最终按路径去重：同一项目路径只保留一条（API 条目优先），
      // 兼容历史重复导入遗留的旧 work_id 缓存
      const byPath = new Map<string, WorkMeta>()
      for (const w of merged) {
        if (!byPath.has(w.path)) byPath.set(w.path, w)
      }
      return Array.from(byPath.values())
    }
  } catch (err) {
    console.error('加载作品列表失败（回退本地缓存）:', err)
  }
  // 回退缓存同样按路径去重
  const byPath = new Map<string, WorkMeta>()
  for (const w of cached.filter((w) => w.workId && w.path)) {
    if (!byPath.has(w.path)) byPath.set(w.path, w)
  }
  return Array.from(byPath.values())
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
    const chaptersRes = await projectApi.getChapters()
    // 🔥 getChapters 返回的即是 {success, chapters} 本体（无嵌套 .data），直接传入
    const novel = hydrateNovel(project, chaptersRes)

    const store = useNovelStore.getState()
    store.setLastOpenedProjectPath(path)
    store.setCurrentNovel(novel)

    // 缓存 workId → path/title，并通知主进程注册窗口归属
    cacheWorkPath(novel.id, path, novel.work_name)
    const electronAPI = (window as any)?.electronAPI
    if (electronAPI?.setWindowWork) {
      electronAPI.setWindowWork(novel.id, novel.work_name).catch(() => {})
    }

    console.log(`✅ 已打开作品: ${novel.work_name}（${novel.chapters.length} 章）`)
    return novel
  } catch (err: any) {
    console.error('打开作品失败:', err)
    const detail = err?.response?.data?.detail || err?.message
    toast.error(detail || '打开作品失败')
    return null
  }
}

/** 按作品 ID 打开：优先本地缓存路径，其次从作品列表解析 */
export async function loadWorkById(workId: string): Promise<Novel | null> {
  const cached = getWorkPathById(workId)
  if (cached) return loadWorkByPath(cached)

  const works = await listWorks()
  const target = works.find((w) => w.workId === workId)
  if (!target) {
    toast.error('未找到该作品，请从作品管理中重新打开')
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
  const electronAPI = (window as any)?.electronAPI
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
  const electronAPI = (window as any)?.electronAPI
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

    const electronAPI = (window as any)?.electronAPI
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
