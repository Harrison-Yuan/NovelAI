/**
 * 关系图谱弹窗组件
 * 使用 AntV G6 5.0 展示作品中的角色关系网络
 */

import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Graph } from '@antv/g6'
import { getCharacters } from '@/api/character.api'
import { getCharacterRelationships } from '@/api/character-relationship.api'
import type { CharacterRelationship } from '@/api/character-relationship.api'

interface RelationshipGraphDialogProps {
    workId: string
    onClose: () => void
}

// 关系类型颜色映射
const RELATIONSHIP_COLORS: Record<string, string> = {
    family: '#10b981',    // 绿色 - 家人
    friend: '#3b82f6',    // 蓝色 - 朋友
    enemy: '#ef4444',     // 红色 - 敌人
    mentor: '#f59e0b',    // 橙色 - 师徒
    lover: '#ec4899',     // 粉色 - 爱情
    other: '#6b7280'      // 灰色 - 其他
}

export function RelationshipGraphDialog({ workId, onClose }: RelationshipGraphDialogProps) {
    const containerRef = useRef<HTMLDivElement>(null)
    const graphRef = useRef<Graph | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        if (!containerRef.current) return

        const loadData = async () => {
            try {
                setLoading(true)
                setError(null)

                // 加载角色和关系数据
                const [charactersData, relationshipsData] = await Promise.all([
                    getCharacters(workId),
                    getCharacterRelationships(workId)
                ])

                const characters = charactersData.items || []
                const relationships: CharacterRelationship[] = relationshipsData.items || []

                if (characters.length === 0) {
                    setError('暂无角色数据')
                    setLoading(false)
                    return
                }

                // 转换为 G6 5.0 数据格式
                const graphData = {
                    nodes: characters.map(char => ({
                        id: char.id,
                        data: {
                            label: char.name,
                        },
                    })),
                    edges: relationships.map(rel => {
                        const color = RELATIONSHIP_COLORS[rel.relationship_type] || '#6b7280'
                        return {
                            id: rel.id,
                            source: rel.source_character_id,
                            target: rel.target_character_id,
                            data: {
                                label: rel.relationship_label,
                                color: color,
                                strength: rel.strength,
                                isBidirectional: rel.is_bidirectional,
                            },
                        }
                    }),
                }

                // 创建 G6 图实例
                const graph = new Graph({
                    container: containerRef.current!,
                    width: containerRef.current!.offsetWidth,
                    height: containerRef.current!.offsetHeight,
                    data: graphData,
                    layout: {
                        type: 'force',
                        preventOverlap: true,
                        nodeSpacing: 100,
                        linkDistance: 200,
                    },
                    node: {
                        style: {
                            size: 60,
                            fill: '#fff',
                            stroke: '#3b82f6',
                            lineWidth: 2,
                            labelText: (d: any) => d.data.label,
                            labelFill: '#000',
                            labelFontSize: 14,
                            labelFontWeight: 500,
                        },
                        state: {
                            hover: {
                                fill: '#e0f2fe',
                                stroke: '#0ea5e9',
                                lineWidth: 3,
                            },
                        },
                    },
                    edge: {
                        style: {
                            stroke: (d: any) => d.data.color || '#6b7280',
                            lineWidth: (d: any) => Math.max(2, (d.data.strength || 5) / 3),
                            endArrow: (d: any) => !d.data.isBidirectional,
                            labelText: (d: any) => d.data.label,
                            labelFill: (d: any) => d.data.color || '#6b7280',
                            labelFontSize: 12,
                            labelFontWeight: 600,
                            labelBackground: true,
                            labelBackgroundFill: '#fff',
                            labelBackgroundOpacity: 0.9,
                            labelBackgroundRadius: 4,
                            labelPadding: [2, 4, 2, 4],
                        },
                        state: {
                            hover: {
                                lineWidth: 4,
                                labelFontSize: 13,
                            },
                        },
                    },
                    behaviors: [
                        {
                            type: 'drag-canvas',
                            key: 'drag-canvas',
                        },
                        {
                            type: 'zoom-canvas',
                            key: 'zoom-canvas',
                        },
                        {
                            type: 'drag-element',
                            key: 'drag-element',
                        },
                    ],
                })

                await graph.render()

                graphRef.current = graph
                setLoading(false)

            } catch (err) {
                console.error('加载关系图谱失败:', err)
                setError('加载失败，请重试')
                setLoading(false)
            }
        }

        loadData()

        // 清理函数
        return () => {
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
        }
    }, [workId])

    // 窗口大小变化时调整图谱大小
    useEffect(() => {
        const handleResize = () => {
            if (graphRef.current && containerRef.current) {
                graphRef.current.resize(
                    containerRef.current.offsetWidth,
                    containerRef.current.offsetHeight
                )
            }
        }

        window.addEventListener('resize', handleResize)
        return () => window.removeEventListener('resize', handleResize)
    }, [])

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
            {/* 遮罩层 */}
            <div
                className="absolute inset-0 bg-black/50"
                onClick={onClose}
            />

            {/* 弹窗内容 */}
            <div className="relative bg-white rounded-lg shadow-2xl w-[90vw] h-[85vh] max-w-7xl flex flex-col">
                {/* 头部 */}
                <div className="flex-none flex items-center justify-between px-6 py-4 border-b border-gray-200">
                    <h2 className="text-lg font-semibold text-gray-900">关系图谱</h2>
                    <Button
                        size="sm"
                        variant="ghost"
                        className="h-8 w-8 p-0"
                        onClick={onClose}
                    >
                        <X className="w-5 h-5" />
                    </Button>
                </div>

                {/* 图谱内容 */}
                <div className="flex-1 overflow-hidden relative">
                    {loading && (
                        <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
                            <div className="text-center">
                                <div className="text-sm text-gray-500">加载中...</div>
                            </div>
                        </div>
                    )}

                    {error && (
                        <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
                            <div className="text-center">
                                <div className="text-sm text-gray-500">{error}</div>
                            </div>
                        </div>
                    )}

                    <div ref={containerRef} className="w-full h-full" />
                </div>

                {/* 图例 */}
                <div className="absolute top-20 right-6 bg-white shadow-md rounded-lg p-3 max-w-xs z-20">
                    <div className="text-xs font-semibold mb-2">关系类型</div>
                    <div className="space-y-1">
                        {Object.entries(RELATIONSHIP_COLORS).map(([type, color]) => (
                            <div key={type} className="flex items-center gap-2">
                                <div
                                    className="w-3 h-3 rounded-full"
                                    style={{ backgroundColor: color }}
                                />
                                <span className="text-xs">
                                    {type === 'family' && '家人'}
                                    {type === 'friend' && '朋友'}
                                    {type === 'enemy' && '敌人'}
                                    {type === 'mentor' && '师徒'}
                                    {type === 'lover' && '爱情'}
                                    {type === 'other' && '其他'}
                                </span>
                            </div>
                        ))}
                    </div>
                    <div className="text-xs text-gray-500 border-t pt-2 mt-2">
                        <div className="mb-1">💡 <span className="font-medium">操作提示：</span></div>
                        <ul className="space-y-1 ml-4 text-[10px]">
                            <li>• 拖拽节点调整位置</li>
                            <li>• 滚轮缩放画布</li>
                            <li>• 拖拽空白处移动画布</li>
                        </ul>
                    </div>
                </div>
            </div>
        </div>
    )
}
