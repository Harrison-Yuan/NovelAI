import { useEffect, useRef, useState } from 'react'
import { Graph } from '@antv/g6'
import { getGraphRelationships } from '@/api/graph-relationship.api'
import type { GraphNode, GraphEdge } from '@/api/graph-relationship.api'

interface PlotSwimlaneViewProps {
    workId: string
    selectedChapter: string
}

// 泳道数据结构
interface Swimlane {
    id: string
    name: string
    y: number
    events: GraphNode[]
}

export function PlotSwimlaneView({ workId, selectedChapter }: PlotSwimlaneViewProps) {
    const containerRef = useRef<HTMLDivElement>(null)
    const graphRef = useRef<Graph | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    // ✅ 添加渲染标志，避免 React StrictMode 双重渲染
    const isRenderingRef = useRef(false)

    useEffect(() => {
        if (!containerRef.current || !selectedChapter) return

        // ✅ 如果正在渲染，跳过
        if (isRenderingRef.current) return

        const loadAndRender = async () => {
            try {
                isRenderingRef.current = true
                setLoading(true)
                setError(null)

                // ✅ 先销毁旧的 Graph 实例，避免重复渲染
                if (graphRef.current) {
                    graphRef.current.destroy()
                    graphRef.current = null
                }

                // 加载图谱数据
                const graphData = await getGraphRelationships(workId, selectedChapter)

                // 提取事件和人物
                const events = graphData.nodes.filter((n: GraphNode) => n.type === 'event')
                const persons = extractPersons(events)

                // 构建泳道数据
                const swimlanes = buildSwimlanes(persons, events)

                // 渲染泳道图
                renderSwimlane(swimlanes, events, graphData.edges)

                setLoading(false)
            } catch (err) {
                console.error('加载剧情视图失败:', err)
                setError('加载失败，请重试')
                setLoading(false)
            } finally {
                isRenderingRef.current = false
            }
        }

        loadAndRender()

        return () => {
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
            isRenderingRef.current = false
        }
    }, [workId, selectedChapter])

    // 提取参与事件的人物
    const extractPersons = (events: GraphNode[]): string[] => {
        const personsSet = new Set<string>()
        events.forEach((event: GraphNode) => {
            // 从事件的参与者中提取人物
            // 注意：需要从边关系中获取参与者信息
            if (event.name) {
                personsSet.add(event.name)
            }
        })
        return Array.from(personsSet)
    }

    // 构建泳道数据
    const buildSwimlanes = (persons: string[], events: GraphNode[]): Swimlane[] => {
        const laneHeight = 100
        const laneGap = 20
        const startY = 80

        return persons.map((person, index) => ({
            id: person,
            name: person,
            y: startY + index * (laneHeight + laneGap),
            events: events.filter((_e: GraphNode) => {
                // TODO: 需要从边关系中判断事件是否与该人物相关
                return true
            })
        }))
    }

    // 渲染泳道图
    const renderSwimlane = (swimlanes: Swimlane[], events: GraphNode[], edges: GraphEdge[]) => {
        if (!containerRef.current) return

        const width = containerRef.current.offsetWidth
        const height = containerRef.current.offsetHeight

        // 创建 G6 图实例（G6 5.x 配置）
        const graph = new Graph({
            container: containerRef.current,
            width,
            height,
            // ✅ 添加交互行为
            behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
            // 节点配置
            node: {
                style: {
                    size: 40,
                    fill: '#F97316',
                    stroke: '#fff',
                    lineWidth: 2
                }
            },
            // 边配置
            edge: {
                style: {
                    stroke: '#e2e2e2',
                    lineWidth: 2
                }
            }
        })

        // ✅ 优化布局：按时间顺序水平排列，垂直分散
        const nodeSpacing = 180  // 节点水平间距
        const startX = 100       // 起始 X 坐标
        const startY = 150       // 起始 Y 坐标
        const verticalSpacing = 80  // 垂直间距

        const nodes = events.map((event, index) => {
            // 计算位置：水平排列，垂直错开避免重叠
            const x = startX + (index % 5) * nodeSpacing  // 每行最多 5 个
            const y = startY + Math.floor(index / 5) * verticalSpacing

            return {
                id: event.id,
                data: {
                    label: event.summary?.substring(0, 15) || event.name,
                    type: 'event',
                    ...event
                },
                style: {
                    x,
                    y,
                    fill: '#F97316',
                    stroke: '#fff',
                    size: 40
                }
            }
        })


        // 渲染泳道背景
        swimlanes.forEach((lane, index) => {
            const laneShape = {
                id: `lane-${lane.id}`,
                type: 'rect',
                x: 0,
                y: lane.y,
                style: {
                    width: width,
                    height: 100,
                    fill: index % 2 === 0 ? '#f9fafb' : '#ffffff',
                    stroke: '#e5e7eb',
                    lineWidth: 1
                }
            }

            // 添加泳道标签
            const labelShape = {
                id: `label-${lane.id}`,
                type: 'text',
                x: 20,
                y: lane.y + 50,
                style: {
                    text: lane.name,
                    fontSize: 14,
                    fontWeight: 'bold',
                    fill: '#374151'
                }
            }
        })


        // ✅ 使用 setData 和 render 方法（G6 5.x）
        // 只渲染事件节点之间的边
        const eventIds = new Set(nodes.map(n => n.id))
        const filteredEdges = edges
            .filter(e => eventIds.has(e.source) && eventIds.has(e.target))
            .map(e => ({
                id: `${e.source}-${e.target}`,
                source: e.source,
                target: e.target
            }))

        graph.setData({
            nodes,
            edges: filteredEdges
        })

        graph.render()
        graphRef.current = graph
    }


    return (
        <div className="relative w-full h-full">
            {loading && (
                <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
                    <div className="text-center">
                        <div className="text-sm text-gray-500">加载剧情视图中...</div>
                    </div>
                </div>
            )}

            {error && (
                <div className="absolute inset-0 flex items-center justify-center bg-white z-10">
                    <div className="text-center">
                        <div className="text-sm text-red-500">{error}</div>
                    </div>
                </div>
            )}

            <div ref={containerRef} className="w-full h-full bg-gray-50" />
        </div>
    )
}
