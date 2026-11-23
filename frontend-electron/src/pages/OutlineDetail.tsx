/**
 * 大纲模板详情页
 *
 * 只做两件事：**看**（只读画布）与**套用**（仅空大纲可写，后端硬校验）。
 *
 * 旧版这一页画的是 `mindMap` 那棵树，右上角「使用模板」没有 onClick —— 一条从
 * "看"到"用"都没有的通路。现在模板的唯一形状是画布：后端把推导好的 canvas 投影成
 * 与 `GET /api/outline` 同一份读数（`view`），这一页照着它画。
 */

import { useEffect, useMemo, useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { novelApi } from '@/api/novel.api'
import { toast } from '@/stores/toast.store'
import { OutlineCanvas } from '@/components/outline/canvas'
import {
  OUTLINE_CANVAS_MESSAGES,
  toCanvasData,
} from '@/components/outline/outlineCanvasBridge'
import type { OutlineView } from '@/types/outline.types'
import { Button } from '@/components/ui/button'
import { ArrowLeft, Download, FileText, Loader2, Sparkles } from 'lucide-react'

interface TemplateDetail {
  id: string
  title?: string
  name?: string
  description?: string
  author?: string
  usageCount?: number
  hasCanvas?: boolean
  view?: OutlineView
}

export function OutlineDetail() {
  const { currentTemplateId, setCurrentView } = useNovelStore()
  const projectPath = useNovelStore((s) => s.lastOpenedProjectPath) || ''
  const [template, setTemplate] = useState<TemplateDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [applying, setApplying] = useState(false)

  useEffect(() => {
    if (!currentTemplateId) {
      setLoading(false)
      return
    }

    let cancelled = false
    const loadTemplate = async () => {
      try {
        setLoading(true)
        const data = await novelApi.getOutlineTemplateDetail(currentTemplateId)
        if (!cancelled) setTemplate(data)
      } catch (err) {
        console.error('加载模板详情失败:', err)
        if (!cancelled) setError('加载模板详情失败')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadTemplate()
    return () => {
      cancelled = true
    }
  }, [currentTemplateId])

  const data = useMemo(
    () => (template?.view ? toCanvasData(template.view) : null),
    [template]
  )

  const apply = async () => {
    if (!template || !projectPath) return
    setApplying(true)
    setError('')
    try {
      const result = await novelApi.applyOutlineTemplate(template.id, projectPath)
      toast.success(result?.message || '已套用模板')
      setCurrentView('editor')
    } catch (err) {
      // 后端的拒绝（409 已有大纲 / 400 没有画布数据）必须原样念出来，
      // 折成一句"失败了"会让作者以为可以再点一次
      const e = err as { backendMessage?: string; message?: string }
      setError(e?.backendMessage || e?.message || '套用模板失败')
    } finally {
      setApplying(false)
    }
  }

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-8 h-8 mx-auto text-primary animate-spin mb-4" />
          <p className="text-muted-foreground">加载中...</p>
        </div>
      </div>
    )
  }

  if (!template) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="text-center">
          <FileText className="w-16 h-16 mx-auto text-muted-foreground/30 mb-4" />
          <p className="text-muted-foreground">{error || '模板不存在'}</p>
          <Button variant="outline" className="mt-4" onClick={() => setCurrentView('editor')}>
            <ArrowLeft className="w-4 h-4 mr-2" />
            返回
          </Button>
        </div>
      </div>
    )
  }

  const title = template.title || template.name || ''
  const canApply = Boolean(template.hasCanvas)

  return (
    <div className="h-full flex flex-col bg-background">
      {/* 头部 */}
      <div className="flex-none border-b bg-card">
        <div className="px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <Button variant="ghost" size="sm" onClick={() => setCurrentView('editor')}>
                <ArrowLeft className="w-4 h-4 mr-2" />
                返回
              </Button>

              <div className="border-l h-8" />

              <div>
                <h1 className="text-xl font-bold flex items-center gap-2">
                  <Sparkles className="w-5 h-5 text-primary" />
                  {title}
                </h1>
                <p className="text-sm text-muted-foreground mt-1">{template.description}</p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {template.view && (
                <span className="text-xs text-muted-foreground mr-2">
                  {template.view.event_count} 场戏 · {template.view.group_count} 分组 ·{' '}
                  {template.view.thread_count} 条线
                </span>
              )}
              <Button
                size="sm"
                onClick={apply}
                disabled={!canApply || applying || !projectPath}
                title={
                  !projectPath
                    ? '先打开一部作品再套用'
                    : canApply
                      ? '把这份画布套进当前作品（已有大纲时不会覆盖）'
                      : '这个模板还没有画布数据'
                }
              >
                {applying ? (
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Download className="w-4 h-4 mr-2" />
                )}
                使用模板
              </Button>
            </div>
          </div>
        </div>
        {error && (
          <p className="px-6 pb-3 text-xs leading-relaxed text-warning">{error}</p>
        )}
      </div>

      {/* 画布内容区 */}
      <div className="flex-1 min-h-0 overflow-hidden">
        {data ? (
          <OutlineCanvas data={data} readOnly messages={OUTLINE_CANVAS_MESSAGES} />
        ) : (
          <div className="h-full flex items-center justify-center">
            <div className="text-center max-w-sm">
              <FileText className="w-16 h-16 mx-auto text-muted-foreground/30 mb-4" />
              <p className="text-muted-foreground">这个模板还没有画布数据</p>
              <p className="text-xs text-muted-foreground/70 mt-2 leading-relaxed">
                目前只为「开头模板」「细纲模板」推导了画布；其余模板只作写作方法参考，暂不能套用。
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
