/**
 * 剧情视图 —— 时间轴上的事件因果链
 *
 * 只画投影里真有的东西：事件节点（带章节、类型、重要性）与它们之间的因果边
 * （L1 的 ENABLES / REQUIRES / TRIGGERS_EMOTION / MOTIVATED_BY）。
 * 以前没有因果边时会按数组顺序连一条"sequence"推断边充数——图上画的是
 * 投影里没有的事实，删了；现在没有因果边就照实说没有。
 * 泳道按章节分组，标题用后端的 chapter_label，前端不自己编号。
 */
import { useEffect, useRef, useState } from 'react'
import { Graph } from '@antv/g6'
import {
    getGraphRelationships,
    isEventNode,
    type GraphEdge,
    type GraphEventNode,
} from '@/api/graph-relationship.api'

interface PlotSwimlaneViewProps {
    workId: string
    /** '' = 全书投影 */
    selectedChapter: string
}

const MAX_NODES = 50
const MAX_EDGES = 100

// 事件类型来自 L1（Setup/Climax/Resolution），没标注的走中性灰
const EVENT_FILLS: Record<string, string> = {
    Setup: '#3B82F6',
    Climax: '#EF4444',
    Resolution: '#10B981',
}
const DEFAULT_EVENT_FILL = '#6B7280'

const EVENT_TYPE_LABELS: Record<string, string> = {
    Setup: '铺垫',
    Climax: '高潮',
    Resolution: '收束',
}

const fillOf = (eventType: string) => EVENT_FILLS[eventType] ?? DEFAULT_EVENT_FILL

interface ChapterLane {
    chapterId: string
    chapterLabel: string
    events: GraphEventNode[]
}

export function PlotSwimlaneView({ workId, selectedChapter }: PlotSwimlaneViewProps) {
    const containerRef = useRef<HTMLDivElement>(null)
    const graphRef = useRef<Graph | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [noCausality, setNoCausality] = useState(false)
    const [selectedEvent, setSelectedEvent] = useState<GraphEventNode | null>(null)

    useEffect(() => {
        if (!containerRef.current) return

        let cancelled = false

        const loadAndRender = async () => {
            try {
                setLoading(true)
                setError(null)
                setSelectedEvent(null)

                const graphData = await getGraphRelationships(workId, {
                    chapterId: selectedChapter || undefined,
                    maxNodes: MAX_NODES,
                    maxEdges: MAX_EDGES,
                })
                if (cancelled) return

                // 后端把某一章的事件按叙述顺序（seq）排好返回，这里保留这个顺序
                const lanes: ChapterLane[] = []
                const laneIndex = new Map<string, number>()
                graphData.nodes.forEach(node => {
                    if (!isEventNode(node)) return
                    const existing = laneIndex.get(node.chapter_id)
                    if (existing === undefined) {
                        laneIndex.set(node.chapter_id, lanes.length)
                        lanes.push({ chapterId: node.chapter_id, chapterLabel: node.chapter_label, events: [node] })
                        return
                    }
                    lanes[existing].events.push(node)
                })

                const causalities = graphData.edges.filter(edge => edge.type === 'causality')

                if (lanes.length === 0) {
                    setNoCausality(false)
                    setError(selectedChapter ? '这一章的 L1 里没有事件节点' : '这本书的投影里还没有事件节点')
                    setLoading(false)
                    return
                }

                await renderGraph(lanes, causalities)
                if (cancelled) return
                setNoCausality(causalities.length === 0)
                setLoading(false)
            } catch (err) {
                if (cancelled) return
                console.error('加载剧情视图失败:', err)
                setError((err as { backendMessage?: string }).backendMessage || '加载失败，请重试')
                setLoading(false)
            }
        }

        const renderGraph = async (lanes: ChapterLane[], causalities: GraphEdge[]) => {
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
            if (!containerRef.current) return

            const graph = new Graph({
                container: containerRef.current,
                width: containerRef.current.offsetWidth,
                height: containerRef.current.offsetHeight,
                autoFit: 'view',
                behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element', 'collapse-expand'],
                layout: {
                    type: 'dagre',
                    rankdir: 'LR',
                    ranksep: 150,
                    nodesep: 60,
                },

                data: {
                    nodes: lanes.flatMap(lane => lane.events.map(event => ({
                        id: event.id,
                        // v5 里挂在 combo 上的是 `combo` 字段（早期写成 comboId，泳道根本没生效）
                        combo: lane.chapterId,
                        data: { ...event },
                    }))),
                    edges: causalities.map(edge => ({
                        id: edge.id,
                        source: edge.source,
                        target: edge.target,
                        data: { ...edge },
                    })),
                    combos: lanes.map(lane => ({
                        id: lane.chapterId,
                        data: { label: `${lane.chapterLabel} · ${lane.events.length} 个事件` },
                    })),
                },

                node: {
                    type: 'rect',
                    style: {
                        size: [140, 56],
                        radius: 8,
                        fill: (d: any) => fillOf((d.data as GraphEventNode).event_type),
                        fillOpacity: 0.9,
                        stroke: (d: any) => fillOf((d.data as GraphEventNode).event_type),
                        lineWidth: (d: any) => ((d.data as GraphEventNode).importance >= 8 ? 3 : 1),
                        labelText: (d: any) => (d.data as GraphEventNode).name,
                        labelFontSize: 11,
                        labelFill: '#fff',
                        labelFontWeight: 500,
                        labelWordWrap: true,
                        labelMaxWidth: 130,
                    },
                },

                edge: {
                    type: 'cubic-horizontal',
                    style: {
                        stroke: '#94A3B8',
                        // 心理动机（触发情绪/动机来自）与物理因果分得开
                        lineDash: (d: any) => (d.data?.causality_kind === 'psychological' ? [5, 5] : undefined),
                        lineWidth: 1.5,
                        endArrow: true,
                        labelText: (d: any) => d.data?.relationship_label || '',
                        labelFontSize: 10,
                        labelFill: '#475569',
                        labelBackground: true,
                        labelBackgroundFill: '#FFFFFF',
                        labelBackgroundOpacity: 0.9,
                    },
                },

                combo: {
                    type: 'rect',
                    style: {
                        fill: '#F8FAFC',
                        fillOpacity: 0.6,
                        stroke: '#CBD5E1',
                        lineWidth: 1,
                        radius: 8,
                        labelText: (d: any) => d.data?.label || d.id,
                        labelFontSize: 12,
                        labelFill: '#334155',
                        labelFontWeight: 600,
                    },
                },
            })

            await graph.render()
            if (cancelled) {
                // 范围已经切走了，这一版图形作废
                graph.destroy()
                return
            }
            graphRef.current = graph

            graph.on('node:click', (event: any) => {
                const data = event.itemId
                    ? graph.getNodeData(event.itemId)?.data as unknown as GraphEventNode | undefined
                    : undefined
                if (data && data.type === 'event') setSelectedEvent(data)
            })
            graph.on('canvas:click', () => setSelectedEvent(null))
        }

        loadAndRender()

        return () => {
            cancelled = true
            if (graphRef.current) {
                graphRef.current.destroy()
                graphRef.current = null
            }
        }
    }, [workId, selectedChapter])

    return (
        <div className="relative w-full h-full bg-surface-1">
            {/* 事件详情 */}
            {selectedEvent && (
                <div className="absolute top-4 right-4 z-20 w-80 rounded-xl border border-line-1 bg-surface-1 p-4 shadow-apple">
                    <div className="flex items-start justify-between mb-3">
                        <h3 className="text-[15px] font-semibold text-ink-primary">事件详情</h3>
                        <button
                            onClick={() => setSelectedEvent(null)}
                            className="text-ink-tertiary transition-colors hover:text-ink-primary"
                        >
                            ✕
                        </button>
                    </div>

                    <div className="space-y-3">
                        <div>
                            <label className="text-[11px] font-semibold text-ink-tertiary uppercase tracking-wide">摘要</label>
                            <p className="mt-1 text-[13px] text-ink-primary">{selectedEvent.summary}</p>
                        </div>

                        <div className="flex items-center gap-6">
                            <div>
                                <label className="text-[11px] font-semibold text-ink-tertiary uppercase tracking-wide">章节</label>
                                <p className="mt-1 text-[13px] text-ink-secondary">{selectedEvent.chapter_label}</p>
                            </div>
                            <div>
                                <label className="text-[11px] font-semibold text-ink-tertiary uppercase tracking-wide">类型</label>
                                <p className="mt-1 text-[13px] text-ink-secondary">
                                    {EVENT_TYPE_LABELS[selectedEvent.event_type] || selectedEvent.event_type || '未标注'}
                                </p>
                            </div>
                            <div>
                                <label className="text-[11px] font-semibold text-ink-tertiary uppercase tracking-wide">重要性</label>
                                <p className="mt-1 text-[13px] text-ink-secondary">{selectedEvent.importance}/10</p>
                            </div>
                        </div>
                    </div>
                </div>
            )}

            {noCausality && !loading && !error && (
                <div className="absolute top-3 left-1/2 z-10 -translate-x-1/2 rounded bg-surface-2 px-3 py-1.5 text-[11px] text-ink-secondary">
                    {selectedChapter
                        ? '这一章的 L1 里没提取到事件之间的因果关系，只显示事件'
                        : '投影里没有事件之间的因果边，只显示事件'}
                </div>
            )}

            {loading && (
                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                    <div className="text-xs text-ink-secondary">加载剧情逻辑图...</div>
                </div>
            )}

            {error && !loading && (
                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                    <div className="text-center space-y-1">
                        <div className="text-xs text-ink-secondary">{error}</div>
                        <div className="text-[11px] text-ink-tertiary">图谱由 L1 提取结果现算，先把章节索引跑起来</div>
                    </div>
                </div>
            )}

            <div ref={containerRef} className="w-full h-full" />
        </div>
    )
}
