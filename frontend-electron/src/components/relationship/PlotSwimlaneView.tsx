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
    summary: string
    preconditions: string[]
    conflict?: string
    conflict_intensity?: number
}

// 因果边数据
interface CausalityEdge {
    id: string
    source: string
    target: string
    type: string
    label?: string  // 边的标签
    description?: string  // 关系描述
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

                // 提取因果关系
                const { nodes, edges } = extractCausalityGraph(events, graphData.edges)

                // 销毁旧的 Graph 实例
                if (graphRef.current) {
                    graphRef.current.destroy()
                    graphRef.current = null
                }

                // 渲染因果图
                renderCausalityGraph(nodes, edges)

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

    // 提取因果关系
    const extractCausalityGraph = (
        events: GraphNode[],
        edges: GraphEdge[]
    ): { nodes: EventNode[], edges: CausalityEdge[] } => {
        // 查找因果边
        const causalEdges = edges.filter(e => {
            const type = e.relationship_type || e.type || ''
            return type.includes('caused') ||
                type.includes('led_to') ||
                type.includes('trigger') ||
                type.includes('precede')
        })

        // 如果没有因果边，按章节顺序推断
        const finalEdges = causalEdges.length > 0
            ? causalEdges
            : inferCausalityFromOrder(events)

        // 构建节点数据
        const nodes: EventNode[] = events.map(event => ({
            id: event.id,
            summary: event.summary || event.name || event.id,
            preconditions: getPreconditions(event.id, finalEdges),
            conflict: event.properties?.conflict_type,
            conflict_intensity: event.properties?.conflict_intensity || 5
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
                description: edge.description || ''
            }
        })

        return { nodes, edges: causalityEdges }
    }

    // 从顺序推断因果关系
    const inferCausalityFromOrder = (events: GraphNode[]): GraphEdge[] => {
        const edges: GraphEdge[] = []
        for (let i = 0; i < events.length - 1; i++) {
            edges.push({
                source: events[i].id,
                target: events[i + 1].id,
                relationship_type: 'sequence',
                type: 'sequence',
                description: '顺序发生'
            })
        }
        return edges
    }

    // 获取边标签
    const getEdgeLabel = (type: string): string => {
        const labelMap: Record<string, string> = {
            'caused_by': '导致',
            'led_to': '引发',
            'triggered': '触发',
            'precede': '先于',
            'sequence': '→',
            'inferred_causality': '→'
        }
        return labelMap[type] || '→'
    }

    // 获取前置条件
    const getPreconditions = (eventId: string, edges: GraphEdge[]): string[] => {
        return edges
            .filter(e => e.target === eventId)
            .map(e => e.source)
    }

    // 节点大小（根据冲突强度）
    const getNodeSize = (data: any): number => {
        const intensity = data?.conflict_intensity || 5
        return 40 + intensity * 4  // 40-80
    }

    // 节点颜色（根据冲突类型）
    const getNodeColor = (data: any): string => {
        const conflict = data?.conflict
        const colorMap: Record<string, string> = {
            'combat': '#ef4444',      // 红色 - 武力冲突
            'emotion': '#ec4899',     // 粉色 - 情感冲突
            'survival': '#f59e0b',    // 橙色 - 生存危机
            'intrigue': '#8b5cf6',    // 紫色 - 权谋
            'default': '#3b82f6'      // 蓝色 - 默认
        }
        return colorMap[conflict] || colorMap.default
    }

    // 渲染因果图
    const renderCausalityGraph = (nodes: EventNode[], edges: CausalityEdge[]) => {
        if (!containerRef.current) return

        const width = containerRef.current.offsetWidth
        const height = containerRef.current.offsetHeight

        // 创建 G6 图实例
        const graph = new Graph({
            container: containerRef.current,
            width,
            height,
            behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
            layout: {
                type: 'dagre',
                rankdir: 'TB',
                align: 'UL',
                nodesep: 100,
                ranksep: 120
            },
            node: {
                style: (model: any) => ({
                    size: getNodeSize(model.data),
                    fill: getNodeColor(model.data),
                    stroke: '#fff',
                    lineWidth: 3,
                    labelText: model.data?.summary?.substring(0, 30) || model.id,
                    labelPlacement: 'bottom',
                    labelFontSize: 11,
                    labelFill: '#374151',
                    labelMaxWidth: 120,
                    labelWordWrap: true,
                    labelLineHeight: 16
                })
            },
            edge: {
                type: 'polyline',
                style: {
                    stroke: '#94a3b8',
                    lineWidth: 2,
                    endArrow: {
                        path: 'M 0,0 L 8,4 L 8,-4 Z',
                        fill: '#94a3b8'
                    },
                    labelText: (d: any) => d.data?.label || '',
                    labelFontSize: 10,
                    labelFill: '#64748b',
                    labelBackground: true,
                    labelBackgroundFill: '#ffffff',
                    labelBackgroundOpacity: 0.8,
                    labelPadding: [2, 4]
                }
            }
        })

        // 转换节点数据
        const g6Nodes = nodes.map(node => ({
            id: node.id,
            data: node
        }))

        // 转换边数据
        const g6Edges = edges.map(edge => ({
            id: edge.id,
            source: edge.source,
            target: edge.target,
            data: edge
        }))

        // 设置数据并渲染
        graph.setData({
            nodes: g6Nodes,
            edges: g6Edges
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

                        {/* 前置条件 */}
                        {selectedEvent.preconditions.length > 0 && (
                            <div>
                                <label className="text-xs font-medium text-gray-500 uppercase">前置条件</label>
                                <ul className="mt-1 space-y-1">
                                    {selectedEvent.preconditions.map((preId, index) => (
                                        <li key={index} className="text-sm text-gray-600 flex items-center gap-1">
                                            <span className="text-gray-400">→</span>
                                            {preId}
                                        </li>
                                    ))}
                                </ul>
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
                        <p className="text-gray-600">加载事件因果图...</p>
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
