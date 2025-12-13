import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Graph } from '@antv/g6'
import { getGraphRelationships } from '@/api/graph-relationship.api'
import type { GraphNode, GraphEdge } from '@/api/graph-relationship.api'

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

// 视觉编码配置 - 策略 A
const NODE_COLORS: Record<string, { fill: string, stroke: string }> = {
    person: { fill: '#EBF5FF', stroke: '#3B82F6' },      // 蓝色 - 人物
    location: { fill: '#F0FDF4', stroke: '#22C55E' },    // 绿色 - 地点
    event: { fill: '#FFF7ED', stroke: '#F97316' }        // 橙色 - 事件
}

const NODE_SHAPES: Record<string, string> = {
    person: 'circle',    // 圆形 - 主体
    location: 'rect',    // 矩形 - 容器
    event: 'diamond'     // 菱形 - 关键点
}

const NODE_SIZES: Record<string, number> = {
    person: 40,    // 人物最大
    location: 30,  // 地点中等
    event: 20      // 事件最小（连接枢纽）
}

// 布局类型定义
type LayoutType = 'force' | 'dagre' | 'circular' | 'grid' | 'concentric'

// 布局配置
const LAYOUT_CONFIGS: Record<LayoutType, { name: string; config: any }> = {
    force: {
        name: '力导向布局',
        config: {
            type: 'force',
            preventOverlap: true,
            nodeSpacing: 100,
            linkDistance: 150,
            nodeStrength: 1000,
            edgeStrength: 200,
            gravity: 10,
            damping: 0.9,
            maxIteration: 1000,
            minMovement: 0.5,
            distanceThresholdMode: 'mean',
        }
    },
    dagre: {
        name: '层次布局',
        config: {
            type: 'dagre',
            rankdir: 'TB',  // TB: 从上到下, LR: 从左到右
            align: 'UL',
            nodesep: 50,
            ranksep: 100,
        }
    },
    circular: {
        name: '环形布局',
        config: {
            type: 'circular',
            radius: 300,
            startAngle: 0,
            endAngle: Math.PI * 2,
            divisions: 1,
            ordering: 'topology',
        }
    },
    grid: {
        name: '网格布局',
        config: {
            type: 'grid',
            rows: undefined,  // 自动计算
            cols: undefined,  // 自动计算
            sortBy: 'degree',
            nodeSpacing: 50,
        }
    },
    concentric: {
        name: '同心圆布局',
        config: {
            type: 'concentric',
            minNodeSpacing: 50,
            preventOverlap: true,
            sortBy: 'degree',
        }
    }
}

export function RelationshipGraphDialog({ workId, onClose }: RelationshipGraphDialogProps) {
    const containerRef = useRef<HTMLDivElement>(null)
    const graphRef = useRef<Graph | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [currentLayout, setCurrentLayout] = useState<LayoutType>('force')


    useEffect(() => {
        if (!containerRef.current) return

        const loadData = async () => {
            try {
                setLoading(true)
                setError(null)

                // 从 KùzuDB 加载关系图谱数据
                const graphData = await getGraphRelationships(workId)

                const nodes: GraphNode[] = graphData.nodes || []
                const edges: GraphEdge[] = graphData.edges || []
                const combos: any[] = graphData.combos || []

                console.log('📊 原始数据:', graphData)
                console.log('📊 节点列表:', nodes)
                console.log('📊 边列表:', edges)
                console.log('📊 加载数据统计:', {
                    nodes: nodes.length,
                    edges: edges.length,
                    combos: combos.length,
                    nodeTypes: {
                        person: nodes.filter(n => n.type === 'person').length,
                        location: nodes.filter(n => n.type === 'location').length,
                        event: nodes.filter(n => n.type === 'event').length
                    }
                })

                // 检查是否有重复的节点 ID
                const nodeIds = nodes.map(n => n.id)
                const uniqueNodeIds = new Set(nodeIds)
                if (nodeIds.length !== uniqueNodeIds.size) {
                    console.warn('⚠️  发现重复的节点 ID!')
                    const duplicates = nodeIds.filter((id, index) => nodeIds.indexOf(id) !== index)
                    console.warn('重复的 ID:', duplicates)
                }

                if (nodes.length === 0) {
                    setError('暂无图谱数据')
                    setLoading(false)
                    return
                }

                // 转换为 G6 5.0 数据格式
                const g6Data = {
                    nodes: nodes.map(node => {
                        const colors = NODE_COLORS[node.type] || NODE_COLORS.person
                        return {
                            id: node.id,
                            data: {
                                label: node.name,
                                type: node.type,
                                location_text: node.location_text || '',  // 添加 location_text
                                ...colors
                            }
                        }
                    }),
                    edges: edges.map(edge => ({
                        id: edge.id,
                        source: edge.source,
                        target: edge.target,
                        data: {
                            label: edge.relationship_label || edge.type,
                            type: edge.type,
                            color: RELATIONSHIP_COLORS[edge.relationship_type] || RELATIONSHIP_COLORS.other,
                            strength: edge.strength || 5
                        },
                    })),
                    combos: combos.map(combo => ({
                        id: combo.id,
                        data: {
                            label: combo.label
                        }
                    }))
                }

                // 为节点添加初始位置，事件节点按时间顺序水平排列
                const eventNodes = g6Data.nodes.filter(n => n.data.type === 'event')
                const otherNodes = g6Data.nodes.filter(n => n.data.type !== 'event')

                // 按 chronological_order 排序事件节点
                eventNodes.sort((a, b) => {
                    const orderA = parseInt(a.id.split('_').pop() || '0')
                    const orderB = parseInt(b.id.split('_').pop() || '0')
                    return orderA - orderB
                })

                const nodesWithPosition: any[] = []

                // 事件节点：水平排列在底部
                const eventSpacing = 250  // 事件间距
                const eventY = 600        // 事件 Y 坐标（底部）
                const eventStartX = 200   // 起始 X 坐标

                eventNodes.forEach((node, index) => {
                    const x = eventStartX + index * eventSpacing
                    const y = eventY
                    nodesWithPosition.push({
                        id: node.id,
                        data: node.data,
                        style: {
                            x,
                            y
                        }
                    })
                })

                // 其他节点：网格布局在上方
                const cols = Math.ceil(Math.sqrt(otherNodes.length))
                const spacing = 200
                const startY = 100  // 从顶部开始

                otherNodes.forEach((node, index) => {
                    const row = Math.floor(index / cols)
                    const col = index % cols
                    const x = 200 + col * spacing
                    const y = startY + row * spacing
                    nodesWithPosition.push({
                        id: node.id,
                        data: node.data,
                        style: {
                            x,
                            y
                        }
                    })
                })

                console.log('🎨 G6 数据:', {
                    nodes: nodesWithPosition.length,
                    edges: g6Data.edges.length,
                    combos: g6Data.combos.length,
                    eventNodes: eventNodes.length,
                    otherNodes: otherNodes.length
                })
                console.log('🎨 事件节点（时间轴）:', eventNodes.map(n => ({
                    id: n.id,
                    name: n.data.label,
                    x: nodesWithPosition.find(p => p.id === n.id)?.style?.x
                })))
                console.log('🎨 G6 边:', g6Data.edges)
                console.log('🎨 G6 Combos:', g6Data.combos)

                // 销毁旧的图实例（如果存在）
                if (graphRef.current) {
                    console.log('🗑️  销毁旧的图实例')
                    graphRef.current.destroy()
                    graphRef.current = null
                }

                // 确保容器存在且已清空
                if (!containerRef.current) {
                    console.error('❌ 容器不存在')
                    return
                }

                // 清空容器内容，防止重复渲染
                containerRef.current.innerHTML = ''

                console.log('🎨 开始创建 G6 图实例...')

                // 创建 G6 图实例 - 使用当前选择的布局
                const graph = new Graph({
                    container: containerRef.current!,
                    width: containerRef.current!.offsetWidth,
                    height: containerRef.current!.offsetHeight,
                    data: {
                        nodes: g6Data.nodes,
                        edges: g6Data.edges
                    },

                    // 使用当前选择的布局配置
                    layout: LAYOUT_CONFIGS[currentLayout].config,

                    // 节点样式 - 视觉编码（形状+颜色+大小）
                    node: {
                        type: (d: any) => {
                            const nodeType = d.data.type as string
                            return NODE_SHAPES[nodeType] || 'circle'
                        },
                        style: {
                            size: (d: any) => {
                                const nodeType = d.data.type as string
                                return NODE_SIZES[nodeType] || 30
                            },
                            fill: (d: any) => {
                                const nodeType = d.data.type as string
                                const colors = NODE_COLORS[nodeType] || NODE_COLORS.person
                                return colors.fill
                            },
                            stroke: (d: any) => {
                                const nodeType = d.data.type as string
                                const colors = NODE_COLORS[nodeType] || NODE_COLORS.person
                                return colors.stroke
                            },
                            lineWidth: 2,
                            labelText: (d: any) => {
                                const label = d.data.label
                                const locationText = d.data.location_text
                                // 如果是事件且有普通地点文本，显示在节点下方
                                if (d.data.type === 'event' && locationText) {
                                    return `${label}\n📍${locationText}`
                                }
                                return label
                            },
                            labelFill: '#000',
                            labelFontSize: 12,
                            labelPosition: 'bottom',
                        },
                    },

                    // 边样式 - 简洁统一
                    edge: {
                        style: {
                            stroke: '#99ADD1',
                            lineWidth: 2,
                            endArrow: true,
                            labelText: (d: any) => d.data.label,
                            labelFill: '#666',
                            labelFontSize: 10,
                            labelBackground: true,
                            labelBackgroundFill: '#fff',
                            labelBackgroundOpacity: 0.9,
                        },
                    },

                    // 交互行为
                    behaviors: [
                        'drag-canvas',
                        'zoom-canvas',
                        'drag-element',
                    ],
                })

                console.log('🎨 图实例创建完成，开始渲染...')
                await graph.render()
                console.log('✅ 图渲染完成')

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
            console.log('🧹 组件卸载，清理图实例')
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
        }
    }, [workId, currentLayout])  // 添加 currentLayout 依赖

    // 切换布局
    const handleLayoutChange = async (newLayout: LayoutType) => {
        if (!graphRef.current || newLayout === currentLayout) return

        setCurrentLayout(newLayout)

        // 使用 G6 的 layout API 切换布局
        try {
            console.log(`🔄 切换布局: ${LAYOUT_CONFIGS[newLayout].name}`)
            await graphRef.current.layout(LAYOUT_CONFIGS[newLayout].config)
            console.log('✅ 布局切换完成')
        } catch (err) {
            console.error('布局切换失败:', err)
        }
    }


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
                    <div className="flex items-center gap-4">
                        <h2 className="text-lg font-semibold text-gray-900">关系图谱</h2>

                        {/* 布局切换按钮组 */}
                        <div className="flex items-center gap-2 border-l pl-4">
                            <span className="text-sm text-gray-500">布局:</span>
                            <div className="flex gap-1">
                                {(Object.keys(LAYOUT_CONFIGS) as LayoutType[]).map((layout) => (
                                    <button
                                        key={layout}
                                        onClick={() => handleLayoutChange(layout)}
                                        className={`px-3 py-1 text-xs rounded transition-colors ${currentLayout === layout
                                                ? 'bg-blue-500 text-white'
                                                : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                                            }`}
                                        disabled={loading}
                                    >
                                        {LAYOUT_CONFIGS[layout].name}
                                    </button>
                                ))}
                            </div>
                        </div>
                    </div>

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
                <div className="absolute top-4 right-4 bg-white/90 backdrop-blur-sm rounded-lg shadow-lg p-4 text-sm">
                    <div className="font-semibold mb-3 text-gray-700">图例</div>

                    {/* 节点类型 - 视觉编码 */}
                    <div className="space-y-2 mb-4">
                        <div className="text-xs font-medium text-gray-500 mb-2">节点类型</div>

                        {/* Person - 圆形 */}
                        <div className="flex items-center gap-2">
                            <div className="w-6 h-6 rounded-full bg-blue-50 border-2 border-blue-500"></div>
                            <span className="text-gray-700">人物 (Person)</span>
                            <span className="text-xs text-gray-400">40px 圆形</span>
                        </div>

                        {/* Location - 矩形 */}
                        <div className="flex items-center gap-2">
                            <div className="w-6 h-6 bg-green-50 border-2 border-green-500"></div>
                            <span className="text-gray-700">地点 (Location)</span>
                            <span className="text-xs text-gray-400">30px 矩形</span>
                        </div>

                        {/* Event - 菱形 */}
                        <div className="flex items-center gap-2">
                            <div className="w-6 h-6 bg-orange-50 border-2 border-orange-500 rotate-45"></div>
                            <span className="text-gray-700">事件 (Event)</span>
                            <span className="text-xs text-gray-400">20px 菱形</span>
                        </div>
                    </div>

                    {/* 关系类型 */}
                    <div className="space-y-2 border-t pt-3">
                        <div className="text-xs font-medium text-gray-500 mb-2">关系类型</div>
                        <div className="flex items-center gap-2">
                            <div className="w-8 h-0.5 bg-blue-300"></div>
                            <span className="text-gray-700">人物关系</span>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="w-8 h-0.5 bg-green-300"></div>
                            <span className="text-gray-700">地点关系</span>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="w-8 h-0.5 bg-orange-300"></div>
                            <span className="text-gray-700">事件关系</span>
                        </div>
                    </div>

                    {/* 操作提示 */}
                    <div className="mt-4 pt-3 border-t text-xs text-gray-500">
                        <div>• 拖拽画布移动</div>
                        <div>• 滚轮缩放</div>
                        <div>• 拖拽节点调整位置</div>
                    </div>
                </div>
            </div>
        </div>
    )
}
