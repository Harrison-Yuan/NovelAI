import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Graph } from '@antv/g6'
import {
    getChaptersWithGraph,
    getGraphRelationships,
    isEventNode,
    type ChapterWithGraph,
    type GraphEdge,
    type GraphEntityKind,
    type GraphNode,
} from '@/api/graph-relationship.api'
import { TimelineSlider } from './TimelineSlider'
import { PlotSwimlaneView } from './PlotSwimlaneView'
import { messageDialog } from '@/components/ui/feedback'

interface RelationshipGraphDialogProps {
    workId: string
    onClose: () => void
}

type NodeKind = GraphEntityKind | 'event'

interface NodeStyle {
    fill: string
    stroke: string
    shape: string
    size: number
    label: string
}

// 节点 type 直接来自 L1 的实体标签：把"净化司"画成人是把读者往坑里带，
// 所以机构/物品/概念都必须和自己的颜色与形状
const NODE_STYLES: Record<NodeKind, NodeStyle> = {
    person: { fill: '#EBF5FF', stroke: '#3B82F6', shape: 'circle', size: 40, label: '人物' },
    organization: { fill: '#F5F3FF', stroke: '#8B5CF6', shape: 'circle', size: 34, label: '组织' },
    location: { fill: '#F0FDF4', stroke: '#22C55E', shape: 'rect', size: 30, label: '地点' },
    item: { fill: '#FEF9C3', stroke: '#CA8A04', shape: 'rect', size: 26, label: '物品' },
    concept: { fill: '#F1F5F9', stroke: '#64748B', shape: 'diamond', size: 26, label: '概念' },
    event: { fill: '#FFF7ED', stroke: '#F97316', shape: 'diamond', size: 20, label: '事件' },
}

const PARTICIPATED_COLOR = '#CBD5E1'   // 人物—事件的从属边，压到最弱
const CAUSALITY_COLOR = '#DC2626'      // 事件之间的因果/动机
const DEFAULT_RELATION_COLOR = '#9CA3AF'

// 关系名是中文：L1 词表（师徒/爱慕/战斗/合作…）加用户在圣经里手填的任意词，
// 认不出的统一走灰色，不假装它是某个已知类别
const RELATION_PALETTES: { color: string; keys: string[] }[] = [
    { color: '#10B981', keys: ['家人', '父', '母', '兄', '姐', '弟', '妹', '亲', '族'] },
    { color: '#F59E0B', keys: ['师徒', '师', '传承', '教导', '受业'] },
    { color: '#EC4899', keys: ['爱', '恋', '慕', '情'] },
    { color: '#EF4444', keys: ['敌', '仇', '冲突', '战斗', '背叛', '杀'] },
    { color: '#3B82F6', keys: ['合作', '保护', '追随', '帮助', '盟', '友'] },
    { color: '#8B5CF6', keys: ['隶属', '所属', '组织', '统治'] },
]

const MAX_NODES = 50
const MAX_EDGES = 100

const relationColor = (relation?: string): string => {
    if (!relation) return DEFAULT_RELATION_COLOR
    const hit = RELATION_PALETTES.find(p => p.keys.some(k => relation.includes(k)))
    return hit ? hit.color : DEFAULT_RELATION_COLOR
}

const nodeStyle = (kind: string): NodeStyle =>
    NODE_STYLES[kind as NodeKind] ?? NODE_STYLES.person

const edgeDatum = (d: { data?: unknown }): GraphEdge => (d?.data ?? {}) as GraphEdge
const nodeDatum = (d: { data?: unknown }): GraphNode => (d?.data ?? {}) as GraphNode

/** Tooltip 是拼进 innerHTML 的，正文里的尖括号得先转义 */
const HTML_ESCAPES: Record<string, string> = {
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
}
const esc = (text: unknown): string =>
    String(text ?? '').replace(/[&<>"]/g, c => HTML_ESCAPES[c])

const EVENT_TYPE_LABELS: Record<string, string> = {
    Setup: '铺垫',
    Climax: '高潮',
    Resolution: '收束',
}

function tooltipHtml(node: GraphNode): string {
    if (isEventNode(node)) {
        const type = EVENT_TYPE_LABELS[node.event_type] || node.event_type
        return `
            <div style="padding:12px;max-width:300px">
                <div style="font-weight:600;margin-bottom:6px;color:#F97316">📌 ${esc(node.name)}</div>
                <div style="font-size:12px;color:#374151;line-height:1.6">${esc(node.summary) || '无摘要'}</div>
                <div style="font-size:11px;color:#9CA3AF;margin-top:8px">
                    ${esc(node.chapter_label)}${type ? ` · ${esc(type)}` : ''} · 重要性 ${node.importance}
                </div>
            </div>`
    }

    const states = (node.states || [])
        .map(s => `
            <div style="font-size:12px;line-height:1.6">
                <strong>${esc(s.attribute)}</strong>：${esc(s.old_value) ? `${esc(s.old_value)} → ` : ''}${esc(s.value)}
                <span style="color:#9CA3AF">（${esc(s.chapter_label)}）</span>
            </div>`)
        .join('')

    return `
        <div style="padding:12px;max-width:320px">
            <div style="font-weight:600;color:#3B82F6;margin-bottom:4px">
                ${esc(nodeStyle(node.type).label)} ${esc(node.name)}
            </div>
            ${node.description ? `<div style="font-size:12px;color:#6B7280">${esc(node.description)}</div>` : ''}
            <div style="font-size:11px;color:#9CA3AF;margin-top:6px">出场 ${node.chapter_count} 章</div>
            ${states ? `<div style="margin-top:8px;padding-top:8px;border-top:1px solid #EEE">${states}</div>` : ''}
        </div>`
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
            maxIteration: 300,
            minMovement: 1,
            distanceThresholdMode: 'mean',
            animation: false,
        }
    },
    dagre: {
        name: '层次布局',
        config: {
            type: 'dagre',
            rankdir: 'TB',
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
            rows: undefined,
            cols: undefined,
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
    const worldContainerRef = useRef<HTMLDivElement>(null)
    const worldGraphRef = useRef<Graph | null>(null)

    const [status, setStatus] = useState<'loading' | 'ready' | 'empty' | 'error'>('loading')
    const [error, setError] = useState<string | null>(null)
    const [truncated, setTruncated] = useState(false)
    const [currentLayout, setCurrentLayout] = useState<LayoutType>('force')
    const [legendCollapsed, setLegendCollapsed] = useState(true)

    const [viewType, setViewType] = useState<'world' | 'plot'>('world')

    // 章节列表来自投影（有事件节点的章）；selectedChapter 为 '' 表示全书投影
    const [chapters, setChapters] = useState<ChapterWithGraph[]>([])
    const [selectedChapter, setSelectedChapter] = useState<string>('')
    const [graphLoading, setGraphLoading] = useState(false)
    const [chaptersLoaded, setChaptersLoaded] = useState(false)
    const [reloadKey, setReloadKey] = useState(0)

    useEffect(() => {
        let cancelled = false
        const loadChapters = async () => {
            try {
                const data = await getChaptersWithGraph(workId)
                if (cancelled) return
                setChapters(data.chapters)
                if (data.chapters.length > 0) setSelectedChapter(data.chapters[0].chapter_id)
            } catch (err) {
                console.error('加载章节列表失败:', err)
                if (!cancelled) setError((err as { backendMessage?: string }).backendMessage || '章节列表加载失败')
            } finally {
                if (!cancelled) setChaptersLoaded(true)
            }
        }
        loadChapters()
        return () => { cancelled = true }
    }, [workId, reloadKey])

    useEffect(() => {
        if (!worldContainerRef.current || !chaptersLoaded) return
        if (viewType !== 'world') return

        let cancelled = false

        const loadData = async () => {
            try {
                setStatus('loading')
                setGraphLoading(true)
                setError(null)
                setTruncated(false)

                // 空串 = 不传 chapter_id，读全书投影
                const graphData = await getGraphRelationships(workId, {
                    chapterId: selectedChapter || undefined,
                    maxNodes: MAX_NODES,
                    maxEdges: MAX_EDGES,
                })
                if (cancelled) return

                const nodes = graphData.nodes
                const edges = graphData.edges

                if (nodes.length === 0) {
                    setStatus('empty')
                    setGraphLoading(false)
                    return
                }

                const nameById = new Map(nodes.map(n => [n.id, n.name]))
                const labelOf = (id: string) => nameById.get(id) || id

                const g6Data = {
                    nodes: nodes.map(node => ({
                        id: node.id,
                        data: { ...node, label: node.name },
                    })),
                    edges: edges.map(edge => ({
                        id: edge.id,
                        source: edge.source,
                        target: edge.target,
                        data: { ...edge, label: edge.relationship_label || '' },
                    })),
                }

                setTruncated(nodes.length >= MAX_NODES || edges.length >= MAX_EDGES)

                if (worldGraphRef.current) {
                    worldGraphRef.current.destroy()
                    worldGraphRef.current = null
                }
                if (!worldContainerRef.current) return
                worldContainerRef.current.innerHTML = ''

                const graph = new Graph({
                    container: worldContainerRef.current,
                    width: worldContainerRef.current.offsetWidth,
                    height: worldContainerRef.current.offsetHeight,
                    data: g6Data,
                    layout: LAYOUT_CONFIGS[currentLayout].config,

                    node: {
                        type: (d: any) => nodeStyle(nodeDatum(d).type).shape,
                        style: {
                            size: (d: any) => nodeStyle(nodeDatum(d).type).size,
                            fill: (d: any) => nodeStyle(nodeDatum(d).type).fill,
                            stroke: (d: any) => nodeStyle(nodeDatum(d).type).stroke,
                            lineWidth: 2,
                            // 事件靠 Tooltip 看摘要，标上名字只会糊成一团
                            labelText: (d: any) => (isEventNode(nodeDatum(d)) ? '' : d.data.label),
                            labelFill: '#000',
                            labelFontSize: 12,
                            labelPosition: 'bottom',
                        },
                    },

                    edge: {
                        style: {
                            stroke: (d: any) => {
                                const edge = edgeDatum(d)
                                if (edge.type === 'causality') return CAUSALITY_COLOR
                                if (edge.type === 'participated') return PARTICIPATED_COLOR
                                return relationColor(edge.relationship_type)
                            },
                            lineWidth: (d: any) => {
                                const edge = edgeDatum(d)
                                if (edge.type === 'causality') return 3
                                if (edge.type === 'participated') return 1
                                // 强度是投影由情感强度换算的 [1-10]
                                return 1 + ((edge.strength ?? 5) / 10) * 2
                            },
                            // 虚线 = 还没被确认为设定：L1 提取的、心理动机类的因果
                            lineDash: (d: any) => {
                                const edge = edgeDatum(d)
                                if (edge.type === 'causality') {
                                    return edge.causality_kind === 'psychological' ? [6, 4] : undefined
                                }
                                return edge.origin === 'l1' ? [4, 3] : undefined
                            },
                            endArrow: (d: any) => edgeDatum(d).type !== 'participated',
                            labelText: (d: any) => (edgeDatum(d).type === 'participated' ? '' : d.data.label),
                            labelFill: '#666',
                            labelFontSize: 10,
                            labelBackground: true,
                            labelBackgroundFill: '#fff',
                            labelBackgroundOpacity: 0.9,
                        },
                    },

                    plugins: [
                        {
                            type: 'tooltip',
                            enable: true,
                            getContent: (_evt: any, items: any) => {
                                if (!items || items.length === 0) return ''
                                const item = items[0]
                                const data = (item.model || item).data || item
                                return data && data.type ? tooltipHtml(data as GraphNode) : ''
                            },
                        },
                    ],

                    behaviors: ['drag-canvas', 'zoom-canvas', 'drag-element'],
                })

                await graph.render()
                if (cancelled) {
                    // 切章节/切视图时这一版已经作废：渲染完也得收回，别留两个实例抢同一容器
                    graph.destroy()
                    return
                }

                graph.on('node:click', (event: any) => {
                    const nodeData = event.itemId ? graph.getNodeData(event.itemId) : null
                    const node = (nodeData as { data?: GraphNode } | undefined)?.data
                    if (!node || !isEventNode(node)) return
                    messageDialog({
                        title: `事件详情 · ${node.chapter_label}`,
                        message: node.summary || node.name,
                    })
                })

                graph.on('edge:click', (event: any) => {
                    const edgeData = event.itemId ? graph.getEdgeData(event.itemId) : null
                    const edge = (edgeData as { data?: GraphEdge } | undefined)?.data
                    if (!edge || edge.type !== 'causality') return
                    messageDialog({
                        title: `因果链 · ${edge.relationship_label || '因果'}`,
                        message: [
                            `原因事件：${labelOf(edge.source)}`,
                            `结果事件：${labelOf(edge.target)}`,
                            `类别：${edge.causality_kind === 'psychological' ? '心理动机' : '物理因果'}`,
                            ``,
                            edge.description || '（L1 未记录这条因果的说明）',
                        ].join('\n'),
                    })
                })

                worldGraphRef.current = graph
                setStatus('ready')
                setGraphLoading(false)
            } catch (err) {
                if (cancelled) return
                console.error('加载关系图谱失败:', err)
                setStatus('error')
                setError((err as { backendMessage?: string }).backendMessage || '加载失败，请重试')
                setGraphLoading(false)
            }
        }

        loadData()

        return () => {
            cancelled = true
            setGraphLoading(false)
            if (worldGraphRef.current) {
                worldGraphRef.current.destroy()
                worldGraphRef.current = null
            }
        }
    }, [workId, selectedChapter, chaptersLoaded, viewType, currentLayout, reloadKey])

    // 布局是"这一次渲染用什么布局"，改了就交给 effect 重建图形
    const handleLayoutChange = (newLayout: LayoutType) => {
        if (newLayout === currentLayout) return
        setCurrentLayout(newLayout)
    }

    useEffect(() => {
        const handleResize = () => {
            if (worldGraphRef.current && worldContainerRef.current) {
                worldGraphRef.current.resize(
                    worldContainerRef.current.offsetWidth,
                    worldContainerRef.current.offsetHeight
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
                className="absolute inset-0 bg-black/60 backdrop-blur-[2px]"
                onClick={onClose}
            />

            {/* 弹窗内容 */}
            <div className="relative flex h-[85vh] w-[90vw] max-w-7xl flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
                {/* 头部 */}
                <div className="flex-none flex items-center justify-between px-6 py-4 border-b border-line-1">
                    <div className="flex items-center gap-4">
                        <h2 className="text-[13px] font-semibold text-ink-primary">关系图谱</h2>

                        {/* 视图切换 */}
                        <div className="flex items-center gap-2 border-l border-line-1 pl-4">
                            <span className="text-xs text-ink-secondary">视图:</span>
                            <div className="flex gap-1">
                                <button
                                    onClick={() => setViewType('world')}
                                    className={`px-3 py-1 text-xs rounded transition-colors flex items-center gap-1 ${viewType === 'world'
                                        ? 'bg-brand-500 text-white'
                                        : 'bg-surface-2 text-ink-primary hover:bg-surface-3'
                                        }`}
                                >
                                    <span>🌍</span>
                                    <span>世界观</span>
                                </button>
                                <button
                                    onClick={() => setViewType('plot')}
                                    className={`px-3 py-1 text-xs rounded transition-colors flex items-center gap-1 ${viewType === 'plot'
                                        ? 'bg-brand-500 text-white'
                                        : 'bg-surface-2 text-ink-primary hover:bg-surface-3'
                                        }`}
                                >
                                    <span>📖</span>
                                    <span>剧情</span>
                                </button>
                            </div>
                        </div>

                        {/* 布局切换（仅世界观视图有布局可言） */}
                        {viewType === 'world' && (
                            <div className="flex items-center gap-2 border-l border-line-1 pl-4">
                                <span className="text-xs text-ink-secondary">布局:</span>
                                <div className="flex gap-1">
                                    {(Object.keys(LAYOUT_CONFIGS) as LayoutType[]).map((layout) => (
                                        <button
                                            key={layout}
                                            onClick={() => handleLayoutChange(layout)}
                                            className={`px-3 py-1 text-xs rounded transition-colors ${currentLayout === layout
                                                ? 'bg-brand-500 text-white'
                                                : 'bg-surface-2 text-ink-primary hover:bg-surface-3'
                                                }`}
                                            disabled={status === 'loading'}
                                        >
                                            {LAYOUT_CONFIGS[layout].name}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        )}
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

                {/* 时间轴（选章 = 只看那一章的投影；清空 = 全书） */}
                {chapters.length > 0 && (
                    <TimelineSlider
                        chapters={chapters}
                        selectedChapter={selectedChapter}
                        onChapterChange={setSelectedChapter}
                        loading={graphLoading}
                    />
                )}

                {/* 图谱容器 */}
                <div className="flex-1 overflow-hidden relative">
                    {viewType === 'world' && (
                        <>
                            {status === 'loading' && (
                                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                                    <div className="text-xs text-ink-secondary">加载中...</div>
                                </div>
                            )}

                            {status === 'empty' && (
                                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                                    <div className="max-w-md text-center space-y-2">
                                        <div className="text-xs text-ink-secondary">
                                            {selectedChapter
                                                ? '这一章的 L1 里还没有事件与关系'
                                                : '这本书还没有图谱投影'}
                                        </div>
                                        <div className="text-[11px] text-ink-tertiary">
                                            图谱由 L1 提取结果现算：先在设置里开启索引，或换一章看看
                                        </div>
                                    </div>
                                </div>
                            )}

                            {status === 'error' && (
                                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                                    <div className="text-center space-y-2">
                                        <div className="text-xs text-error">{error}</div>
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            onClick={() => {
                                                setStatus('loading')
                                                setChaptersLoaded(false)
                                                setReloadKey(key => key + 1)
                                            }}
                                        >
                                            重试
                                        </Button>
                                    </div>
                                </div>
                            )}

                            {truncated && status === 'ready' && (
                                <div className="absolute bottom-3 left-3 z-10 rounded bg-surface-1/90 px-2 py-1 text-[11px] text-ink-tertiary">
                                    已按 {MAX_NODES} 节点 / {MAX_EDGES} 边截断，图上不是全部
                                </div>
                            )}

                            <div ref={worldContainerRef} className="w-full h-full" />
                        </>
                    )}

                    {viewType === 'plot' && (
                        <PlotSwimlaneView
                            workId={workId}
                            selectedChapter={selectedChapter}
                        />
                    )}
                </div>

                {/* 图例 */}
                {viewType === 'world' && (
                    <div className="absolute top-4 right-4 bg-white/90 dark:bg-[#1c1c1e]/90 backdrop-blur-sm rounded-lg shadow-apple text-xs">
                        <button
                            onClick={() => setLegendCollapsed(!legendCollapsed)}
                            className="w-full flex items-center justify-between px-4 py-3 hover:bg-surface-2 rounded-t-lg transition-colors"
                        >
                            <span className="font-semibold text-ink-primary">图例</span>
                            <span className="text-ink-tertiary">{legendCollapsed ? '▼' : '▲'}</span>
                        </button>

                        {!legendCollapsed && (
                            <div className="px-4 pb-4 border-t border-line-1">
                                <div className="space-y-2 mt-3 mb-4">
                                    <div className="text-xs font-medium text-ink-secondary mb-2">节点类型</div>
                                    {(Object.keys(NODE_STYLES) as NodeKind[]).map((kind) => {
                                        const style = NODE_STYLES[kind]
                                        return (
                                            <div key={kind} className="flex items-center gap-2">
                                                <span
                                                    className="inline-block border-2"
                                                    style={{
                                                        width: 16,
                                                        height: 16,
                                                        background: style.fill,
                                                        borderColor: style.stroke,
                                                        borderRadius: style.shape === 'circle' ? '50%' : 2,
                                                        transform: style.shape === 'diamond' ? 'rotate(45deg)' : undefined,
                                                    }}
                                                />
                                                <span className="text-ink-primary">{style.label}</span>
                                                <span className="text-[11px] text-ink-tertiary">
                                                    {style.size}px {style.shape}
                                                </span>
                                            </div>
                                        )
                                    })}
                                </div>

                                <div className="space-y-2 border-t border-line-1 pt-3">
                                    <div className="text-xs font-medium text-ink-secondary mb-2">边</div>
                                    {[
                                        { color: CAUSALITY_COLOR, text: '因果（物理，实线）' },
                                        { color: CAUSALITY_COLOR, text: '动机（心理，虚线）', dash: true },
                                        { color: DEFAULT_RELATION_COLOR, text: '关系（虚线 = L1 提取）', dash: true },
                                        { color: '#10B981', text: '关系（实线 = 圣经手填）' },
                                        { color: PARTICIPATED_COLOR, text: '人物参与事件' },
                                    ].map(item => (
                                        <div key={item.text} className="flex items-center gap-2">
                                            <span
                                                className="inline-block w-8"
                                                style={{
                                                    height: 2,
                                                    background: item.dash
                                                        ? `repeating-linear-gradient(90deg, ${item.color} 0 4px, transparent 4px 7px)`
                                                        : item.color,
                                                }}
                                            />
                                            <span className="text-ink-primary">{item.text}</span>
                                        </div>
                                    ))}
                                </div>

                                <div className="mt-4 pt-3 border-t border-line-1 text-xs text-ink-secondary">
                                    <div>• 悬停看详情，点击事件/因果边看全文</div>
                                    <div>• 拖拽节点调整位置，滚轮缩放</div>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>
        </div>
    )
}
