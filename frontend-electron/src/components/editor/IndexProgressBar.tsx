import { useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useIndexProgressStore } from '@/stores/indexProgress.store'
import { projectApi } from '@/api/project.api'

export function IndexProgressBar() {
    const { progress, setProgress } = useIndexProgressStore()
    const { lastOpenedProjectPath } = useNovelStore()

    useEffect(() => {
        if (!lastOpenedProjectPath) return

        console.log('🔄 连接SSE进度流:', lastOpenedProjectPath)

        // 🔥 统一走 API 层订阅，组件不直接 new EventSource
        let unsubscribe: () => void = () => {}
        unsubscribe = projectApi.subscribeIndexProgress(
            lastOpenedProjectPath,
            (data) => {
                console.log('📊 收到进度更新:', data)
                // 使用 store 保存进度（会持久化到 localStorage）
                setProgress(data)

                // 如果索引完成或失败，关闭连接
                if (data.status === 'completed' || data.status === 'failed' || data.status === 'error') {
                    console.log('✅ 索引完成，关闭SSE连接')
                    unsubscribe()
                }
            },
            () => {
                console.error('SSE 连接错误')
                unsubscribe()
                // 🔥 SSE断开时，保持上次的进度状态，不重置为idle
                // 这样即使连接断开，用户也能看到上次的进度
            }
        )

        return unsubscribe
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
