/**
 * 大纲管理面板（全新模块 - 使用世界圣经 API）
 * 
 * 功能：
 * 1. 卷管理
 * 2. 篇章管理
 * 3. 情节点管理
 * 4. 层级结构展示
 */

import { useState, useEffect } from 'react'
import { Plus, ChevronRight, ChevronDown, BookOpen, FileText, Circle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { outlineApi } from '@/api/world-bible.api'

interface OutlinePanelProps {
  projectPath: string
}

export function OutlinePanel({ projectPath }: OutlinePanelProps) {
  const [outline, setOutline] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [expandedVolumes, setExpandedVolumes] = useState<Set<string>>(new Set())
  const [expandedArcs, setExpandedArcs] = useState<Set<string>>(new Set())

  // 加载大纲
  const loadOutline = async () => {
    try {
      setLoading(true)
      const response = await outlineApi.getOutline(projectPath)
      setOutline(response.data)
      
      // 默认展开所有卷
      if (response.data.volumes) {
        const volumeIds = response.data.volumes.map((v: any) => v.id)
        setExpandedVolumes(new Set(volumeIds))
      }
      
      console.log('✅ 加载大纲成功')
    } catch (error) {
      console.error('❌ 加载大纲失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadOutline()
    }
  }, [projectPath])

  // 切换卷展开状态
  const toggleVolume = (volumeId: string) => {
    const newExpanded = new Set(expandedVolumes)
    if (newExpanded.has(volumeId)) {
      newExpanded.delete(volumeId)
    } else {
      newExpanded.add(volumeId)
    }
    setExpandedVolumes(newExpanded)
  }

  // 切换篇章展开状态
  const toggleArc = (arcId: string) => {
    const newExpanded = new Set(expandedArcs)
    if (newExpanded.has(arcId)) {
      newExpanded.delete(arcId)
    } else {
      newExpanded.add(arcId)
    }
    setExpandedArcs(newExpanded)
  }

  if (loading) {
    return (
      <div className="w-[400px] bg-white border-l border-gray-200 flex items-center justify-center h-full">
        <div className="text-sm text-gray-500">加载中...</div>
      </div>
    )
  }

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold">大纲管理</h2>
          <Button size="sm">
            <Plus className="h-4 w-4 mr-1" />
            新建卷
          </Button>
        </div>
      </div>

      {/* 大纲树 */}
      <ScrollArea className="flex-1 p-4">
        {!outline?.volumes || outline.volumes.length === 0 ? (
          <div className="text-center text-sm text-gray-500 py-8">
            暂无大纲
          </div>
        ) : (
          <div className="space-y-2">
            {outline.volumes.map((volume: any) => (
              <div key={volume.id}>
                {/* 卷 */}
                <div
                  className="flex items-center gap-2 p-2 rounded hover:bg-gray-50 cursor-pointer"
                  onClick={() => toggleVolume(volume.id)}
                >
                  {expandedVolumes.has(volume.id) ? (
                    <ChevronDown className="h-4 w-4 text-gray-400" />
                  ) : (
                    <ChevronRight className="h-4 w-4 text-gray-400" />
                  )}
                  <BookOpen className="h-4 w-4 text-blue-500" />
                  <span className="font-medium text-sm">{volume.title}</span>
                </div>

                {/* 篇章列表 */}
                {expandedVolumes.has(volume.id) && volume.arcs && (
                  <div className="ml-6 space-y-1 mt-1">
                    {volume.arcs.map((arc: any) => (
                      <div key={arc.id}>
                        {/* 篇章 */}
                        <div
                          className="flex items-center gap-2 p-2 rounded hover:bg-gray-50 cursor-pointer"
                          onClick={() => toggleArc(arc.id)}
                        >
                          {expandedArcs.has(arc.id) ? (
                            <ChevronDown className="h-3 w-3 text-gray-400" />
                          ) : (
                            <ChevronRight className="h-3 w-3 text-gray-400" />
                          )}
                          <FileText className="h-3 w-3 text-green-500" />
                          <span className="text-sm">{arc.title}</span>
                        </div>

                        {/* 情节点列表 */}
                        {expandedArcs.has(arc.id) && arc.plot_points && (
                          <div className="ml-6 space-y-1 mt-1">
                            {arc.plot_points.map((point: any) => (
                              <div
                                key={point.id}
                                className="flex items-center gap-2 p-2 rounded hover:bg-gray-50 cursor-pointer"
                              >
                                <Circle className="h-2 w-2 text-gray-400 fill-current" />
                                <span className="text-xs text-gray-700">{point.title}</span>
                                {point.chapter_range && (
                                  <span className="text-xs text-gray-400">
                                    ({point.chapter_range})
                                  </span>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </ScrollArea>
    </div>
  )
}
