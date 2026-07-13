/**
 * 伏笔追踪面板组件（世界圣经版）
 */

import React, { useState, useEffect } from 'react'
import { Clock, CheckCircle, AlertCircle, ChevronRight, ChevronDown } from 'lucide-react'
import { useNovelStore } from '@/stores/novel.store'
import {
  getUnresolvedForeshadowing,
  getForeshadowingList,
  getEventTimeline,
  markEventResolved,
  type ForeshadowingEvent,
  type EventTimeline
} from '@/api/knowledge-graph.api'

interface ForeshadowingPanelProps {
  workId: string
  onChapterClick?: (chapterId: string) => void
}

export const ForeshadowingPanel: React.FC<ForeshadowingPanelProps> = ({
  workId: _workId,
  onChapterClick
}) => {
  const { lastOpenedProjectPath } = useNovelStore()
  const [events, setEvents] = useState<ForeshadowingEvent[]>([])
  const [loading, setLoading] = useState(false)
  const [filter, setFilter] = useState<'all' | 'unresolved'>('unresolved')
  const [expandedEvents, setExpandedEvents] = useState<Set<string>>(new Set())
  const [timelines, setTimelines] = useState<Record<string, EventTimeline>>({})

  const projectPath = lastOpenedProjectPath || ''

  // 加载伏笔列表
  const loadForeshadowing = async () => {
    if (!projectPath) return
    setLoading(true)
    try {
      const result = filter === 'unresolved'
        ? await getUnresolvedForeshadowing(projectPath)
        : await getForeshadowingList(projectPath)

      setEvents(result?.foreshadowing || [])
    } catch (error) {
      console.error('加载伏笔失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadForeshadowing()
    }
  }, [projectPath, filter])

  // 展开/收起事件
  const toggleEvent = async (eventId: string) => {
    const newExpanded = new Set(expandedEvents)

    if (newExpanded.has(eventId)) {
      newExpanded.delete(eventId)
    } else {
      newExpanded.add(eventId)

      // 加载时间线
      if (!timelines[eventId]) {
        try {
          const timeline = await getEventTimeline(projectPath, eventId)
          if (timeline) {
            setTimelines(prev => ({ ...prev, [eventId]: timeline }))
          }
        } catch (error) {
          console.error('加载时间线失败:', error)
        }
      }
    }

    setExpandedEvents(newExpanded)
  }

  // 标记为已解决
  const handleMarkResolved = async (eventId: string, chapterId: string) => {
    try {
      await markEventResolved(projectPath, eventId, chapterId)
      await loadForeshadowing()
    } catch (error) {
      console.error('标记失败:', error)
    }
  }

  // 获取伏笔状态
  const getForeshadowingStatus = (event: ForeshadowingEvent) => {
    if (event.status === 'resolved') return 'resolved'
    if (event.hints && event.hints.length > 0) return 'mentioned'
    return 'unresolved'
  }

  // 获取状态图标
  const getStatusIcon = (event: ForeshadowingEvent) => {
    const status = getForeshadowingStatus(event)
    switch (status) {
      case 'resolved':
        return <CheckCircle className="w-4 h-4 text-green-500" />
      case 'mentioned':
        return <Clock className="w-4 h-4 text-yellow-500" />
      case 'unresolved':
        return <AlertCircle className="w-4 h-4 text-red-500" />
    }
  }

  // 获取状态文本
  const getStatusText = (event: ForeshadowingEvent) => {
    const status = getForeshadowingStatus(event)
    switch (status) {
      case 'resolved':
        return '已解决'
      case 'mentioned':
        return '已提到'
      case 'unresolved':
        return '未解决'
    }
  }

  return (
    <div className="flex flex-col h-full bg-white">
      {/* 头部 */}
      <div className="p-4 border-b">
        <h3 className="text-lg font-semibold mb-3">伏笔追踪</h3>

        {/* 过滤器 */}
        <div className="flex gap-2">
          <button
            onClick={() => setFilter('unresolved')}
            className={`px-3 py-1 rounded text-sm ${
              filter === 'unresolved'
                ? 'bg-blue-500 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            未解决
          </button>
          <button
            onClick={() => setFilter('all')}
            className={`px-3 py-1 rounded text-sm ${
              filter === 'all'
                ? 'bg-blue-500 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            全部
          </button>
        </div>
      </div>

      {/* 伏笔列表 */}
      <div className="flex-1 overflow-y-auto p-4">
        {loading ? (
          <div className="text-center text-gray-500 py-8">加载中...</div>
        ) : events.length === 0 ? (
          <div className="text-center text-gray-500 py-8">
            {filter === 'unresolved' ? '暂无未解决的伏笔' : '暂无伏笔'}
          </div>
        ) : (
          <div className="space-y-3">
            {events.map((event) => (
              <div
                key={event.id}
                className="border rounded-lg p-3 hover:shadow-md transition-shadow"
              >
                {/* 伏笔头部 */}
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      {getStatusIcon(event)}
                      <span className="text-sm font-medium text-gray-700">
                        {getStatusText(event)}
                      </span>
                      {event.title && (
                        <span className="text-sm text-gray-900 font-medium">
                          {event.title}
                        </span>
                      )}
                    </div>

                    <p className="text-sm text-gray-600 mb-2">
                      {event.description}
                    </p>

                    <div className="flex items-center gap-4 text-xs text-gray-500">
                      <span>首次出现: 第{event.planted_at}章</span>
                      {event.hints && event.hints.length > 0 && (
                        <span>提示 {event.hints.length} 次</span>
                      )}
                    </div>
                  </div>

                  {/* 展开按钮 */}
                  <button
                    onClick={() => toggleEvent(event.id)}
                    className="ml-2 p-1 hover:bg-gray-100 rounded"
                  >
                    {expandedEvents.has(event.id) ? (
                      <ChevronDown className="w-4 h-4" />
                    ) : (
                      <ChevronRight className="w-4 h-4" />
                    )}
                  </button>
                </div>

                {/* 展开内容 */}
                {expandedEvents.has(event.id) && (
                  <div className="mt-3 pt-3 border-t">
                    {/* 时间线 */}
                    {timelines[event.id] && (
                      <div className="space-y-2 mb-3">
                        <h4 className="text-xs font-semibold text-gray-700">时间线</h4>
                        {timelines[event.id].timeline.map((item, index) => (
                          <div
                            key={index}
                            className="flex items-center gap-2 text-xs"
                          >
                            <div className={`w-2 h-2 rounded-full ${
                              item.type === 'created' ? 'bg-blue-500' :
                              item.type === 'mentioned' ? 'bg-yellow-500' :
                              'bg-green-500'
                            }`} />
                            <button
                              onClick={() => onChapterClick?.(String(item.chapter_id))}
                              className="text-blue-600 hover:underline"
                            >
                              第{item.chapter_id}章
                            </button>
                            <span className="text-gray-500">
                              {item.type === 'created' ? '创建' :
                               item.type === 'mentioned' ? '提到' :
                               '解决'}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* 操作按钮 */}
                    {event.status !== 'resolved' && (
                      <button
                        onClick={() => handleMarkResolved(event.id, String(event.planted_at))}
                        className="text-xs px-3 py-1 bg-green-500 text-white rounded hover:bg-green-600"
                      >
                        标记为已解决
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
