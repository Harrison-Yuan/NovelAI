/**
 * 大纲画布的**独立窗口**（这一扇窗口的根，与 `App.tsx` 平级）
 *
 * 作者 2026-11-03 一天里改了两次版面，两次都记着：
 * · 「画布使用弹窗形式，这样方便用户操作」⇒ 画布从主区那一档搬进一只 Radix 弹窗；
 * · 「**我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间编辑大纲画布**」
 *   ⇒ 弹窗整条撤掉（`components/outline/OutlineCanvasDialog.tsx` 删除，不留第二条通路），
 *     画布住进一只真的 `BrowserWindow`。
 *
 * 为什么弹窗不够：一块能摆 2000 条节点的编辑面，遮罩底下还是那扇 1400×900 的主窗口 ——
 * 作者要的"更大"其实是**这扇窗可以拖到另一块屏、可以最大化、可以与正文并排**。
 * 弹窗给不了并排：它盖住正文，而改大纲的人八成正写着那一章。
 *
 * ⚠️ 这一只文件**不 import 编辑台那一棵树**（`main.tsx` 按 hash 分叉，画布窗口里 `App.tsx`
 * 根本不挂载）。挂了就得到第二个工作台：水合、正文 autosave、右侧面板、`window:set-work`
 * 那些启动副作用会在这扇窗里再跑一遍，而"这本书归哪个窗口"会被问两次
 * （答案必须是"正文那个窗口"，见 `lib/outlineCanvasWindow.ts` 头部那条）。
 *
 * ⚠️ 这扇窗口**不认领作品归属**，也不调 `/api/project/open`：它只要那本书的**路径**
 * （`listWorks()` 那一张清单给），因为大纲那两条端点都收显式 `project_path`。
 * 顺手"打开"一次就把后端的当前作品换了 —— 而正文窗口可能正在写另一本书。
 *
 * 四条与容器本身有关的做法：
 * · **这扇窗要能整条拖走**：主进程把所有窗口的系统标题栏都藏掉了（mac 是 `hiddenInset`、
 *   Windows/Linux 是 `hidden` + `titleBarOverlay`），所以顶部那块 DOM **不会**自动变成可拖区域
 *   —— 拖动带必须自己声明（`WebkitAppRegion: 'drag'`，两端让位见 `lib/titleBar.ts`），
 *   见下面 `TitleBar`。少这一句，"能拖到另一块屏、与正文并排"就是空话。
 * · **Esc 归画布**：正在打字时它退编辑、没在打字时它**关这扇窗**（`canvas/engine/canvasShortcuts.ts`
 *   那两条分支 + `canvas/hooks/useCanvasKeys.ts` 里 `blur` 那一段的 `stopPropagation`）。
 *   容器这一头不再听任何键：一次按键只能有一个主人。
 * · **撤销栈只活在这扇窗里**：窗一关，组件的 Store 随之卸载，⌘Z 撤不到"关窗之前"的动作。
 *   内容不会因此丢（每一次编辑都逐条落盘），坐标也不会（视图态在卸载那一下追报一次，
 *   这一头接住就写进 localStorage —— 所有窗口同源，主窗口与画布窗口共用那一份按键）。
 * · **没有"点外面关掉"这一说**：这是一块编辑面，误点不该毁掉正在写的窗。关它有标题栏那枚红按钮、
 *   头部那枚「收起」、以及 Esc 三条明确的动作。
 *
 * 模板预览（2026-11-23）：模板库点中一个模板不再跳主区那页模板详情，而是把 `template=xxx`
 * 交给这扇窗（`#/outline-canvas?work=…&template=…`）——只读画模板的画布，头部给
 * 「套用此模板」，套用成功后才切回这本书自己的大纲。同一本书已有画布窗时，主进程把模板
 * 推给那一扇（`canvas:show-template`），不另开第二扇去争同一份 outline.json。
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { Loader2, Menu as MenuIcon, Download, RefreshCw, Undo2, X, HelpCircle } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { confirmDialog } from '@/components/ui/feedback'
import { outlineApi } from '@/api/world-bible.api'
import { novelApi } from '@/api/novel.api'
import { showAppMenuButton, titleBarInsets } from '@/lib/titleBar'
import { toast } from '@/stores/toast.store'
import { tokenRefreshManager } from '@/utils/tokenRefreshManager'

import { OutlineCanvas } from './components/outline/canvas/index.ts'
import type { CanvasPatch } from './components/outline/canvas/types.ts'
import {
  EMPTY_OUTLINE_VIEW,
  OUTLINE_CANVAS_MESSAGES,
  toCanvasData,
  toCanvasReceipt,
  toEntryPatch,
} from './components/outline/outlineCanvasBridge.ts'
import { loadViewState, saveViewState } from './components/outline/canvasViewStorage.ts'
import {
  CanvasNodeActions,
  CanvasNodeBadge,
  CanvasNodeStatus,
  CanvasPendingCount,
  type ChapterOption,
} from './components/outline/OutlineCanvasAdoption.tsx'
import { closeCanvasWindow, resolveWorkPath } from './lib/outlineCanvasWindow.ts'
import type { OutlineView } from './types/outline.types'

interface OutlineCanvasWindowProps {
  /** 从 hash 里读出来的作品 id；`null` = 这条路由没带作品（必须说出来，不许画一块空白窗）。 */
  workId: string | null
  /** 从 hash 里读出来的模板 id；有值 = 这扇窗开在模板预览（只读，头部给「套用此模板」）。 */
  templateId?: string | null
}

export function OutlineCanvasWindow({ workId, templateId }: OutlineCanvasWindowProps) {
  const [projectPath, setProjectPath] = useState('')
  const [workTitle, setWorkTitle] = useState('')
  const [resolving, setResolving] = useState(true)
  const [resolveError, setResolveError] = useState('')

  const [view, setView] = useState<OutlineView>(EMPTY_OUTLINE_VIEW)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState('')

  // 模板预览：`previewId` 是"现在该看哪个模板"，`preview` 是它读回来的只读数据
  const [previewId, setPreviewId] = useState<string | null>(templateId ?? null)
  const [preview, setPreview] = useState<{ id: string; title: string; view: OutlineView } | null>(
    null
  )
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError] = useState('')
  const [applying, setApplying] = useState(false)
  // 画布说明：折叠时只占标题栏里一枚小按钮，展开后在内容区上方**挤开**画布（不浮层遮挡）
  const [helpOpen, setHelpOpen] = useState(false)

  // 同一本书已有画布窗时，主进程把「看哪个模板」推给这一扇（`null` = 退出预览）
  useEffect(() => {
    const off = window.electronAPI?.onCanvasShowTemplate?.((payload) => {
      setPreviewId(payload.templateId ?? null)
    })
    return off
  }, [])

  /**
   * 先认路，再读书：这一扇窗口是新起的渲染进程，令牌要自己恢复一遍
   * （`App.tsx` 那一头也做这件事，但它在这扇窗里根本没挂载）。
   */
  useEffect(() => {
    let cancelled = false
    const boot = async () => {
      try {
        await tokenRefreshManager.restoreSession()
      } catch (error) {
        console.error('会话恢复异常:', error)
      }
      if (!workId) {
        setResolving(false)
        setResolveError(
          '这条画布路由没带作品编号 —— 请回到正文，从大纲面板那枚「画布」重新开一次。'
        )
        return
      }
      const found = await resolveWorkPath(workId)
      if (cancelled) return
      if (!found) {
        setResolveError(
          '没找到这部作品（它可能已被移走或删掉，也可能后端还没答上来）。画布上先不画，避免照着一份不认识的路径改出别的东西。'
        )
      } else {
        setProjectPath(found.path)
        setWorkTitle(found.title)
      }
      setResolving(false)
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [workId])

  const load = useCallback(async () => {
    if (!projectPath) return
    setLoading(true)
    try {
      setView(await outlineApi.getOutline(projectPath))
      setFailed('')
    } catch (error) {
      console.error('加载大纲失败:', error)
      setFailed(
        '这一次没读到大纲（后端没答上来）。这不等于这本书没有大纲 —— 画布上先不画，避免照着空态改出一本书。'
      )
    } finally {
      setLoading(false)
    }
  }, [projectPath])

  // 路径认出来之后读一次：作者可能刚让 agent 写过这本书，也可能在别处动过盘
  useEffect(() => {
    if (projectPath) void load()
  }, [projectPath, load])

  /** 唯一那条内容写通路：组件交一条通用补丁，这一头换成后端那一个请求体、再把回执换回去。 */
  const write = useCallback(
    async (patch: CanvasPatch) =>
      toCanvasReceipt(await outlineApi.patchEntry(projectPath, toEntryPatch(patch))),
    [projectPath]
  )

  // 章选项的显示名与顺序都来自后端那份映射（`chapter_labels` 按 `chapters.json` 的顺序建）；
  // 前端不自己拼「第N章」—— 删过章的书里顺序号与身份号不相等。
  const chapterOptions: ChapterOption[] = Object.entries(view.chapter_labels ?? {}).map(
    ([id, label]) => ({ id, label })
  )

  /** 作者改「这一场写进哪几章」：走条目级 update（与其余内容格同一扇门），落定后重读。 */
  const setChapters = useCallback(
    async (entryId: string, chapters: string[]) => {
      try {
        await write({
          collection: 'events',
          action: 'update',
          entry_id: entryId,
          fields: { chapters },
        })
        await load()
      } catch (error) {
        console.error('章绑定写入失败:', error)
        toast.error('这一次没写进去：后端没答上来。画布上看到的还不算数。')
      }
    },
    [write, load]
  )

  /**
   * 视图态按作品落 localStorage（所有窗口同一个 origin ⇒ 主窗口与这扇窗共用那一份键）。
   * 组件报过来的那一份**已经防抖过**，卸载前还追报一次，所以这里只管写。
   */
  const sink = useCallback(
    (state: Parameters<typeof saveViewState>[1]) => saveViewState(projectPath, state),
    [projectPath]
  )

  // 认不出路的时候不许挂画布：那会画出一块"能编辑但写不到任何一本书上"的假画布
  const defaultViewState = useMemo(
    () => (projectPath ? loadViewState(projectPath) : undefined),
    [projectPath]
  )

  // 预览哪份模板是唯一那条读路；换模板/退出预览都走这一个 effect
  useEffect(() => {
    if (!previewId) {
      setPreview(null)
      setPreviewError('')
      return
    }
    let cancelled = false
    const loadPreview = async () => {
      setPreviewLoading(true)
      try {
        const data = await novelApi.getOutlineTemplateDetail(previewId)
        if (cancelled) return
        if (!data?.view) {
          setPreview(null)
          setPreviewError('这个模板还没有画布数据，不能预览也不能套用。')
        } else {
          setPreview({
            id: previewId,
            title: data.title || data.name || '大纲模板',
            view: data.view as OutlineView,
          })
          setPreviewError('')
        }
      } catch (error) {
        if (cancelled) return
        const e = error as { backendMessage?: string; message?: string }
        setPreview(null)
        setPreviewError(e?.backendMessage || e?.message || '这个模板没读出来')
      } finally {
        if (!cancelled) setPreviewLoading(false)
      }
    }
    void loadPreview()
    return () => {
      cancelled = true
    }
  }, [previewId])

  // 这本书还剩什么：事件是故事内容，永远不覆盖；只剩分组/线时允许确认后替换骨架。
  // `loading` 期间不下结论（默认那份 view 是空壳，会把"还没读到"演成"这本书是空的"）。
  const hasEvents = !loading && view.event_count > 0
  // ⚠️ `unknown_keys` 必须算进这一格：盘上只有"模型没格子放"的内容（旧那本的 volumes /
  // logline、agent 自创的形状）时四张列表全空，不认它就等于连确认弹窗都不弹、直接让模板
  // 把那份内容整份盖掉 —— 而后端那道闸现在认，结果是套用只收一个 409，界面还说不清为什么。
  const hasStructure =
    !loading &&
    !hasEvents &&
    (view.group_count > 0 ||
      view.thread_count > 0 ||
      view.edges.length > 0 ||
      view.unknown_keys.length > 0)

  /** 把预览中的模板写进这本书；拒绝理由原样念出来。 */
  const applyPreview = async () => {
    if (!preview?.id) return
    if (hasEvents) {
      toast.warning(`这本书还有 ${view.event_count} 场戏，模板不会覆盖已有故事内容`)
      return
    }
    if (hasStructure) {
      // 那句话必须点名**实际还剩什么**：只剩"没格子放"的内容时说"还留着 0 个分组、0 条线"，
      // 作者读到的是"没什么可丢的"，而这一次确认按下去要丢的正是那几格。
      const left: string[] = []
      if (view.group_count > 0) left.push(`${view.group_count} 个分组`)
      if (view.thread_count > 0) left.push(`${view.thread_count} 条线`)
      if (view.edges.length > 0) left.push(`${view.edges.length} 条因果边`)
      if (view.unknown_keys.length > 0) {
        left.push(
          `${view.unknown_keys.length} 处系统里没有格子放的内容（${view.unknown_keys
            .slice(0, 3)
            .map((k) => k.key)
            .join('、')}）`
        )
      }
      const ok = await confirmDialog({
        title: '替换现有的大纲骨架？',
        message:
          `这本书已经没有场戏，但还留着 ${left.join('、')}。` +
          '套用模板会把这些整份替换掉，不能撤销。',
        confirmText: '替换并套用',
        danger: true,
      })
      if (!ok) return
    }
    setApplying(true)
    setPreviewError('')
    try {
      const result = await novelApi.applyOutlineTemplate(preview.id, projectPath, hasStructure)
      toast.success(result?.message || '已套用模板')
      // 退出预览 → 屏幕切回这本书自己的大纲（后端刚写进去的那一份）
      setPreviewId(null)
      await load()
    } catch (error) {
      const e = error as { backendMessage?: string; message?: string }
      setPreviewError(e?.backendMessage || e?.message || '套用模板失败')
    } finally {
      setApplying(false)
    }
  }

  // 标题栏那句书名（模板预览时说的是模板名，别让它看起来像这本书的大纲）
  const barTitle = previewId
    ? `模板预览${preview?.title ? ` · ${preview.title}` : ''}`
    : workTitle
      ? `《${workTitle}》· 大纲画布`
      : '大纲画布'

  if (resolving) {
    return (
      <WindowShell title={barTitle}>
        <Spinner text="正在认这部作品…" />
      </WindowShell>
    )
  }
  if (resolveError || !projectPath) {
    return (
      <WindowShell title={barTitle}>
        <div className="border-b border-line-1 bg-warning/10 px-4 py-3 text-[12px] leading-relaxed text-warning">
          {resolveError || '没有可用的作品路径。'}
        </div>
      </WindowShell>
    )
  }

  return (
    // 窗的底 = 场地那一档纸（`--paper-field`）：加载与报错时露出来的就是它，不写颜色字面量
    <div className="flex h-screen flex-col bg-paper-field">
      <TitleBar
        title={barTitle}
        hintTitle={projectPath}
        hint={
          previewId
            ? '这是模板的画布预览（只读）。点「套用此模板」才会写进这本书；后端只允许写空大纲，已有内容时会被拒绝。'
            : '主线从左到右是叙事顺序；场戏能分叉、合入，分组与线是标签，不占排布。' +
              '改动逐条落盘，坐标与视角只留在这台机器上。' +
              '关掉这扇窗之后，⌘Z 撤不到关窗之前的动作（内容不受影响，都已落盘）。'
        }
        actions={
          <>
            {previewId ? (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  onClick={() => void applyPreview()}
                  disabled={applying || !preview || loading || hasEvents}
                  title={
                    hasEvents
                      ? `这本书还有 ${view.event_count} 场戏；模板不会覆盖已有故事内容`
                      : hasStructure
                        ? '这本书没有场戏，但套用会替换现有的分组与线（点击后会再确认）'
                        : '把这份结构写进这本书'
                  }
                >
                  {applying ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Download className="h-3.5 w-3.5" />
                  )}
                  <span className="ml-1 text-[11px]">套用此模板</span>
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  onClick={() => setPreviewId(null)}
                  title="退出模板预览，回到这本书自己的大纲"
                >
                  <Undo2 className="h-3.5 w-3.5" />
                  <span className="ml-1 text-[11px]">退出预览</span>
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  onClick={() => {
                    closeCanvasWindow()
                    toast.info('已收起大纲画布')
                  }}
                  title="收起画布（Esc）"
                >
                  <X className="h-3.5 w-3.5" />
                  <span className="ml-1 text-[11px]">收起</span>
                </Button>
              </>
            ) : (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  onClick={() => void load()}
                  disabled={loading}
                  title="重新读取（后端说「先刷新」之后就按这枚）"
                >
                  {loading ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  <span className="ml-1 text-[11px]">重新读取</span>
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="shrink-0"
                  onClick={() => {
                    closeCanvasWindow()
                    toast.info('已收起大纲画布')
                  }}
                  title="收起画布（Esc）"
                >
                  <X className="h-3.5 w-3.5" />
                  <span className="ml-1 text-[11px]">收起</span>
                </Button>
              </>
            )}
            <Button
              variant="ghost"
              size="sm"
              className="shrink-0"
              onClick={() => setHelpOpen((open) => !open)}
              title="画布说明（四层模型与三种基本操作）"
            >
              <HelpCircle className="h-3.5 w-3.5" />
              <span className="ml-1 text-[11px]">{helpOpen ? '收起说明' : '说明'}</span>
            </Button>
          </>
        }
      />

      {/* 画布说明：展开时**在流内挤开画布**（不浮层、不遮挡可视区域）；折叠时只留标题栏那枚按钮 */}
      {helpOpen && (
        <section className="max-h-64 shrink-0 overflow-y-auto border-b border-line-1 bg-paper-card px-4 py-3 text-[12px] leading-relaxed text-ink-secondary">
          <p className="font-medium text-ink-primary">四层各管什么</p>
          <ul className="mt-1 space-y-1">
            <li>
              <b>一场戏</b>：一次状态变化——谁做了什么，局面因此变成什么。设定、阵容、目的不算一场戏。
            </li>
            <li>
              <b>边</b>：因果。主线边连读者顺序；并列、支线、设定挂靠走虚线分支。
            </li>
            <li>
              <b>分组</b>：阶段/卷，带一个 goal；它只是标签，不改变排布。
            </li>
            <li>
              <b>线</b>：跨多场戏的变化轨迹（人物弧/矛盾/伏笔），把场戏勾进线里。
            </li>
          </ul>
          <p className="mt-2 font-medium text-ink-primary">三种基本操作</p>
          <ul className="mt-1 space-y-1">
            <li>
              ① 摆场戏：先写「这一场发生什么」；② 连因果：从一张卡拖到另一张；③
              打标签：在「分组与线」里建标签并勾成员。
            </li>
            <li>
              建议顺序：先摆场戏 → 串唯一主线 → 补分支 → 建分组/线 →
              填九格。空格就留空，不要复述「写」。
            </li>
          </ul>
          <button
            onClick={() => setHelpOpen(false)}
            className="mt-2 text-[11px] text-brand-500 hover:text-brand-600"
          >
            收起说明
          </button>
        </section>
      )}

      {!previewId && failed && (
        <div className="border-b border-line-1 bg-warning/10 px-4 py-2 text-[11px] leading-relaxed text-warning">
          {failed}
        </div>
      )}

      {previewId && previewError && (
        <div className="border-b border-line-1 bg-warning/10 px-4 py-2 text-[11px] leading-relaxed text-warning">
          {previewError}
        </div>
      )}

      {/* 卡底与抽屉底共用 `renderNodeStatus` 那一只插槽：改法定夺成功之后走 `load`
          （就是标题栏那枚「重新读取」，`outlineApi.getOutline` 那一条读路）——
          采纳换掉的是内容那几格，只有重读才让屏幕跟着磁盘走，本地清那一格不算。
          ⚠️ 画布自己那条老规矩照旧：作者手上还有没落盘的编辑（dirty/saving）时它不拿读数覆盖画布，
          那一条改法下一次重读就补上 —— 不让正在敲的字凭空没了。 */}
      <div className="min-h-0 flex-1">
        {previewId ? (
          previewLoading ? (
            <Spinner text="读取模板…" />
          ) : preview ? (
            <div className="flex h-full flex-col">
              <div className="border-b border-line-1 bg-brand-500/5 px-3 py-1.5 text-[11px] leading-relaxed text-ink-secondary">
                只读预览：套用只对空大纲生效；这本书已有大纲内容时，后端会拒绝，盘上一个字都不会改。
              </div>
              {preview && preview.view.event_count === 0 && (
                <div className="border-b border-line-1 bg-brand-500/5 px-3 py-1.5 text-[11px] leading-relaxed text-ink-secondary">
                  这是<b>结构模板</b>：套用后只有分组与线（骨架），不会自动生出场戏 ——
                  那几场要你自己摆。
                </div>
              )}
              {hasEvents && (
                <div className="border-b border-line-1 bg-warning/10 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
                  这本书还有 {view.event_count} 场戏，「套用此模板」已停用 ——
                  模板不会覆盖已有故事内容。先在画布上把场戏删空，或换一本空作品。
                </div>
              )}
              {hasStructure && (
                <div className="border-b border-line-1 bg-brand-500/5 px-3 py-1.5 text-[11px] leading-relaxed text-ink-secondary">
                  这本书已经没有场戏，但还留着 {view.group_count} 个分组、{view.thread_count} 条线。
                  套用会把这套骨架整份替换掉，点击「套用此模板」后会再确认。
                </div>
              )}
              <div className="min-h-0 flex-1">
                <OutlineCanvas
                  data={toCanvasData(preview.view)}
                  readOnly
                  messages={OUTLINE_CANVAS_MESSAGES}
                />
              </div>
            </div>
          ) : (
            <div className="flex h-full items-center justify-center px-6 text-center text-[12px] leading-relaxed text-ink-tertiary">
              {previewError || '这个模板没有画布可看。'}
            </div>
          )
        ) : loading && projectPath ? (
          <Spinner text="读取大纲…" />
        ) : (
          <OutlineCanvas
            data={toCanvasData(view)}
            onPatch={write}
            defaultViewState={defaultViewState}
            onViewStateChange={sink}
            onRequestClose={() => closeCanvasWindow()}
            newGroupFields={{ name: '新的一组' }}
            newThreadFields={{ name: '新的一条线' }}
            messages={OUTLINE_CANVAS_MESSAGES}
            renderNodeBadge={(node) => <CanvasNodeBadge node={node} />}
            renderNodeActions={(node, ctx) => (
              <CanvasNodeActions
                node={node}
                ctx={ctx}
                chapters={chapterOptions}
                onSetChapters={(entryId, ids) => void setChapters(entryId, ids)}
              />
            )}
            renderNodeStatus={(node) => (
              <CanvasNodeStatus node={node} onProposalResolved={() => void load()} />
            )}
            renderToolbarExtra={(rows) => <CanvasPendingCount rows={rows} />}
            renderHeader={() => <OutlineDocBanner view={view} />}
          />
        )}
      </div>
    </div>
  )
}

/**
 * 画布窗口那条头部 —— 它同时是**唯一的拖动带**
 *
 * ⚠️ 为什么必须自己声明：主进程把所有窗口的系统标题栏都藏掉了（mac `hiddenInset`、
 * Windows/Linux `hidden` + `titleBarOverlay`），顶部那块 DOM **不会**自动变成可拖区域。
 * 编辑台那一侧的拖动带住在 `components/layout/TabBar.tsx`（整条 `drag`、只有真控件 `no-drag`）
 * —— 画布窗口不挂 `App`，那条带子在这儿根本不存在，所以**这里必须再来一条**，
 * 否则这扇窗开出来是"推不走"的：作者要的"能拖到另一块屏、与正文并排"当场没了。
 * 两端的让位（mac 左让红绿灯 70px、Windows 右让系统按钮）一律取 `lib/titleBar.ts`，不再各抄一份。
 */
function TitleBar({
  title,
  hint,
  hintTitle,
  actions,
}: {
  title: string
  hint?: string
  hintTitle?: string
  actions?: ReactNode
}) {
  return (
    <header
      // 标题条与画布是同一件东西的两层：底走卡面那一档纸（`--paper-card`），
      // 细线走 `line-1` —— 两边都指回 `index.css` 那一族，这里**不写任何颜色字面量**，
      // 深浅两档由 token 自己换，不需要 `dark:` 补丁（那是"同一个颜色维护两处"的旧写法）。
      className="flex h-10 shrink-0 items-center gap-3 border-b border-line-1 bg-paper-card pr-4"
      style={{ WebkitAppRegion: 'drag', ...titleBarInsets } as React.CSSProperties}
    >
      {/* 应用菜单入口：只在 Windows/Linux —— 标题栏自绘后没有原生菜单栏了 */}
      {showAppMenuButton && (
        <button
          onClick={() => window.electronAPI?.popupMenu()}
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-ink-secondary hover:bg-surface-3 hover:text-ink-primary transition-colors"
          style={{ WebkitAppRegion: 'no-drag' } as React.CSSProperties}
          title="应用菜单"
        >
          <MenuIcon className="w-4 h-4" />
        </button>
      )}
      <span className="shrink-0 select-none text-[13px] font-medium text-ink-primary">{title}</span>
      {hint && (
        <span
          className="min-w-0 flex-1 select-none truncate text-[11px] text-ink-tertiary"
          title={hintTitle}
        >
          {hint}
        </span>
      )}
      {actions && (
        <div
          className="flex shrink-0 items-center gap-1"
          style={{ WebkitAppRegion: 'no-drag' } as React.CSSProperties}
        >
          {actions}
        </div>
      )}
    </header>
  )
}

function WindowShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex h-screen flex-col bg-paper-field">
      <TitleBar title={title} />
      {children}
    </div>
  )
}

function Spinner({ text }: { text: string }) {
  return (
    <div className="flex h-full items-center justify-center text-ink-tertiary">
      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      {text}
    </div>
  )
}

/**
 * 盘上那份大纲"读出来是什么样"的三句真话（各是一格，一句都不合并）。
 *
 * 这一族字段存在的唯一理由就是让界面**能**说这三句：少了任何一句，那一格的内容就在界面上
 * 凭空消失一次（面板那笔账 N47 刚付过 —— "读不懂 ≠ 没有"）。
 * 上一版这三句长在画布组件里，而它们说的是**这份读数**，不是画布的形状 ⇒ 留在项目这一头。
 */
function OutlineDocBanner({ view }: { view: OutlineView }) {
  if (!view.exists) {
    return (
      <div className="border-b border-line-1 px-3 py-1.5 text-[11px] leading-relaxed text-ink-tertiary">
        这本书还没有大纲文件 —— 按 <kbd>Enter</kbd> 摆第一条。（盘上那份有字的{' '}
        <code>story_outline.md</code> 是给人看的伴生草稿、不是另一份大纲：作者定过， 大纲的真值只住{' '}
        <code>outline.json</code>。）
      </div>
    )
  }
  if (!view.parsable) {
    return (
      <div className="border-b border-line-1 bg-warning/5 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
        这份大纲在盘上，但系统读不出来：{view.parse_error || '未知原因'}。 内容没被改动也没被删 ——
        是我们对不上它的形状，所以画布上画不出它。
      </div>
    )
  }
  if (view.unknown_keys.length) {
    return (
      <div className="border-b border-line-1 bg-warning/5 px-3 py-1.5 text-[11px] leading-relaxed text-warning">
        另有 {view.unknown_keys.length} 处内容，系统里没有格子能放它们：
        {view.unknown_keys.map((d) => `${d.key}（${d.shape}）`).join('、')}。
        它们确实写在盘上、一个字都没被改，这里只是画不出来。
      </div>
    )
  }
  return null
}
