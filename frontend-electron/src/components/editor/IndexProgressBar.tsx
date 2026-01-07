import { useEffect, useRef } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useIndexProgressStore } from '@/stores/indexProgress.store'

// 从统一配置中获取API基础URL
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'

export function IndexProgressBar() {
    const { progress, setProgress } = useIndexProgressStore()
    const { lastOpenedProjectPath } = useNovelStore()
    const eventSourceRef = useRef<EventSource | null>(null)

    useEffect(() => {
        if (!lastOpenedProjectPath) return

        // 创建 SSE 连接，使用统一的API配置
        const url = `${API_BASE_URL}/api/global-index/progress-stream?project_path=${encodeURIComponent(lastOpenedProjectPath)}`

        console.log('🔄 连接SSE进度流:', url)

        const eventSource = new EventSource(url)
        eventSourceRef.current = eventSource

        eventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data)
                console.log('📊 收到进度更新:', data)
                // 使用 store 保存进度（会持久化到 localStorage）
                setProgress(data)

                // 如果索引完成或失败，关闭连接
                if (data.status === 'completed' || data.status === 'failed' || data.status === 'error') {
                    console.log('✅ 索引完成，关闭SSE连接')
                    eventSource.close()
                    eventSourceRef.current = null
                }
            } catch (error) {
                console.error('解析进度数据失败:', error)
            }
        }

        eventSource.onerror = (error) => {
            console.error('SSE 连接错误:', error)
            eventSource.close()
            eventSourceRef.current = null
            // 🔥 SSE断开时，保持上次的进度状态，不重置为idle
            // 这样即使连接断开，用户也能看到上次的进度
        }

        // 清理函数
        return () => {
            if (eventSourceRef.current) {
                eventSourceRef.current.close()
                eventSourceRef.current = null
            }
        }
    }, [lastOpenedProjectPath, setProgress])

    // 如果没有进行中的索引，不显示进度条
    if (progress.status !== 'building') {
        return null
    }

    const { phase, current, total } = progress.progress || { phase: '', current: 0, total: 0 }
    const percentage = total > 0 ? Math.round((current / total) * 100) : 0

    // 阶段名称映射
    const phaseNames: Record<string, string> = {
        'initializing': '初始化',
        'loading_chapters': '加载章节',
        'building_l1': 'L1提取',
        'building_l2': 'L2聚合',
        'building_l3': 'L3聚合',
        'building_l4': 'L4聚合',
        'building_ln': 'Ln聚合',
        'resuming_l1': '继续L1',
        'completed': '完成'
    }

    const phaseName = phaseNames[phase] || phase

    return (
        <div className="flex items-center gap-2 text-xs">
            <span className="text-gray-600">索引进度:</span>
            <div className="flex items-center gap-2">
                {/* 进度条 */}
                <div className="w-32 h-1.5 bg-gray-200 rounded-full overflow-hidden">
                    <div
                        className="h-full bg-blue-500 transition-all duration-300"
                        style={{ width: `${percentage}%` }}
                    />
                </div>
                {/* 进度文字 */}
                <span className="text-gray-500 min-w-[80px]">
                    {phaseName} {current}/{total} ({percentage}%)
                </span>
            </div>
        </div>
    )
}
