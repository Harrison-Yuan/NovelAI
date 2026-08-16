import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Graph } from '@antv/g6'
import { getGraphRelationships, getChaptersWithGraph } from '@/api/graph-relationship.api'
import type { GraphNode, GraphEdge, Chapter } from '@/api/graph-relationship.api'
import { TimelineSlider } from './TimelineSlider'
import { PlotSwimlaneView } from './PlotSwimlaneView'
import { messageDialog } from '@/components/ui/feedback'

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
    causality: '#dc2626', // ✅ 深红色 - 因果链（O-E-C-S）
    other: '#6b7280'      // 灰色 - 其他
}

// 视觉编码配置 - 策略 A
const NODE_COLORS: Record<string, { fill: string, stroke: string }> = {
    person: { fill: '#EBF5FF', stroke: '#3B82F6' },      // 蓝色 - 人物
    location: { fill: '#F0FDF4', stroke: '#22C55E' },    // 绿色 - 地点
    event: { fill: '#FFF7ED', stroke: '#F97316' }        // 橙色 - 事件
}

const NODE_SHAPES: Record<string, string> = {
    person: 'circle',       // 圆形 - 主体
    location: 'rect',       // 矩形 - 容器
    event: 'diamond'        // 菱形 - 关键点
}

const NODE_SIZES: Record<string, number> = {
    person: 40,        // 人物最大
    location: 30,      // 地点中等
    event: 20          // 事件最小（连接枢纽）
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
            maxIteration: 300,  // ✅ 优化：减少迭代次数 1000 → 300
            minMovement: 1,     // ✅ 优化：提高阈值 0.5 → 1
            distanceThresholdMode: 'mean',
            animation: false,   // ✅ 优化：禁用动画提升性能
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
    // ✅ 世界观视图独立的 ref
    const worldContainerRef = useRef<HTMLDivElement>(null)
    const worldGraphRef = useRef<Graph | null>(null)

    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [currentLayout, setCurrentLayout] = useState<LayoutType>('force')
    const [legendCollapsed, setLegendCollapsed] = useState(true)  // 图例默认收起

    // ✅ 视图类型状态
    const [viewType, setViewType] = useState<'world' | 'plot'>('world')

    // ✅ 时间轴相关状态
    const [chapters, setChapters] = useState<Chapter[]>([])
    const [selectedChapter, setSelectedChapter] = useState<string>('')
    const [graphLoading, setGraphLoading] = useState(false)
    const [isInitialized, setIsInitialized] = useState(false)

    // ✅ 加载章节列表
    useEffect(() => {
        const loadChapters = async () => {
            try {
                const data = await getChaptersWithGraph(workId)
                const chapterList = data.chapters || []
                setChapters(chapterList)

                // ✅ 默认选中第一章
                if (chapterList.length > 0) {
                    setSelectedChapter(chapterList[0].chapter_id)
                    setIsInitialized(true)
                }
            } catch (err) {
                console.error('加载章节列表失败:', err)
                setIsInitialized(true) // 即使失败也标记为已初始化
            }
        }
        loadChapters()
    }, [workId])

    // ✅ 加载图谱数据（支持章节筛选）
    useEffect(() => {
        // 等待章节列表加载完成且有选中章节
        if (!worldContainerRef.current || !selectedChapter || !isInitialized) return

        // ✅ 只在世界观视图时渲染
        if (viewType !== 'world') return

        const loadData = async () => {
            try {
                setLoading(true)
                setGraphLoading(true)
                setError(null)

                // 从 KùzuDB 加载关系图谱数据(按章节筛选,限制数据量)
                const graphData = await getGraphRelationships(workId, selectedChapter, 50, 100)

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

                if (nodes.length === 0) {
                    setError('暂无图谱数据')
                    setLoading(false)
                    return
                }

                // ✅ 数据量提示
                if (nodes.length >= 50 || edges.length >= 100) {
                    console.warn('⚠️ 数据量已达到限制,部分数据可能未显示')
                }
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
                                // ✅ 传递所有原始字段
                                ...node,  // 包含 name, description, state 等所有字段
                                label: node.name,
                                type: node.type,
                                location_text: node.location_text || '',
                                ...colors
                            }
                        }
                    }),
                    edges: edges.map(edge => ({
                        id: edge.id || `${edge.source}-${edge.target}`,  // 🔥 边 id 可能为空
                        source: edge.source,
                        target: edge.target,
                        data: {
                            label: edge.relationship_label || edge.type,
                            type: edge.type,
                            color: RELATIONSHIP_COLORS[edge.relationship_type || 'other'] || RELATIONSHIP_COLORS.other,  // 🔥 添加默认值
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

                // ✅ 优化：直接使用转换后的数据，无需额外处理
                console.log('🎨 G6 数据:', {
                    nodes: g6Data.nodes.length,
                    edges: g6Data.edges.length,
                    combos: g6Data.combos.length,
                })

                // 销毁旧的图实例（如果存在）

                if (worldGraphRef.current) {
                    console.log('🗑️  销毁旧的图实例')
                    worldGraphRef.current.destroy()
                    worldGraphRef.current = null
                }

                // 确保容器存在且已清空
                if (!worldContainerRef.current) {
                    console.error('❌ 容器不存在')
                    return
                }

                // 清空容器内容，防止重复渲染
                worldContainerRef.current.innerHTML = ''

                console.log('🎨 开始创建 G6 图实例...')

                // 创建 G6 图实例 - 使用当前选择的布局
                const graph = new Graph({
                    container: worldContainerRef.current!,
                    width: worldContainerRef.current!.offsetWidth,
                    height: worldContainerRef.current!.offsetHeight,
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
                            // ✅ 简化标签显示，避免重叠
                            labelText: (d: any) => {
                                // 事件节点不显示标签（通过 Tooltip 显示）
                                if (d.data.type === 'event') {
                                    return ''
                                }
                                return d.data.label
                            },
                            labelFill: '#000',
                            labelFontSize: 12,
                            labelPosition: 'bottom',
                        },
                    },

                    // 边样式 - 区分不同类型
                    edge: {
                        style: {
                            stroke: (d: any) => {
                                // ✅ 因果链使用深红色
                                if (d.data.type === 'causality') {
                                    return RELATIONSHIP_COLORS.causality
                                }
                                // 其他关系使用默认颜色
                                return '#99ADD1'
                            },
                            lineWidth: (d: any) => {
                                // ✅ 因果链更粗
                                if (d.data.type === 'causality') {
                                    return 3
                                }
                                return 2
                            },
                            lineDash: undefined,
                            endArrow: true,
                            labelText: (d: any) => d.data.label,
                            labelFill: '#666',
                            labelFontSize: 10,
                            labelBackground: true,
                            labelBackgroundFill: '#fff',
                            labelBackgroundOpacity: 0.9,
                        },
                    },

                    // ✅ 添加 Tooltip 插件
                    plugins: [
                        {
                            type: 'tooltip',
                            enable: true,
                            getContent: (_evt: any, items: any) => {
                                if (!items || items.length === 0) return ''

                                const item = items[0]
                                const model = item.model || item
                                const data = model.data || model

                                // 事件节点 Tooltip
                                if (data.type === 'event') {
                                    return `
                                        <div style="padding: 12px; max-width: 300px;">
                                            <div style="font-weight: bold; margin-bottom: 8px; color: #F97316;">
                                                📌 ${data.name || data.label}
                                            </div>
                                            <div style="font-size: 12px; color: #666; line-height: 1.5;">
                                                ${data.summary || '无详情'}
                                            </div>
                                            ${data.chapter_id ? `<div style="font-size: 11px; color: #999; margin-top: 8px;">章节: ${data.chapter_id}</div>` : ''}
                                        </div>
                                    `
                                }


                                // 人物节点 Tooltip
                                if (data.type === 'person') {
                                    // ✅ 调试：查看 data 结构
                                    console.log('👤 人物节点数据:', data)

                                    // ✅ 解析 JSON 字符串字段
                                    const parseJsonField = (field: any): string => {
                                        if (!field) return ''
                                        if (typeof field === 'string') {
                                            try {
                                                const parsed = JSON.parse(field)
                                                if (Array.isArray(parsed)) {
                                                    return parsed.join('、')
                                                }
                                                return parsed
                                            } catch {
                                                return field
                                            }
                                        }
                                        return String(field)
                                    }

                                    const stateInfo = data.state ? `
                                        <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid #eee;">
                                            <div style="font-weight: bold; color: #9333EA; margin-bottom: 4px; display: flex; align-items: center; gap: 4px;">
                                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                                    <path d="M3 3v18h18"/>
                                                    <path d="M18 17V9"/>
                                                    <path d="M13 17V5"/>
                                                    <path d="M8 17v-3"/>
                                                </svg>
                                                当前状态
                                            </div>
                                            <div style="font-size: 12px; line-height: 1.6;">
                                                ${data.state.level ? `<div><strong>等级:</strong> ${parseJsonField(data.state.level)}</div>` : ''}
                                                ${data.state.personality ? `<div><strong>性格:</strong> ${parseJsonField(data.state.personality)}</div>` : ''}
                                                ${data.state.abilities ? `<div><strong>能力:</strong> ${parseJsonField(data.state.abilities)}</div>` : ''}
                                                ${data.state.changes ? `<div style="margin-top: 4px; color: #666;"><strong>变化:</strong> ${parseJsonField(data.state.changes)}</div>` : ''}
                                            </div>
                                        </div>
                                    ` : ''

                                    return `
                                        <div style="padding: 12px; max-width: 300px;">
                                            <div style="font-weight: bold; color: #3B82F6; margin-bottom: 4px;">
                                                👤 ${data.name || data.label}
                                            </div>
                                            ${data.description ? `<div style="font-size: 12px; color: #666;">${data.description}</div>` : ''}
                                            ${stateInfo}
                                        </div>
                                    `
                                }

                                return ''
                            },
                        },
                    ],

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

                // ✅ 添加节点点击事件
                graph.on('node:click', (event: any) => {
                    const nodeData = event.itemId ? graph.getNodeData(event.itemId) : null
                    if (!nodeData) return

                    console.log('🖱️ 点击节点:', nodeData)

                    // 事件节点显示详情
                    if (nodeData.type === 'event') {
                        messageDialog({
                            title: '事件详情',
                            message: `${nodeData.summary || nodeData.name}`,
                        })
                    }
                })

                // ✅ 添加边点击事件
                graph.on('edge:click', (event: any) => {
                    const edgeData = event.itemId ? graph.getEdgeData(event.itemId) : null
                    if (!edgeData) return

                    console.log('🖱️ 点击边:', edgeData)

                    // ✅ 因果链显示详情
                    if (edgeData.type === 'causality') {
                        const sourceNode = graph.getNodeData(edgeData.source)
                        const targetNode = graph.getNodeData(edgeData.target)

                        const details = [
                            `因果关系: ${edgeData.relationship_label}`,
                            ``,
                            `源事件: ${sourceNode?.name || '未知'}`,
                            `目标事件: ${targetNode?.name || '未知'}`,
                            ``,
                            `描述: ${edgeData.description || '无'}`
                        ].join('\n')

                        messageDialog({
                            title: '因果链详情',
                            message: details,
                        })
                    }
                })


                worldGraphRef.current = graph
                setLoading(false)
                setGraphLoading(false)  // ✅ 重置加载状态

            } catch (err) {
                console.error('加载关系图谱失败:', err)
                setError('加载失败，请重试')
                setLoading(false)
                setGraphLoading(false)  // ✅ 重置加载状态
            }
        }

        loadData()

        // 清理函数
        return () => {
            console.log('🧹 组件卸载，清理图实例')
            if (worldGraphRef.current) {
                worldGraphRef.current.destroy()
                worldGraphRef.current = null
            }
        }
    }, [workId, selectedChapter, isInitialized, viewType])  // ✅ 添加 viewType 依赖
    // ✅ 依赖 selectedChapter，章节切换时重新加载


    // 切换布局
    const handleLayoutChange = async (newLayout: LayoutType) => {
        if (!worldGraphRef.current || newLayout === currentLayout) return

        setCurrentLayout(newLayout)

        // 使用 G6 的 layout API 切换布局
        try {
            console.log(`🔄 切换布局: ${LAYOUT_CONFIGS[newLayout].name}`)
            await worldGraphRef.current.layout(LAYOUT_CONFIGS[newLayout].config)
            console.log('✅ 布局切换完成')
        } catch (err) {
            console.error('布局切换失败:', err)
        }
    }


    // 窗口大小变化时调整图谱大小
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
                className="absolute inset-0 bg-black/40 backdrop-blur-[2px]"
                onClick={onClose}
            />

            {/* 弹窗内容 */}
            <div className="relative flex h-[85vh] w-[90vw] max-w-7xl flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
                {/* 头部 */}
                <div className="flex-none flex items-center justify-between px-6 py-4 border-b border-line-1">
                    <div className="flex items-center gap-4">
                        <h2 className="text-[13px] font-semibold text-ink-primary">关系图谱</h2>

                        {/* ✅ 视图切换按钮组 */}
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

                        {/* 布局切换按钮组（仅世界观显示） */}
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
                                            disabled={loading}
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

                {/* ✅ 时间轴 */}
                {chapters.length > 0 && (
                    <TimelineSlider
                        chapters={chapters}
                        selectedChapter={selectedChapter}
                        onChapterChange={(chapterId) => {
                            setSelectedChapter(chapterId)
                        }}
                        loading={graphLoading}
                    />
                )}

                {/* ✅ 图谱容器 - 支持视图切换 */}
                <div className="flex-1 overflow-hidden relative">
                    {/* 世界观图谱 */}
                    {viewType === 'world' && (
                        <>
                            {loading && (
                                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                                    <div className="text-center">
                                        <div className="text-xs text-ink-secondary">加载中...</div>
                                    </div>
                                </div>
                            )}

                            {error && (
                                <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface-1">
                                    <div className="text-center">
                                        <div className="text-xs text-ink-secondary">{error}</div>
                                    </div>
                                </div>
                            )}

                            <div ref={worldContainerRef} className="w-full h-full" />
                        </>
                    )}

                    {/* 剧情视图 */}
                    {viewType === 'plot' && (
                        <PlotSwimlaneView
                            workId={workId}
                            selectedChapter={selectedChapter}
                        />
                    )}
                </div>

                {/* 图例 - 仅世界观图谱显示 */}
                {viewType === 'world' && (

                    <div className="absolute top-4 right-4 bg-white/90 dark:bg-[#1c1c1e]/90 backdrop-blur-sm rounded-lg shadow-apple text-xs">
                        {/* 图例标题 - 可点击折叠 */}
                        <button
                            onClick={() => setLegendCollapsed(!legendCollapsed)}
                            className="w-full flex items-center justify-between px-4 py-3 hover:bg-surface-2 rounded-t-lg transition-colors"
                        >
                            <span className="font-semibold text-ink-primary">图例</span>
                            <span className="text-ink-tertiary">
                                {legendCollapsed ? '▼' : '▲'}
                            </span>
                        </button>

                        {/* 图例内容 - 可折叠 */}
                        {!legendCollapsed && (
                            <div className="px-4 pb-4 border-t border-line-1">
                                {/* 节点类型 - 视觉编码 */}
                                <div className="space-y-2 mt-3 mb-4">
                                    <div className="text-xs font-medium text-ink-secondary mb-2">节点类型</div>

                                    {/* Person - 圆形 */}
                                    <div className="flex items-center gap-2">
                                        <div className="w-6 h-6 rounded-full bg-brand-300/20 border-2 border-brand-500"></div>
                                        <span className="text-ink-primary">人物 (Person)</span>
                                        <span className="text-xs text-ink-tertiary">40px 圆形</span>
                                    </div>

                                    {/* Location - 矩形 */}
                                    <div className="flex items-center gap-2">
                                        <div className="w-6 h-6 bg-green-50 border-2 border-green-500"></div>
                                        <span className="text-ink-primary">地点 (Location)</span>
                                        <span className="text-xs text-ink-tertiary">30px 矩形</span>
                                    </div>

                                    {/* Event - 菱形 */}
                                    <div className="flex items-center gap-2">
                                        <div className="w-6 h-6 bg-orange-50 border-2 border-orange-500 rotate-45"></div>
                                        <span className="text-ink-primary">事件 (Event)</span>
                                        <span className="text-xs text-ink-tertiary">20px 菱形</span>
                                    </div>
                                </div>

                                {/* 关系类型 */}
                                <div className="space-y-2 border-t border-line-1 pt-3">
                                    <div className="text-xs font-medium text-ink-secondary mb-2">关系类型</div>
                                    <div className="flex items-center gap-2">
                                        <div className="w-8 h-0.5 bg-brand-300"></div>
                                        <span className="text-ink-primary">人物关系</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <div className="w-8 h-0.5 bg-green-300"></div>
                                        <span className="text-ink-primary">地点关系</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <div className="w-8 h-0.5 bg-orange-300"></div>
                                        <span className="text-ink-primary">事件关系</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                        <div className="w-8 h-0.5 bg-purple-300"></div>
                                        <span className="text-ink-primary">因果关系</span>
                                    </div>
                                </div>

                                {/* 操作提示 */}
                                <div className="mt-4 pt-3 border-t border-line-1 text-xs text-ink-secondary">
                                    <div>• 拖拽画布移动</div>
                                    <div>• 滚轮缩放</div>
                                    <div>• 拖拽节点调整位置</div>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>
        </div>
    )
}
