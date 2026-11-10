/**
 * 角色关系网可视化组件
 * 使用 React Flow 展示角色之间的关系
 *
 * 数据只有一个来源：世界圣经角色条目上的 char.relationships（手填、有向）。
 * 以前这里读的是另一套 SQL 表 —— 那张表写不进圣经、图谱也读不到，
 * 用户存的设定在两个界面上各自消失，现在两条线并成了一条。
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import ReactFlow, {
  Node,
  Edge,
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  MarkerType,
  BackgroundVariant,
  NodeMouseHandler,
  ConnectionMode,
  getNodesBounds,
} from 'reactflow'
import 'reactflow/dist/style.css'
import * as d3 from 'd3'
import { Plus, Download, Lightbulb } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { Character } from './CharacterPanel'
import { getCharacterRelationships, type CharacterRelationship } from '@/api/character.api'
import { AddRelationshipDialog } from './AddRelationshipDialog'
import { EditRelationshipDialog } from './EditRelationshipDialog'
import { toast } from '@/stores/toast.store'
import { tokenColor } from '@/lib/themeColors'

interface CharacterRelationshipGraphProps {
  characters: Character[]
  currentCharacterId?: string
}

// 关系词是用户随手写的中文（师徒/知己/敌对…），没有枚举可依赖：
// 按关键字染色，认不出的统一走灰色，不假装它是某个已知类别。
// ⚠️ 这里存的是**分类色板的档位名**（`--chart-4`），与圣经关系图（`RelationshipGraphDialog`）
// 同一族同一档位：家人在两张图里必须是同一个颜色，否则用户会以为是两回事。
// 边上拿的是 `tokenColor()` 读出来的具体色值 —— React Flow 的箭头 `markerEnd.color` 是 SVG
// **属性**而不是 CSS 属性，`var(...)` 写在那里不会被解析。
const RELATION_PALETTES: { tone: string; label: string; keys: string[] }[] = [
  {
    tone: '--chart-2',
    label: '亲缘',
    keys: ['家人', '父', '母', '兄', '姐', '弟', '妹', '亲', '族'],
  },
  { tone: '--chart-1', label: '师徒', keys: ['师徒', '师', '传承', '教导', '受业'] },
  { tone: '--chart-6', label: '爱恋', keys: ['爱', '恋', '慕', '情'] },
  { tone: '--error', label: '敌对', keys: ['敌', '仇', '冲突', '战斗', '背叛', '杀'] },
  { tone: '--chart-4', label: '协作', keys: ['合作', '保护', '追随', '帮助', '盟', '友'] },
  { tone: '--chart-5', label: '从属', keys: ['隶属', '所属', '组织', '统治'] },
]
const DEFAULT_RELATION_TONE = '--chart-7'

const relationColor = (relation: string): string => {
  const hit = RELATION_PALETTES.find((p) => p.keys.some((k) => relation.includes(k)))
  return tokenColor(hit ? hit.tone : DEFAULT_RELATION_TONE)
}

/** 对方还没建档时补出来的节点用这个前缀，避免和真实角色 id 撞上 */
const GHOST_PREFIX = 'ghost:'

/** 一个角色身上 (target, type) 唯一（后端就按这个去重），够当边的 key */
const relationshipKey = (rel: CharacterRelationship): string =>
  `${rel.source_id}::${rel.target}::${rel.type}`

interface GraphLink {
  id: string
  source: string
  target: string
  label: string
}

interface GraphNodeDatum {
  id: string
  name: string
  /** 只是被别人提到了，还没有自己的角色条目 */
  unregistered: boolean
}

const resolveNodeId = (name: string, chars: Character[]): string => {
  const char = chars.find((c) => c.name === name)
  return char ? char.id : `${GHOST_PREFIX}${name}`
}

const buildLinks = (chars: Character[], rels: CharacterRelationship[]): GraphLink[] =>
  rels.map((rel) => ({
    id: relationshipKey(rel),
    source: rel.source_id,
    target: resolveNodeId(rel.target, chars),
    label: rel.type,
  }))

/**
 * 图上的人 = 建档角色 + 关系里提到但没建档的名字。
 * "陆沉的姐姐是白砚"这句设定里白砚可以还没有条目，但那条线得画出来 ——
 * 存完看不见，等于骗用户说没存上。
 */
const buildNodes = (chars: Character[], links: GraphLink[]): GraphNodeDatum[] => {
  const nodes: GraphNodeDatum[] = chars.map((c) => ({
    id: c.id,
    name: c.name,
    unregistered: false,
  }))
  const seen = new Set(nodes.map((n) => n.id))
  links.forEach((link) => {
    if (!link.target.startsWith(GHOST_PREFIX) || seen.has(link.target)) return
    seen.add(link.target)
    nodes.push({
      id: link.target,
      name: link.target.slice(GHOST_PREFIX.length),
      unregistered: true,
    })
  })
  return nodes
}

export function CharacterRelationshipGraph({
  characters,
  currentCharacterId,
}: CharacterRelationshipGraphProps) {
  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])
  const [relationships, setRelationships] = useState<CharacterRelationship[]>([])
  const [loading, setLoading] = useState(true)
  const [showAddDialog, setShowAddDialog] = useState(false)
  const [showEditDialog, setShowEditDialog] = useState(false)
  const [editingRelationship, setEditingRelationship] = useState<CharacterRelationship | null>(null)
  const [defaultSourceId, setDefaultSourceId] = useState<string | undefined>(undefined)
  const [layoutType, setLayoutType] = useState<'circle' | 'grid' | 'force' | 'tree'>('circle')
  const [contextMenu, setContextMenu] = useState<{
    x: number
    y: number
    characterId: string
    characterName: string
  } | null>(null)
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null)
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null)
  const [showDownloadMenu, setShowDownloadMenu] = useState(false)
  const simulationRef = useRef<d3.Simulation<any, any> | null>(null)

  // 加载关系数据（后端只认"当前打开的作品"，所以这里不传 work_id）
  const loadRelationships = useCallback(async () => {
    try {
      setLoading(true)
      const items = await getCharacterRelationships()
      setRelationships(items)

      // 转换为 React Flow 格式
      convertToFlowData(characters, items)
    } catch (error) {
      console.error('加载角色关系失败:', error)
    } finally {
      setLoading(false)
    }
  }, [characters])

  useEffect(() => {
    if (characters.length > 0) {
      loadRelationships()
    } else {
      setLoading(false)
    }
  }, [characters.length, loadRelationships])

  // 布局类型变化时重新布局
  useEffect(() => {
    if (characters.length > 0) {
      convertToFlowData(characters, relationships)
    }
  }, [layoutType])

  // 悬停状态变化时更新节点和边样式
  useEffect(() => {
    if (characters.length > 0) {
      convertToFlowData(characters, relationships)
    }
  }, [hoveredNodeId, hoveredEdgeId])

  // 力导向布局算法（优化版 - 减少边交叉）
  const applyForceLayout = (graphNodes: GraphNodeDatum[], links: GraphLink[]): Node[] => {
    // 停止之前的模拟
    if (simulationRef.current) {
      simulationRef.current.stop()
    }

    // 创建初始节点 - 使用圆形初始布局减少交叉
    const simulationNodes = graphNodes.map((node, index) => {
      const angle = (index / graphNodes.length) * 2 * Math.PI
      const radius = 250
      return {
        id: node.id,
        name: node.name,
        x: 400 + radius * Math.cos(angle),
        y: 300 + radius * Math.sin(angle),
      }
    })

    // 创建链接
    const forceLinks = links.map((link) => ({
      source: link.source,
      target: link.target,
    }))

    // 计算每个节点的度数（连接数）
    const nodeDegree = new Map<string, number>()
    graphNodes.forEach((node) => nodeDegree.set(node.id, 0))
    links.forEach((link) => {
      nodeDegree.set(link.source, (nodeDegree.get(link.source) || 0) + 1)
      nodeDegree.set(link.target, (nodeDegree.get(link.target) || 0) + 1)
    })

    // 创建力导向模拟 - 优化参数减少交叉
    const simulation = d3
      .forceSimulation(simulationNodes)
      .force(
        'link',
        d3
          .forceLink(forceLinks)
          .id((d: any) => d.id)
          .distance((d: any) => {
            // 根据节点度数动态调整距离
            const sourceDegree = nodeDegree.get(d.source.id) || 1
            const targetDegree = nodeDegree.get(d.target.id) || 1
            return 180 + (sourceDegree + targetDegree) * 15 // 连接多的节点距离更远
          })
          .strength(0.3) // 降低链接强度，让节点更自由
      )
      .force(
        'charge',
        d3
          .forceManyBody()
          .strength((d: any) => {
            // 根据节点度数调整排斥力
            const degree = nodeDegree.get(d.id) || 1
            return -400 - degree * 50 // 连接多的节点排斥力更强
          })
          .distanceMax(500) // 限制排斥力作用范围
      )
      .force('center', d3.forceCenter(400, 300))
      .force(
        'collision',
        d3
          .forceCollide()
          .radius((d: any) => {
            // 根据节点度数调整碰撞半径
            const degree = nodeDegree.get(d.id) || 1
            return 70 + degree * 10 // 连接多的节点需要更大空间
          })
          .strength(0.9) // 强碰撞检测
      )
      // 添加 X/Y 方向的分离力，减少节点在同一直线上
      .force('x', d3.forceX(400).strength(0.05))
      .force('y', d3.forceY(300).strength(0.05))
      .alphaDecay(0.015) // 更慢的衰减，让布局更充分
      .velocityDecay(0.4) // 增加阻尼，减少震荡

    // 运行更多次迭代以获得更稳定的布局
    simulation.tick(500)

    simulationRef.current = simulation

    // 转换为 React Flow 节点
    return simulationNodes.map((node) => {
      const datum = graphNodes.find((c) => c.id === node.id)!
      return createNode(datum, node.x!, node.y!, links)
    })
  }

  // 清理模拟
  useEffect(() => {
    return () => {
      if (simulationRef.current) {
        simulationRef.current.stop()
      }
    }
  }, [])

  // 创建节点的辅助函数
  function createNode(node: GraphNodeDatum, x: number, y: number, links: GraphLink[]): Node {
    const isCurrentChar = node.id === currentCharacterId
    const isHovered = node.id === hoveredNodeId
    const isRelatedToHovered =
      hoveredNodeId &&
      links.some(
        (l) =>
          (l.source === hoveredNodeId && l.target === node.id) ||
          (l.target === hoveredNodeId && l.source === node.id)
      )

    return {
      id: node.id,
      type: 'default',
      position: { x, y },
      data: {
        // 没建档的那端标出来，用户才知道该不该给它补一条目
        label: node.unregistered ? `${node.name}\n（未建档）` : node.name,
      },
      // 不设置固定连接位置，让边从最近点连接
      sourcePosition: undefined,
      targetPosition: undefined,
      style: {
        // 节点样式是**真 DOM**（React Flow 把 style 挂成 inline style），所以这里写 `var(...)`：
        // 跟着换档自动走。当前角色用品牌实底 + 墨底反白，而不是"蓝底白字"那种 4.4:1 的写法。
        background: isCurrentChar
          ? 'var(--brand-500)'
          : isHovered
            ? 'var(--brand-400)'
            : 'var(--paper-card)',
        color: isCurrentChar || isHovered ? 'var(--on-brand)' : 'var(--ink-primary)',
        border: `2px ${node.unregistered ? 'dashed' : 'solid'} ${
          isCurrentChar
            ? 'var(--brand-500)'
            : isHovered
              ? 'var(--brand-400)'
              : isRelatedToHovered
                ? 'color-mix(in srgb, var(--brand-400) 45%, transparent)'
                : 'var(--line-2)'
        }`,
        borderRadius: '50%',
        width: 100,
        height: 100,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        whiteSpace: 'pre-line',
        textAlign: 'center',
        fontSize: '14px',
        fontWeight: 500,
        boxShadow: isHovered ? '0 4px 12px rgb(var(--brand-500-rgb) / 0.28)' : 'var(--shadow-1)',
        transition: 'all 0.2s ease',
        cursor: 'pointer',
        opacity: hoveredNodeId && !isHovered && !isRelatedToHovered ? 0.4 : 1,
      },
      // 隐藏默认的连接点（handles）
      className: 'no-handles',
    }
  }

  // 转换为 React Flow 数据格式
  const convertToFlowData = (chars: Character[], rels: CharacterRelationship[]) => {
    const links = buildLinks(chars, rels)
    const graphNodes = buildNodes(chars, links)
    const degreeOf = (id: string) => links.filter((l) => l.source === id || l.target === id).length

    let flowNodes: Node[] = []

    // 根据布局类型计算节点位置
    if (layoutType === 'circle') {
      // 圆形布局 - 优化排序减少交叉
      const radius = Math.max(200, graphNodes.length * 25) // 动态调整半径
      const centerX = 400
      const centerY = 300

      // 按连接数排序，连接多的节点分开放置
      const sortedNodes = [...graphNodes].sort((a, b) => degreeOf(b.id) - degreeOf(a.id))

      flowNodes = sortedNodes.map((node, index) => {
        const angle = (index / sortedNodes.length) * 2 * Math.PI
        const x = centerX + radius * Math.cos(angle)
        const y = centerY + radius * Math.sin(angle)

        return createNode(node, x, y, links)
      })
    } else if (layoutType === 'grid') {
      // 网格布局 - 增加间距减少交叉
      const cols = Math.ceil(Math.sqrt(graphNodes.length))
      const spacing = 180 // 增加间距
      const startX = 100
      const startY = 100

      // 按连接数排序，让连接多的节点在中心区域
      const sortedNodes = [...graphNodes].sort((a, b) => degreeOf(b.id) - degreeOf(a.id))

      flowNodes = sortedNodes.map((node, index) => {
        const row = Math.floor(index / cols)
        const col = index % cols
        const x = startX + col * spacing
        const y = startY + row * spacing

        return createNode(node, x, y, links)
      })
    } else if (layoutType === 'tree') {
      // 树形布局（以当前角色为根）：关系是有向的，只沿"本条目 → 对方"往下走
      const levels: GraphNodeDatum[][] = [[]]
      const visited = new Set<string>()

      // 找到根节点（当前角色或第一个角色）
      const root = graphNodes.find((n) => n.id === currentCharacterId) || graphNodes[0]
      if (root) {
        levels[0].push(root)
        visited.add(root.id)

        // BFS 构建层级
        let currentLevel = 0
        while (levels[currentLevel].length > 0) {
          const nextLevel: GraphNodeDatum[] = []
          levels[currentLevel].forEach((node) => {
            links.forEach((link) => {
              if (link.source === node.id && !visited.has(link.target)) {
                const target = graphNodes.find((n) => n.id === link.target)
                if (target) {
                  nextLevel.push(target)
                  visited.add(target.id)
                }
              }
            })
          })
          if (nextLevel.length > 0) {
            levels.push(nextLevel)
            currentLevel++
          } else {
            break
          }
        }

        // 添加未访问的节点到最后一层
        const unvisited = graphNodes.filter((n) => !visited.has(n.id))
        if (unvisited.length > 0) {
          levels.push(unvisited)
        }
      }

      // 计算节点位置
      const levelHeight = 150
      const startY = 100

      flowNodes = []
      levels.forEach((level, levelIndex) => {
        const levelWidth = level.length * 150
        const startX = (800 - levelWidth) / 2

        level.forEach((node, nodeIndex) => {
          const x = startX + nodeIndex * 150 + 75
          const y = startY + levelIndex * levelHeight
          flowNodes.push(createNode(node, x, y, links))
        })
      })
    } else {
      // force - 真正的力导向布局
      flowNodes = applyForceLayout(graphNodes, links)
    }

    // 创建边
    const flowEdges: Edge[] = links.map((link) => {
      const color = relationColor(link.label)
      const isHovered = link.id === hoveredEdgeId
      const isRelatedToHoveredNode =
        hoveredNodeId && (link.source === hoveredNodeId || link.target === hoveredNodeId)

      return {
        id: link.id,
        source: link.source,
        target: link.target,
        label: link.label,
        type: 'default', // 使用 default 类型（贝塞尔曲线），从最近点连接
        animated: isHovered,
        // 不指定 sourceHandle 和 targetHandle，让边自动连接到最近点
        sourceHandle: undefined,
        targetHandle: undefined,
        // 关系是有向的：从"拥有这条设定的角色"指向"对方"
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color,
          width: isHovered ? 25 : 20,
          height: isHovered ? 25 : 20,
        },
        style: {
          stroke: color,
          strokeWidth: isHovered ? 3 : 2,
          opacity: hoveredNodeId && !isRelatedToHoveredNode ? 0.2 : 1,
          transition: 'all 0.2s ease',
        },
        labelStyle: {
          fill: color,
          fontSize: isHovered ? 13 : 12,
          fontWeight: 600,
        },
        labelBgStyle: {
          fill: tokenColor('--paper-card'),
          fillOpacity: 0.9,
          rx: 4,
          ry: 4,
        },
      }
    })

    setNodes(flowNodes)
    setEdges(flowEdges)
  }

  // 下载为 SVG
  const downloadAsSVG = useCallback(() => {
    const svg = document.querySelector('.react-flow__viewport') as SVGElement
    if (!svg) return

    // 获取所有节点的边界
    const nodesBounds = getNodesBounds(nodes)

    // 克隆 SVG
    const svgClone = svg.cloneNode(true) as SVGElement

    // 设置 SVG 属性
    const width = nodesBounds.width + 200
    const height = nodesBounds.height + 200
    svgClone.setAttribute('width', width.toString())
    svgClone.setAttribute('height', height.toString())
    svgClone.setAttribute(
      'viewBox',
      `${nodesBounds.x - 100} ${nodesBounds.y - 100} ${width} ${height}`
    )
    svgClone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')

    // 添加白色背景
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    rect.setAttribute('width', '100%')
    rect.setAttribute('height', '100%')
    rect.setAttribute('fill', 'white')
    svgClone.insertBefore(rect, svgClone.firstChild)

    // 转换为 Blob
    const svgData = new XMLSerializer().serializeToString(svgClone)
    const blob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(blob)

    // 下载
    const link = document.createElement('a')
    link.href = url
    link.download = `角色关系网-${new Date().toISOString().slice(0, 10)}.svg`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)

    setShowDownloadMenu(false)
  }, [nodes])

  // 下载为 PNG
  const downloadAsPNG = useCallback(async () => {
    try {
      // 获取 React Flow 容器
      const flowElement = document.querySelector('.react-flow') as HTMLElement
      if (!flowElement) {
        console.error('找不到 React Flow 元素')
        toast.error('无法找到关系图元素')
        return
      }

      // 动态导入 html2canvas
      const html2canvas = (await import('html2canvas')).default

      // 获取所有节点的边界（React Flow 内部坐标）
      const nodesBounds = getNodesBounds(nodes)
      const padding = 100

      // 获取 React Flow 的 viewport 元素（包含变换）
      const viewport = flowElement.querySelector('.react-flow__viewport') as HTMLElement
      if (!viewport) {
        console.error('找不到 viewport 元素')
        toast.error('无法找到关系图视口')
        return
      }

      // 获取当前的变换矩阵
      const transform = viewport.style.transform
      const match = transform.match(/translate\(([-\d.]+)px,\s*([-\d.]+)px\)\s*scale\(([-\d.]+)\)/)

      let translateX = 0
      let translateY = 0
      let scale = 1

      if (match) {
        translateX = parseFloat(match[1])
        translateY = parseFloat(match[2])
        scale = parseFloat(match[3])
      }

      // 计算实际的屏幕坐标
      const screenX = nodesBounds.x * scale + translateX
      const screenY = nodesBounds.y * scale + translateY
      const screenWidth = nodesBounds.width * scale
      const screenHeight = nodesBounds.height * scale

      // 截取整个 React Flow 容器（导出的底色用当前那一档纸，不是写死的白：
      // 图是在纸上画的，导出成白底就跟屏幕上不一致）
      const fullCanvas = await html2canvas(flowElement, {
        backgroundColor: tokenColor('--paper-card'),
        scale: 2, // 2x 分辨率
        logging: false,
        useCORS: true,
        allowTaint: true,
      })

      // 创建新的 canvas 用于裁剪
      const croppedCanvas = document.createElement('canvas')
      const ctx = croppedCanvas.getContext('2d')
      if (!ctx) {
        console.error('无法获取 canvas context')
        toast.error('Canvas 创建失败')
        return
      }

      // 设置裁剪后的尺寸（包含 padding）
      const finalWidth = (screenWidth + padding * 2 * scale) * 2 // 2x scale
      const finalHeight = (screenHeight + padding * 2 * scale) * 2
      croppedCanvas.width = finalWidth
      croppedCanvas.height = finalHeight

      // 铺一层当前那一档纸（与上面 html2canvas 的底色同一个来源，两块不能一个白一个米）
      ctx.fillStyle = tokenColor('--paper-card')
      ctx.fillRect(0, 0, finalWidth, finalHeight)

      // 裁剪并绘制到新 canvas
      ctx.drawImage(
        fullCanvas,
        (screenX - padding * scale) * 2, // 源 x
        (screenY - padding * scale) * 2, // 源 y
        finalWidth, // 源宽度
        finalHeight, // 源高度
        0, // 目标 x
        0, // 目标 y
        finalWidth, // 目标宽度
        finalHeight // 目标高度
      )

      // 转换为 PNG 并下载
      croppedCanvas.toBlob((blob: Blob | null) => {
        if (!blob) {
          console.error('无法生成 PNG blob')
          toast.error('PNG 生成失败')
          return
        }
        const pngUrl = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = pngUrl
        link.download = `角色关系网-${new Date().toISOString().slice(0, 10)}.png`
        document.body.appendChild(link)
        link.click()
        document.body.removeChild(link)
        URL.revokeObjectURL(pngUrl)
        console.log('PNG 下载成功')
      }, 'image/png')

      setShowDownloadMenu(false)
    } catch (error) {
      console.error('PNG 下载失败:', error)
      toast.error('PNG 下载失败: ' + (error as Error).message)
    }
  }, [nodes])

  // 点击边 - 打开编辑对话框
  const handleEdgeClick = useCallback(
    (_event: React.MouseEvent, edge: Edge) => {
      const relationship = relationships.find((r) => relationshipKey(r) === edge.id)
      if (relationship) {
        setEditingRelationship(relationship)
        setShowEditDialog(true)
      }
    },
    [relationships]
  )

  // 右键点击节点
  const handleNodeContextMenu = useCallback(
    (event: React.MouseEvent, node: Node) => {
      event.preventDefault()
      const character = characters.find((c) => c.id === node.id)
      if (character) {
        setContextMenu({
          x: event.clientX,
          y: event.clientY,
          characterId: character.id,
          characterName: character.name,
        })
      }
    },
    [characters]
  )

  // 关闭右键菜单
  const handleCloseContextMenu = useCallback(() => {
    setContextMenu(null)
  }, [])

  // 从右键菜单添加关系
  const handleAddRelationshipFromContext = useCallback(() => {
    if (contextMenu) {
      setDefaultSourceId(contextMenu.characterId)
    }
    setShowAddDialog(true)
    setContextMenu(null)
  }, [contextMenu])

  // 节点悬停事件
  const handleNodeMouseEnter: NodeMouseHandler = useCallback((_event, node) => {
    setHoveredNodeId(node.id)
  }, [])

  const handleNodeMouseLeave: NodeMouseHandler = useCallback(() => {
    setHoveredNodeId(null)
  }, [])

  // 边悬停事件
  const handleEdgeMouseEnter = useCallback((_event: React.MouseEvent, edge: Edge) => {
    setHoveredEdgeId(edge.id)
  }, [])

  const handleEdgeMouseLeave = useCallback(() => {
    setHoveredEdgeId(null)
  }, [])

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-full">
        <div className="text-[13px] text-ink-secondary mb-4">加载中...</div>
      </div>
    )
  }

  if (characters.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full">
        <div className="text-[13px] text-ink-secondary mb-4">还没有创建角色</div>
        <p className="text-xs text-ink-tertiary">请先在角色面板创建角色</p>
      </div>
    )
  }

  return (
    <div
      className="relative w-full h-full"
      onClick={(e) => {
        handleCloseContextMenu()
        // 点击外部关闭下载菜单
        if (showDownloadMenu && !(e.target as HTMLElement).closest('.download-menu-container')) {
          setShowDownloadMenu(false)
        }
      }}
    >
      {/* 隐藏默认连接点的样式 */}
      <style>{`
        .no-handles .react-flow__handle {
          opacity: 0 !important;
          pointer-events: none !important;
        }
      `}</style>
      {/* 工具栏 */}
      <div className="absolute top-4 left-4 z-10 flex gap-2">
        <Button
          size="sm"
          onClick={() => setShowAddDialog(true)}
          className="bg-surface-1 shadow-md hover:bg-surface-2"
        >
          <Plus className="mr-1 h-4 w-4" />
          添加关系
        </Button>

        {/* 布局选择 */}
        <select
          value={layoutType}
          onChange={(e) => setLayoutType(e.target.value as any)}
          className="rounded-md border border-line-1 bg-surface-1 px-3 py-1 text-[13px] text-ink-primary shadow-md focus:outline-none focus:ring-2 focus:ring-brand/40"
          title="选择布局方式以优化关系展示"
        >
          <option value="circle">圆形布局（推荐）</option>
          <option value="grid">网格布局</option>
          <option value="tree">树形布局</option>
          <option value="force">力导向布局（智能避免交叉）</option>
        </select>

        {/* 下载按钮和菜单 */}
        <div className="relative download-menu-container">
          <Button
            size="sm"
            variant="outline"
            onClick={() => setShowDownloadMenu(!showDownloadMenu)}
            className="bg-surface-1 shadow-md"
          >
            <Download className="mr-1 h-4 w-4" />
            下载
          </Button>

          {showDownloadMenu && (
            <div className="absolute top-full left-0 z-50 mt-1 min-w-[120px] rounded-lg border border-line-1 bg-surface-1 py-1 shadow-apple">
              <button
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-ink-primary transition-colors hover:bg-surface-2"
                onClick={downloadAsSVG}
              >
                <Download className="h-4 w-4" />
                下载 SVG
              </button>
              <button
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-ink-primary transition-colors hover:bg-surface-2"
                onClick={downloadAsPNG}
              >
                <Download className="h-4 w-4" />
                下载 PNG
              </button>
            </div>
          )}
        </div>
      </div>

      {/* 图例 */}
      <div className="absolute top-4 right-4 z-10 max-w-xs rounded-lg border border-line-1 bg-surface-1 p-3 shadow-apple">
        <div className="mb-2 text-xs font-semibold text-ink-primary">关系用词染色</div>
        <div className="space-y-1 mb-3">
          {[...RELATION_PALETTES, { label: '其他', tone: DEFAULT_RELATION_TONE }].map((palette) => (
            <div key={palette.label} className="flex items-center gap-2">
              <div
                className="w-3 h-3 rounded-full"
                style={{ backgroundColor: `var(${palette.tone})` }}
              />
              <span className="text-xs">{palette.label}</span>
            </div>
          ))}
        </div>
        <div className="text-xs text-ink-secondary border-t pt-2">
          <div className="mb-1 flex items-center gap-1">
            <Lightbulb className="h-3.5 w-3.5" />
            <span className="font-medium">怎么看这张图：</span>
          </div>
          <ul className="space-y-1 ml-4 text-[10px]">
            <li>• 箭头从"写了这条设定的角色"指向"对方"</li>
            <li>• 虚线节点 = 对方还没建角色条目</li>
            <li>• 点击连线改关系，右键节点加关系</li>
            <li>• 拖拽节点可手动调整位置</li>
          </ul>
        </div>
      </div>

      {/* React Flow 画布 */}
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onEdgeClick={handleEdgeClick}
        onEdgeMouseEnter={handleEdgeMouseEnter}
        onEdgeMouseLeave={handleEdgeMouseLeave}
        onNodeContextMenu={handleNodeContextMenu}
        onNodeMouseEnter={handleNodeMouseEnter}
        onNodeMouseLeave={handleNodeMouseLeave}
        nodesDraggable={true}
        nodesConnectable={false}
        elementsSelectable={true}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        minZoom={0.5}
        maxZoom={2}
        connectionRadius={50}
        connectionMode={ConnectionMode.Loose}
        defaultEdgeOptions={{
          type: 'default',
        }}
        attributionPosition="bottom-left"
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={12}
          size={1}
          color={tokenColor('--ink-tertiary')}
          style={{ opacity: 0.35 }}
        />
        <Controls />
      </ReactFlow>

      {/* 右键菜单 */}
      {contextMenu && (
        <div
          className="fixed bg-paper-card shadow-lg rounded-lg border border-line-1 py-1 z-50"
          style={{
            left: `${contextMenu.x}px`,
            top: `${contextMenu.y}px`,
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="px-3 py-2 text-xs text-ink-secondary border-b border-line-1">
            {contextMenu.characterName}
          </div>
          <button
            className="w-full px-3 py-2 text-sm text-left hover:bg-surface-2 flex items-center gap-2"
            onClick={handleAddRelationshipFromContext}
          >
            <Plus className="w-4 h-4" />
            添加关系
          </button>
        </div>
      )}

      {/* 添加关系对话框 */}
      {showAddDialog && (
        <AddRelationshipDialog
          characters={characters}
          defaultSourceCharacterId={defaultSourceId}
          onClose={() => {
            setShowAddDialog(false)
            setDefaultSourceId(undefined)
          }}
          onSuccess={() => {
            setShowAddDialog(false)
            setDefaultSourceId(undefined)
            loadRelationships()
          }}
        />
      )}

      {/* 编辑关系对话框 */}
      {showEditDialog && editingRelationship && (
        <EditRelationshipDialog
          relationship={editingRelationship}
          onClose={() => {
            setShowEditDialog(false)
            setEditingRelationship(null)
          }}
          onSuccess={() => {
            setShowEditDialog(false)
            setEditingRelationship(null)
            loadRelationships()
          }}
        />
      )}
    </div>
  )
}
