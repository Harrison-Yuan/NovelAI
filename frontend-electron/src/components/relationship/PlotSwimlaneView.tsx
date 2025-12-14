import React, { useEffect, useRef, useState } from 'react'
import { Graph } from '@antv/g6'
import { getGraphRelationships } from '../../api/graph-relationship.api'
import type { GraphNode, GraphEdge } from '../../api/graph-relationship.api'

interface PlotCausalityViewProps {
    workId: string
    selectedChapter: string
}

// 事件节点数据
interface EventNode {
    id: string
    label: string
    summary: string
    comboId: string
    chapter_id: string
    conflict?: string
    conflict_intensity?: number
    tags?: string[]
}

// 因果边数据
interface CausalityEdge {
    id: string
    source: string
    target: string
    type: string
    label?: string
    description?: string
}

// Combo 数据（章节）
interface ChapterCombo {
    id: string
    label: string
}

export function PlotSwimlaneView({ workId, selectedChapter }: PlotCausalityViewProps) {
    const containerRef = useRef<HTMLDivElement>(null)
    const graphRef = useRef<Graph | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [selectedEvent, setSelectedEvent] = useState<EventNode | null>(null)

    useEffect(() => {
        if (!containerRef.current || !selectedChapter) return

        const loadAndRender = async () => {
            try {
                setLoading(true)
                setError(null)

                // 加载图谱数据
                const graphData = await getGraphRelationships(workId, selectedChapter)

                // 提取事件节点
                const events = graphData.nodes.filter((n: GraphNode) => n.type === 'event')

                // 提取因果关系并创建 Combo
                const { nodes, edges, combos } = extractComboGraph(events, graphData.edges)

                // 销毁旧的 Graph 实例
                if (graphRef.current) {
                    graphRef.current.destroy()
                    graphRef.current = null
                }

                // 渲染 Combo 图
                renderComboGraph(nodes, edges, combos)

                setLoading(false)
            } catch (err) {
                console.error('加载剧情视图失败:', err)
                setError('加载失败，请重试')
                setLoading(false)
            }
        }

        loadAndRender()

        return () => {
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
        }
    }, [workId, selectedChapter])

    // 提取 Combo 图数据
    const extractComboGraph = (
        events: GraphNode[],
        edges: GraphEdge[]
    ): { nodes: EventNode[], edges: CausalityEdge[], combos: ChapterCombo[] } => {
        // 按章节分组事件
        const eventsByChapter: Record<string, GraphNode[]> = {}
        events.forEach(event => {
            const chapterId = event.chapter_id || 'unknown'
            if (!eventsByChapter[chapterId]) {
                eventsByChapter[chapterId] = []
            }
            eventsByChapter[chapterId].push(event)
        })

        // 🔍 调试日志
        console.log('📊 事件按章节分组:', eventsByChapter)
        console.log('📊 章节数量:', Object.keys(eventsByChapter).length)
        console.log('📊 第一个事件:', events[0])

        // 创建 Combo（章节）
        const combos: ChapterCombo[] = Object.keys(eventsByChapter).map(chapterId => ({
            id: `combo-${chapterId}`,
            label: `章节 ${chapterId}`
        }))

        // 查找因果边
        const causalEdges = edges.filter(e => {
            const type = e.relationship_type || e.type || ''
            return type.includes('CAUSED') ||
                type.includes('caused') ||
                type.includes('led_to') ||
                type.includes('trigger')
        })

        // 如果没有因果边，按章节顺序推断
        const finalEdges = causalEdges.length > 0
            ? causalEdges
            : inferCausalityFromOrder(events)

        // 构建节点数据
        const nodes: EventNode[] = events.map(event => ({
            id: event.id,
            label: (event.summary || event.name || event.id).substring(0, 15),
            summary: event.summary || event.name || event.id,
            comboId: `combo-${event.chapter_id || 'unknown'}`,
            chapter_id: event.chapter_id || 'unknown',
            conflict: (event as any).properties?.conflict_type,
            conflict_intensity: (event as any).properties?.conflict_intensity || 5,
            tags: (event as any).properties?.tags || []
        }))

        // 构建边数据
        const causalityEdges: CausalityEdge[] = finalEdges.map(edge => {
            const relType = edge.relationship_type || edge.type || 'unknown'
            return {
                id: `${edge.source}-${edge.target}`,
                source: edge.source,
                target: edge.target,
                type: relType,
                label: getEdgeLabel(relType),
                description: (edge as any).description || ''
            }
        })

        return { nodes, edges: causalityEdges, combos }
    }

    // 从顺序推断因果关系
    const inferCausalityFromOrder = (events: GraphNode[]): GraphEdge[] => {
        const edges: GraphEdge[] = []
        for (let i = 0; i < events.length - 1; i++) {
            edges.push({
                source: events[i].id,
                target: events[i + 1].id,
                relationship_type: 'sequence',
                type: 'sequence'
            })
        }
        return edges
    }

    // 获取边标签
    const getEdgeLabel = (type: string): string => {
        const labelMap: Record<string, string> = {
            'CAUSED': '导致',
            'caused_by': '导致',
            'led_to': '引发',
            'triggered': '触发',
            'precede': '先于',
            'sequence': '→'
        }
        return labelMap[type] || '→'
    }

    // 冲突等级 → 边框颜色
    const getConflictColor = (data: any): string => {
        const level = data?.conflict_intensity || 5
        if (level >= 8) return '#ef4444'  // 红色 - 高冲突
        if (level >= 5) return '#f59e0b'  // 橙色 - 中冲突
        return '#10b981'                   // 绿色 - 铺垫
    }

    // 标签 → 节点颜色
    const getNodeColor = (data: any): string => {
        const tags = data?.tags || []
        if (tags.includes('高潮')) return '#8b5cf6'
        if (tags.includes('冲突')) return '#ef4444'
        if (tags.includes('铺垫')) return '#3b82f6'

        // 根据冲突类型
        const conflict = data?.conflict
        if (conflict === 'combat') return '#ef4444'
        if (conflict === 'emotion') return '#ec4899'
        if (conflict === 'survival') return '#f59e0b'
        if (conflict === 'intrigue') return '#8b5cf6'

        return '#6b7280'  // 默认灰色
    }

    // 渲染 Combo 图
    const renderComboGraph = (nodes: EventNode[], edges: CausalityEdge[], combos: ChapterCombo[]) => {
        if (!containerRef.current) return

        const width = containerRef.current.offsetWidth
        const height = containerRef.current.offsetHeight

        // 创建 G6 图实例
        const graph = new Graph({
            container: containerRef.current,
            width,
            height,
            autoFit: 'view',
            behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element', 'collapse-expand-combo'],
            layout: {
                type: 'comboCombined',  // ✅ 使用支持 Combo 的布局
                comboPadding: 10,
                outerLayout: {
                    type: 'dagre',
                    rankdir: 'LR',
                    ranksep: 150,
                    nodesep: 80
                },
                innerLayout: {
                    type: 'dagre',
                    rankdir: 'LR',
                    ranksep: 50,
                    nodesep: 30
                }
            },
            node: {
                type: 'rect',
                style: {
                    size: [120, 60],
                    radius: 8,
                    labelText: (d: any) => d.data?.label || d.id,
                    labelFontSize: 11,
                    labelFill: '#fff',
                    labelFontWeight: 500,
                    labelMaxWidth: 110,
                    labelWordWrap: true,
                    labelLineHeight: 14,
                    labelBackground: true,
                    fill: (d: any) => getNodeColor(d.data),
                    stroke: (d: any) => getConflictColor(d.data),
                    lineWidth: 3
                },
                palette: {
                    field: (d: any) => d.comboId,  // ✅ 按 Combo 自动着色
                    color: ['#5B8FF9', '#5AD8A6', '#5D7092', '#F6BD16', '#E86452']
                }
            },
            edge: {
                type: 'cubic-horizontal',  // ✅ 使用 cubic 曲线
                style: {
                    stroke: '#94a3b8',
                    lineWidth: (d: any) => d.data?.type === 'CAUSED' ? 2 : 1,
                    lineDash: (d: any) => d.data?.type === 'sequence' ? [5, 5] : undefined,
                    endArrow: true,
                    labelText: (d: any) => d.data?.label || '',
                    labelFontSize: 10,
                    labelFill: '#64748b',
                    labelBackground: true,
                    labelBackgroundFill: '#ffffff',
                    labelBackgroundOpacity: 0.9,
                    labelPadding: [2, 4]
                }
            },
            combo: {
                type: 'rect',
                style: {
                    fill: '#f9fafb',
                    stroke: '#d1d5db',
                    lineWidth: 2,
                    radius: 8,
                    labelText: (d: any) => d.data?.label || d.id,
                    labelFontSize: 13,
                    labelFill: '#374151',
                    labelFontWeight: 600,
                    labelPlacement: 'top',
                    labelOffsetY: -10
                }
            }
        })

        // 转换节点数据
        const g6Nodes = nodes.map(node => ({
            id: node.id,
            comboId: node.comboId,  // ✅ 关键：关联到 Combo
            data: node
        }))

        // 转换边数据
        const g6Edges = edges.map(edge => ({
            id: edge.id,
            source: edge.source,
            target: edge.target,
            data: edge
        }))

        // 转换 Combo 数据
        const g6Combos = combos.map(combo => ({
            id: combo.id,
            data: combo
        }))

        // 🔍 调试日志
        console.log('📦 Combo 数据:', g6Combos)
        console.log('📦 节点数据（前3个）:', g6Nodes.slice(0, 3))
        console.log('📦 节点的 comboId:', g6Nodes.map(n => ({ id: n.id, comboId: n.comboId })))

        // 设置数据并渲染
        graph.setData({
            nodes: g6Nodes,
            edges: g6Edges,
            combos: g6Combos
        })

        graph.render()
        graphRef.current = graph

        // 添加节点点击事件
        graph.on('node:click', (evt: any) => {
            const nodeId = evt.itemId
            const nodeData = graph.getNodeData(nodeId)
            if (nodeData && nodeData.data) {
                setSelectedEvent(nodeData.data as EventNode)
            }
        })

        // 点击画布清除选中
        graph.on('canvas:click', () => {
            setSelectedEvent(null)
        })

        // ✅ Combo 双击折叠/展开
        graph.on('combo:dblclick', (evt: any) => {
            const comboId = evt.itemId
            const comboData = graph.getComboData(comboId)

            console.log('👆 双击 Combo:', comboId, '当前状态:', comboData)

            // 切换折叠状态
            if (comboData.style?.collapsed) {
                // 展开
                graph.updateComboData([{
                    id: comboId,
                    style: { ...comboData.style, collapsed: false }
                }])
            } else {
                // 折叠
                graph.updateComboData([{
                    id: comboId,
                    style: { ...comboData.style, collapsed: true }
                }])
            }

            // 重新布局
            graph.layout()
        })
    }

    return (
        <div className="relative w-full h-full bg-gray-50">
            {/* 事件详情面板 */}
            {selectedEvent && (
                <div className="absolute top-4 right-4 w-80 bg-white rounded-lg shadow-lg p-4 z-20 border border-gray-200">
                    <div className="flex items-start justify-between mb-3">
                        <h3 className="text-lg font-semibold text-gray-900">事件详情</h3>
                        <button
                            onClick={() => setSelectedEvent(null)}
                            className="text-gray-400 hover:text-gray-600"
                        >
                            ✕
                        </button>
                    </div>

                    <div className="space-y-3">
                        {/* 事件摘要 */}
                        <div>
                            <label className="text-xs font-medium text-gray-500 uppercase">摘要</label>
                            <p className="mt-1 text-sm text-gray-900">{selectedEvent.summary}</p>
                        </div>

                        {/* 章节 */}
                        <div>
                            <label className="text-xs font-medium text-gray-500 uppercase">章节</label>
                            <p className="mt-1 text-sm text-gray-600">{selectedEvent.chapter_id}</p>
                        </div>

                        {/* 冲突类型 */}
                        {selectedEvent.conflict && (
                            <div>
                                <label className="text-xs font-medium text-gray-500 uppercase">冲突类型</label>
                                <div className="mt-1 flex items-center gap-2">
                                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium" style={{
                                        backgroundColor: getNodeColor(selectedEvent) + '20',
                                        color: getNodeColor(selectedEvent)
                                    }}>
                                        {selectedEvent.conflict}
                                    </span>
                                    <span className="text-xs text-gray-500">
                                        强度: {selectedEvent.conflict_intensity}/10
                                    </span>
                                </div>
                            </div>
                        )}

                        {/* 标签 */}
                        {selectedEvent.tags && selectedEvent.tags.length > 0 && (
                            <div>
                                <label className="text-xs font-medium text-gray-500 uppercase">标签</label>
                                <div className="mt-1 flex flex-wrap gap-1">
                                    {selectedEvent.tags.map((tag, index) => (
                                        <span key={index} className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-blue-100 text-blue-800">
                                            {tag}
                                        </span>
                                    ))}
                                </div>
                            </div>
                        )}

                        {/* 事件ID */}
                        <div>
                            <label className="text-xs font-medium text-gray-500 uppercase">事件ID</label>
                            <p className="mt-1 text-xs text-gray-400 font-mono">{selectedEvent.id}</p>
                        </div>
                    </div>
                </div>
            )}

            {loading && (
                <div className="absolute inset-0 flex items-center justify-center bg-white bg-opacity-75 z-10">
                    <div className="text-center">
                        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto mb-4"></div>
                        <p className="text-gray-600">加载剧情逻辑图...</p>
                    </div>
                </div>
            )}

            {error && (
                <div className="absolute inset-0 flex items-center justify-center bg-white bg-opacity-75 z-10">
                    <div className="text-center text-red-500">
                        <p className="text-lg font-semibold mb-2">加载失败</p>
                        <p>{error}</p>
                    </div>
                </div>
            )}

            <div ref={containerRef} className="w-full h-full" />
        </div>
    )
}
