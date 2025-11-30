import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
/**
 * 角色关系网可视化组件
 * 使用 React Flow 展示角色之间的关系
 */
import { useState, useEffect, useCallback, useRef } from 'react';
import ReactFlow, { Controls, Background, useNodesState, useEdgesState, MarkerType, BackgroundVariant, ConnectionMode, getNodesBounds } from 'reactflow';
import 'reactflow/dist/style.css';
import * as d3 from 'd3';
import { Plus, Download } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { getCharacterRelationships } from '@/api/character-relationship.api';
import { AddRelationshipDialog } from './AddRelationshipDialog';
import { EditRelationshipDialog } from './EditRelationshipDialog';
// 关系类型颜色映射
const RELATIONSHIP_COLORS = {
    family: '#10b981', // 绿色 - 家人
    friend: '#3b82f6', // 蓝色 - 朋友
    enemy: '#ef4444', // 红色 - 敌人
    mentor: '#f59e0b', // 橙色 - 师徒
    lover: '#ec4899', // 粉色 - 爱情
    other: '#6b7280' // 灰色 - 其他
};
export function CharacterRelationshipGraph({ workId, characters, currentCharacterId }) {
    const [nodes, setNodes, onNodesChange] = useNodesState([]);
    const [edges, setEdges, onEdgesChange] = useEdgesState([]);
    const [relationships, setRelationships] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showAddDialog, setShowAddDialog] = useState(false);
    const [showEditDialog, setShowEditDialog] = useState(false);
    const [editingRelationship, setEditingRelationship] = useState(null);
    const [defaultSourceId, setDefaultSourceId] = useState(undefined);
    const [layoutType, setLayoutType] = useState('circle');
    const [contextMenu, setContextMenu] = useState(null);
    const [hoveredNodeId, setHoveredNodeId] = useState(null);
    const [hoveredEdgeId, setHoveredEdgeId] = useState(null);
    const [showDownloadMenu, setShowDownloadMenu] = useState(false);
    const simulationRef = useRef(null);
    // 加载关系数据
    const loadRelationships = useCallback(async () => {
        try {
            setLoading(true);
            const result = await getCharacterRelationships(workId);
            setRelationships(result.items || []);
            // 转换为 React Flow 格式
            convertToFlowData(characters, result.items || []);
        }
        catch (error) {
            console.error('加载角色关系失败:', error);
        }
        finally {
            setLoading(false);
        }
    }, [workId, characters]);
    useEffect(() => {
        if (workId && characters.length > 0) {
            loadRelationships();
        }
    }, [workId, characters.length, loadRelationships]);
    // 布局类型变化时重新布局
    useEffect(() => {
        if (characters.length > 0 && relationships.length >= 0) {
            convertToFlowData(characters, relationships);
        }
    }, [layoutType]);
    // 悬停状态变化时更新节点和边样式
    useEffect(() => {
        if (characters.length > 0 && relationships.length >= 0) {
            convertToFlowData(characters, relationships);
        }
    }, [hoveredNodeId, hoveredEdgeId]);
    // 力导向布局算法（优化版 - 减少边交叉）
    const applyForceLayout = (chars, rels) => {
        // 停止之前的模拟
        if (simulationRef.current) {
            simulationRef.current.stop();
        }
        // 创建初始节点 - 使用圆形初始布局减少交叉
        const simulationNodes = chars.map((char, index) => {
            const angle = (index / chars.length) * 2 * Math.PI;
            const radius = 250;
            return {
                id: char.id,
                name: char.name,
                x: 400 + radius * Math.cos(angle),
                y: 300 + radius * Math.sin(angle)
            };
        });
        // 创建链接
        const links = rels.map(rel => ({
            source: rel.source_character_id,
            target: rel.target_character_id,
            strength: rel.strength / 10 // 归一化强度
        }));
        // 计算每个节点的度数（连接数）
        const nodeDegree = new Map();
        chars.forEach(char => nodeDegree.set(char.id, 0));
        rels.forEach(rel => {
            nodeDegree.set(rel.source_character_id, (nodeDegree.get(rel.source_character_id) || 0) + 1);
            nodeDegree.set(rel.target_character_id, (nodeDegree.get(rel.target_character_id) || 0) + 1);
        });
        // 创建力导向模拟 - 优化参数减少交叉
        const simulation = d3.forceSimulation(simulationNodes)
            .force('link', d3.forceLink(links)
            .id((d) => d.id)
            .distance((d) => {
            // 根据节点度数动态调整距离
            const sourceDegree = nodeDegree.get(d.source.id) || 1;
            const targetDegree = nodeDegree.get(d.target.id) || 1;
            return 180 + (sourceDegree + targetDegree) * 15; // 连接多的节点距离更远
        })
            .strength(0.3) // 降低链接强度，让节点更自由
        )
            .force('charge', d3.forceManyBody()
            .strength((d) => {
            // 根据节点度数调整排斥力
            const degree = nodeDegree.get(d.id) || 1;
            return -400 - degree * 50; // 连接多的节点排斥力更强
        })
            .distanceMax(500) // 限制排斥力作用范围
        )
            .force('center', d3.forceCenter(400, 300))
            .force('collision', d3.forceCollide()
            .radius((d) => {
            // 根据节点度数调整碰撞半径
            const degree = nodeDegree.get(d.id) || 1;
            return 70 + degree * 10; // 连接多的节点需要更大空间
        })
            .strength(0.9) // 强碰撞检测
        )
            // 添加 X/Y 方向的分离力，减少节点在同一直线上
            .force('x', d3.forceX(400).strength(0.05))
            .force('y', d3.forceY(300).strength(0.05))
            .alphaDecay(0.015) // 更慢的衰减，让布局更充分
            .velocityDecay(0.4); // 增加阻尼，减少震荡
        // 运行更多次迭代以获得更稳定的布局
        simulation.tick(500);
        simulationRef.current = simulation;
        // 转换为 React Flow 节点
        return simulationNodes.map(node => {
            const char = chars.find(c => c.id === node.id);
            return createNode(char, node.x, node.y);
        });
        function createNode(char, x, y) {
            const isCurrentChar = char.id === currentCharacterId;
            const isHovered = char.id === hoveredNodeId;
            const isRelatedToHovered = hoveredNodeId && rels.some(r => (r.source_character_id === hoveredNodeId && r.target_character_id === char.id) ||
                (r.target_character_id === hoveredNodeId && r.source_character_id === char.id));
            return {
                id: char.id,
                type: 'default',
                position: { x, y },
                data: {
                    label: char.name
                },
                // 不设置固定连接位置，让边从最近点连接
                sourcePosition: undefined,
                targetPosition: undefined,
                style: {
                    background: isCurrentChar ? '#3b82f6' : isHovered ? '#60a5fa' : '#fff',
                    color: isCurrentChar || isHovered ? '#fff' : '#000',
                    border: `2px solid ${isCurrentChar ? '#3b82f6' : isHovered ? '#60a5fa' : isRelatedToHovered ? '#93c5fd' : '#e5e7eb'}`,
                    borderRadius: '50%',
                    width: 100,
                    height: 100,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: '14px',
                    fontWeight: 500,
                    boxShadow: isHovered ? '0 4px 12px rgba(59, 130, 246, 0.3)' : '0 2px 8px rgba(0,0,0,0.1)',
                    transition: 'all 0.2s ease',
                    cursor: 'pointer',
                    opacity: hoveredNodeId && !isHovered && !isRelatedToHovered ? 0.4 : 1
                },
                // 隐藏默认的连接点（handles）
                className: 'no-handles'
            };
        }
    };
    // 清理模拟
    useEffect(() => {
        return () => {
            if (simulationRef.current) {
                simulationRef.current.stop();
            }
        };
    }, []);
    // 注：React Flow 的 smoothstep 类型会自动从节点边缘的最近点连接
    // 不再需要手动计算偏移量，保留此函数以备将来需要自定义边时使用
    // const calculateEdgeOffset = (currentRel: CharacterRelationship, allRels: CharacterRelationship[]): number => {
    //   ...
    // }
    // 转换为 React Flow 数据格式
    const convertToFlowData = (chars, rels) => {
        let flowNodes = [];
        // 根据布局类型计算节点位置
        if (layoutType === 'circle') {
            // 圆形布局 - 优化排序减少交叉
            const radius = Math.max(200, chars.length * 25); // 动态调整半径
            const centerX = 400;
            const centerY = 300;
            // 按连接数排序，连接多的节点分开放置
            const sortedChars = [...chars].sort((a, b) => {
                const degreeA = rels.filter(r => r.source_character_id === a.id || r.target_character_id === a.id).length;
                const degreeB = rels.filter(r => r.source_character_id === b.id || r.target_character_id === b.id).length;
                return degreeB - degreeA; // 降序排列
            });
            flowNodes = sortedChars.map((char, index) => {
                const angle = (index / sortedChars.length) * 2 * Math.PI;
                const x = centerX + radius * Math.cos(angle);
                const y = centerY + radius * Math.sin(angle);
                return createNode(char, x, y);
            });
        }
        else if (layoutType === 'grid') {
            // 网格布局 - 增加间距减少交叉
            const cols = Math.ceil(Math.sqrt(chars.length));
            const spacing = 180; // 增加间距
            const startX = 100;
            const startY = 100;
            // 按连接数排序，让连接多的节点在中心区域
            const sortedChars = [...chars].sort((a, b) => {
                const degreeA = rels.filter(r => r.source_character_id === a.id || r.target_character_id === a.id).length;
                const degreeB = rels.filter(r => r.source_character_id === b.id || r.target_character_id === b.id).length;
                return degreeB - degreeA;
            });
            flowNodes = sortedChars.map((char, index) => {
                const row = Math.floor(index / cols);
                const col = index % cols;
                const x = startX + col * spacing;
                const y = startY + row * spacing;
                return createNode(char, x, y);
            });
        }
        else if (layoutType === 'tree') {
            // 树形布局（以当前角色为根）
            const levels = [[]];
            const visited = new Set();
            // 找到根节点（当前角色或第一个角色）
            const rootChar = chars.find(c => c.id === currentCharacterId) || chars[0];
            if (rootChar) {
                levels[0].push(rootChar);
                visited.add(rootChar.id);
                // BFS 构建层级
                let currentLevel = 0;
                while (levels[currentLevel].length > 0) {
                    const nextLevel = [];
                    levels[currentLevel].forEach(char => {
                        rels.forEach(rel => {
                            if (rel.source_character_id === char.id && !visited.has(rel.target_character_id)) {
                                const targetChar = chars.find(c => c.id === rel.target_character_id);
                                if (targetChar) {
                                    nextLevel.push(targetChar);
                                    visited.add(targetChar.id);
                                }
                            }
                        });
                    });
                    if (nextLevel.length > 0) {
                        levels.push(nextLevel);
                        currentLevel++;
                    }
                    else {
                        break;
                    }
                }
                // 添加未访问的节点到最后一层
                const unvisited = chars.filter(c => !visited.has(c.id));
                if (unvisited.length > 0) {
                    levels.push(unvisited);
                }
            }
            // 计算节点位置
            const levelHeight = 150;
            const startY = 100;
            flowNodes = [];
            levels.forEach((level, levelIndex) => {
                const levelWidth = level.length * 150;
                const startX = (800 - levelWidth) / 2;
                level.forEach((char, charIndex) => {
                    const x = startX + charIndex * 150 + 75;
                    const y = startY + levelIndex * levelHeight;
                    flowNodes.push(createNode(char, x, y));
                });
            });
        }
        else {
            // force - 真正的力导向布局
            flowNodes = applyForceLayout(chars, rels);
        }
        // 创建节点的辅助函数
        function createNode(char, x, y) {
            const isCurrentChar = char.id === currentCharacterId;
            const isHovered = char.id === hoveredNodeId;
            const isRelatedToHovered = hoveredNodeId && rels.some(r => (r.source_character_id === hoveredNodeId && r.target_character_id === char.id) ||
                (r.target_character_id === hoveredNodeId && r.source_character_id === char.id));
            return {
                id: char.id,
                type: 'default',
                position: { x, y },
                data: {
                    label: char.name
                },
                // 不设置固定连接位置，让边从最近点连接
                sourcePosition: undefined,
                targetPosition: undefined,
                style: {
                    background: isCurrentChar ? '#3b82f6' : isHovered ? '#60a5fa' : '#fff',
                    color: isCurrentChar || isHovered ? '#fff' : '#000',
                    border: `2px solid ${isCurrentChar ? '#3b82f6' : isHovered ? '#60a5fa' : isRelatedToHovered ? '#93c5fd' : '#e5e7eb'}`,
                    borderRadius: '50%',
                    width: 100,
                    height: 100,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: '14px',
                    fontWeight: 500,
                    boxShadow: isHovered ? '0 4px 12px rgba(59, 130, 246, 0.3)' : '0 2px 8px rgba(0,0,0,0.1)',
                    transition: 'all 0.2s ease',
                    cursor: 'pointer',
                    opacity: hoveredNodeId && !isHovered && !isRelatedToHovered ? 0.4 : 1
                },
                // 隐藏默认的连接点（handles）
                className: 'no-handles'
            };
        }
        // 创建边
        const flowEdges = rels.map(rel => {
            const color = RELATIONSHIP_COLORS[rel.relationship_type] || '#6b7280';
            const isHovered = rel.id === hoveredEdgeId;
            const isRelatedToHoveredNode = hoveredNodeId && (rel.source_character_id === hoveredNodeId || rel.target_character_id === hoveredNodeId);
            return {
                id: rel.id,
                source: rel.source_character_id,
                target: rel.target_character_id,
                label: rel.relationship_label,
                type: 'default', // 使用 default 类型（贝塞尔曲线），从最近点连接
                animated: rel.strength > 7 || isHovered,
                // 不指定 sourceHandle 和 targetHandle，让边自动连接到最近点
                sourceHandle: undefined,
                targetHandle: undefined,
                markerEnd: rel.is_bidirectional ? undefined : {
                    type: MarkerType.ArrowClosed,
                    color,
                    width: isHovered ? 25 : 20,
                    height: isHovered ? 25 : 20
                },
                style: {
                    stroke: color,
                    strokeWidth: isHovered ? Math.max(3, rel.strength / 2) : Math.max(2, rel.strength / 3),
                    strokeDasharray: rel.strength < 5 ? '5,5' : undefined,
                    opacity: hoveredNodeId && !isRelatedToHoveredNode ? 0.2 : 1,
                    transition: 'all 0.2s ease'
                },
                labelStyle: {
                    fill: color,
                    fontSize: isHovered ? 13 : 12,
                    fontWeight: 600
                },
                labelBgStyle: {
                    fill: '#fff',
                    fillOpacity: 0.9,
                    rx: 4,
                    ry: 4
                }
            };
        });
        setNodes(flowNodes);
        setEdges(flowEdges);
    };
    // 下载为 SVG
    const downloadAsSVG = useCallback(() => {
        const svg = document.querySelector('.react-flow__viewport');
        if (!svg)
            return;
        // 获取所有节点的边界
        const nodesBounds = getNodesBounds(nodes);
        // 克隆 SVG
        const svgClone = svg.cloneNode(true);
        // 设置 SVG 属性
        const width = nodesBounds.width + 200;
        const height = nodesBounds.height + 200;
        svgClone.setAttribute('width', width.toString());
        svgClone.setAttribute('height', height.toString());
        svgClone.setAttribute('viewBox', `${nodesBounds.x - 100} ${nodesBounds.y - 100} ${width} ${height}`);
        svgClone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
        // 添加白色背景
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('width', '100%');
        rect.setAttribute('height', '100%');
        rect.setAttribute('fill', 'white');
        svgClone.insertBefore(rect, svgClone.firstChild);
        // 转换为 Blob
        const svgData = new XMLSerializer().serializeToString(svgClone);
        const blob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        // 下载
        const link = document.createElement('a');
        link.href = url;
        link.download = `角色关系网-${new Date().toISOString().slice(0, 10)}.svg`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        setShowDownloadMenu(false);
    }, [nodes]);
    // 下载为 PNG
    const downloadAsPNG = useCallback(async () => {
        try {
            // 获取 React Flow 容器
            const flowElement = document.querySelector('.react-flow');
            if (!flowElement) {
                console.error('找不到 React Flow 元素');
                alert('无法找到关系图元素');
                return;
            }
            // 动态导入 html2canvas
            const html2canvas = (await import('html2canvas')).default;
            // 获取所有节点的边界（React Flow 内部坐标）
            const nodesBounds = getNodesBounds(nodes);
            const padding = 100;
            // 获取 React Flow 的 viewport 元素（包含变换）
            const viewport = flowElement.querySelector('.react-flow__viewport');
            if (!viewport) {
                console.error('找不到 viewport 元素');
                alert('无法找到关系图视口');
                return;
            }
            // 获取当前的变换矩阵
            const transform = viewport.style.transform;
            const match = transform.match(/translate\(([-\d.]+)px,\s*([-\d.]+)px\)\s*scale\(([-\d.]+)\)/);
            let translateX = 0;
            let translateY = 0;
            let scale = 1;
            if (match) {
                translateX = parseFloat(match[1]);
                translateY = parseFloat(match[2]);
                scale = parseFloat(match[3]);
            }
            // 计算实际的屏幕坐标
            const screenX = nodesBounds.x * scale + translateX;
            const screenY = nodesBounds.y * scale + translateY;
            const screenWidth = nodesBounds.width * scale;
            const screenHeight = nodesBounds.height * scale;
            // 截取整个 React Flow 容器
            const fullCanvas = await html2canvas(flowElement, {
                backgroundColor: '#ffffff',
                scale: 2, // 2x 分辨率
                logging: false,
                useCORS: true,
                allowTaint: true
            });
            // 创建新的 canvas 用于裁剪
            const croppedCanvas = document.createElement('canvas');
            const ctx = croppedCanvas.getContext('2d');
            if (!ctx) {
                console.error('无法获取 canvas context');
                alert('Canvas 创建失败');
                return;
            }
            // 设置裁剪后的尺寸（包含 padding）
            const finalWidth = (screenWidth + padding * 2 * scale) * 2; // 2x scale
            const finalHeight = (screenHeight + padding * 2 * scale) * 2;
            croppedCanvas.width = finalWidth;
            croppedCanvas.height = finalHeight;
            // 填充白色背景
            ctx.fillStyle = '#ffffff';
            ctx.fillRect(0, 0, finalWidth, finalHeight);
            // 裁剪并绘制到新 canvas
            ctx.drawImage(fullCanvas, (screenX - padding * scale) * 2, // 源 x
            (screenY - padding * scale) * 2, // 源 y
            finalWidth, // 源宽度
            finalHeight, // 源高度
            0, // 目标 x
            0, // 目标 y
            finalWidth, // 目标宽度
            finalHeight // 目标高度
            );
            // 转换为 PNG 并下载
            croppedCanvas.toBlob((blob) => {
                if (!blob) {
                    console.error('无法生成 PNG blob');
                    alert('PNG 生成失败');
                    return;
                }
                const pngUrl = URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = pngUrl;
                link.download = `角色关系网-${new Date().toISOString().slice(0, 10)}.png`;
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                URL.revokeObjectURL(pngUrl);
                console.log('PNG 下载成功');
            }, 'image/png');
            setShowDownloadMenu(false);
        }
        catch (error) {
            console.error('PNG 下载失败:', error);
            alert('PNG 下载失败: ' + error.message);
        }
    }, [nodes]);
    // 点击边 - 打开编辑对话框
    const handleEdgeClick = useCallback((_event, edge) => {
        const relationship = relationships.find(r => r.id === edge.id);
        if (relationship) {
            setEditingRelationship(relationship);
            setShowEditDialog(true);
        }
    }, [relationships]);
    // 右键点击节点
    const handleNodeContextMenu = useCallback((event, node) => {
        event.preventDefault();
        const character = characters.find(c => c.id === node.id);
        if (character) {
            setContextMenu({
                x: event.clientX,
                y: event.clientY,
                characterId: character.id,
                characterName: character.name
            });
        }
    }, [characters]);
    // 关闭右键菜单
    const handleCloseContextMenu = useCallback(() => {
        setContextMenu(null);
    }, []);
    // 从右键菜单添加关系
    const handleAddRelationshipFromContext = useCallback(() => {
        if (contextMenu) {
            setDefaultSourceId(contextMenu.characterId);
        }
        setShowAddDialog(true);
        setContextMenu(null);
    }, [contextMenu]);
    // 节点悬停事件
    const handleNodeMouseEnter = useCallback((_event, node) => {
        setHoveredNodeId(node.id);
    }, []);
    const handleNodeMouseLeave = useCallback(() => {
        setHoveredNodeId(null);
    }, []);
    // 边悬停事件
    const handleEdgeMouseEnter = useCallback((_event, edge) => {
        setHoveredEdgeId(edge.id);
    }, []);
    const handleEdgeMouseLeave = useCallback(() => {
        setHoveredEdgeId(null);
    }, []);
    if (loading) {
        return (_jsx("div", { className: "flex flex-col items-center justify-center h-full", children: _jsx("div", { className: "text-sm text-gray-500 mb-4", children: "\u52A0\u8F7D\u4E2D..." }) }));
    }
    if (characters.length === 0) {
        return (_jsxs("div", { className: "flex flex-col items-center justify-center h-full", children: [_jsx("div", { className: "text-sm text-gray-500 mb-4", children: "\u8FD8\u6CA1\u6709\u521B\u5EFA\u89D2\u8272" }), _jsx("p", { className: "text-xs text-gray-400", children: "\u8BF7\u5148\u5728\u89D2\u8272\u9762\u677F\u521B\u5EFA\u89D2\u8272" })] }));
    }
    return (_jsxs("div", { className: "relative w-full h-full", onClick: (e) => {
            handleCloseContextMenu();
            // 点击外部关闭下载菜单
            if (showDownloadMenu && !e.target.closest('.download-menu-container')) {
                setShowDownloadMenu(false);
            }
        }, children: [_jsx("style", { children: `
        .no-handles .react-flow__handle {
          opacity: 0 !important;
          pointer-events: none !important;
        }
      ` }), _jsxs("div", { className: "absolute top-4 left-4 z-10 flex gap-2", children: [_jsxs(Button, { size: "sm", onClick: () => setShowAddDialog(true), className: "bg-white shadow-md hover:bg-gray-50", children: [_jsx(Plus, { className: "w-4 h-4 mr-1" }), "\u6DFB\u52A0\u5173\u7CFB"] }), _jsxs("select", { value: layoutType, onChange: (e) => setLayoutType(e.target.value), className: "px-3 py-1 text-sm border border-gray-300 rounded-md bg-white shadow-md focus:outline-none focus:ring-2 focus:ring-blue-500", title: "\u9009\u62E9\u5E03\u5C40\u65B9\u5F0F\u4EE5\u4F18\u5316\u5173\u7CFB\u5C55\u793A", children: [_jsx("option", { value: "circle", children: "\u5706\u5F62\u5E03\u5C40\uFF08\u63A8\u8350\uFF09" }), _jsx("option", { value: "grid", children: "\u7F51\u683C\u5E03\u5C40" }), _jsx("option", { value: "tree", children: "\u6811\u5F62\u5E03\u5C40" }), _jsx("option", { value: "force", children: "\u529B\u5BFC\u5411\u5E03\u5C40\uFF08\u667A\u80FD\u907F\u514D\u4EA4\u53C9\uFF09" })] }), _jsxs("div", { className: "relative download-menu-container", children: [_jsxs(Button, { size: "sm", variant: "outline", onClick: () => setShowDownloadMenu(!showDownloadMenu), className: "bg-white shadow-md", children: [_jsx(Download, { className: "w-4 h-4 mr-1" }), "\u4E0B\u8F7D"] }), showDownloadMenu && (_jsxs("div", { className: "absolute top-full left-0 mt-1 bg-white shadow-lg rounded-lg border border-gray-200 py-1 z-50 min-w-[120px]", children: [_jsxs("button", { className: "w-full px-3 py-2 text-sm text-left hover:bg-gray-50 flex items-center gap-2", onClick: downloadAsSVG, children: [_jsx(Download, { className: "w-4 h-4" }), "\u4E0B\u8F7D SVG"] }), _jsxs("button", { className: "w-full px-3 py-2 text-sm text-left hover:bg-gray-50 flex items-center gap-2", onClick: downloadAsPNG, children: [_jsx(Download, { className: "w-4 h-4" }), "\u4E0B\u8F7D PNG"] })] }))] })] }), _jsxs("div", { className: "absolute top-4 right-4 z-10 bg-white shadow-md rounded-lg p-3 max-w-xs", children: [_jsx("div", { className: "text-xs font-semibold mb-2", children: "\u5173\u7CFB\u7C7B\u578B" }), _jsx("div", { className: "space-y-1 mb-3", children: Object.entries(RELATIONSHIP_COLORS).map(([type, color]) => (_jsxs("div", { className: "flex items-center gap-2", children: [_jsx("div", { className: "w-3 h-3 rounded-full", style: { backgroundColor: color } }), _jsxs("span", { className: "text-xs", children: [type === 'family' && '家人', type === 'friend' && '朋友', type === 'enemy' && '敌人', type === 'mentor' && '师徒', type === 'lover' && '爱情', type === 'other' && '其他'] })] }, type))) }), _jsxs("div", { className: "text-xs text-gray-500 border-t pt-2", children: [_jsxs("div", { className: "mb-1", children: ["\uD83D\uDCA1 ", _jsx("span", { className: "font-medium", children: "\u4F18\u5316\u63D0\u793A\uFF1A" })] }), _jsxs("ul", { className: "space-y-1 ml-4 text-[10px]", children: [_jsx("li", { children: "\u2022 \u865A\u7EBF\u8868\u793A\u5F31\u5173\u7CFB\uFF08\u5F3A\u5EA6 < 5\uFF09" }), _jsx("li", { children: "\u2022 \u591A\u6761\u8FDE\u7EBF\u4F1A\u81EA\u52A8\u5206\u6563\u907F\u514D\u91CD\u53E0" }), _jsx("li", { children: "\u2022 \u62D6\u62FD\u8282\u70B9\u53EF\u624B\u52A8\u8C03\u6574\u4F4D\u7F6E" }), _jsx("li", { children: "\u2022 \u4F7F\u7528\"\u529B\u5BFC\u5411\u5E03\u5C40\"\u667A\u80FD\u4F18\u5316" })] })] })] }), _jsxs(ReactFlow, { nodes: nodes, edges: edges, onNodesChange: onNodesChange, onEdgesChange: onEdgesChange, onEdgeClick: handleEdgeClick, onEdgeMouseEnter: handleEdgeMouseEnter, onEdgeMouseLeave: handleEdgeMouseLeave, onNodeContextMenu: handleNodeContextMenu, onNodeMouseEnter: handleNodeMouseEnter, onNodeMouseLeave: handleNodeMouseLeave, nodesDraggable: true, nodesConnectable: false, elementsSelectable: true, fitView: true, fitViewOptions: { padding: 0.2 }, minZoom: 0.5, maxZoom: 2, connectionRadius: 50, connectionMode: ConnectionMode.Loose, defaultEdgeOptions: {
                    type: 'default'
                }, attributionPosition: "bottom-left", children: [_jsx(Background, { variant: BackgroundVariant.Dots, gap: 12, size: 1 }), _jsx(Controls, {})] }), contextMenu && (_jsxs("div", { className: "fixed bg-white shadow-lg rounded-lg border border-gray-200 py-1 z-50", style: {
                    left: `${contextMenu.x}px`,
                    top: `${contextMenu.y}px`
                }, onClick: (e) => e.stopPropagation(), children: [_jsx("div", { className: "px-3 py-2 text-xs text-gray-500 border-b border-gray-100", children: contextMenu.characterName }), _jsxs("button", { className: "w-full px-3 py-2 text-sm text-left hover:bg-gray-50 flex items-center gap-2", onClick: handleAddRelationshipFromContext, children: [_jsx(Plus, { className: "w-4 h-4" }), "\u6DFB\u52A0\u5173\u7CFB"] })] })), showAddDialog && (_jsx(AddRelationshipDialog, { workId: workId, characters: characters, defaultSourceCharacterId: defaultSourceId, onClose: () => {
                    setShowAddDialog(false);
                    setDefaultSourceId(undefined);
                }, onSuccess: () => {
                    setShowAddDialog(false);
                    setDefaultSourceId(undefined);
                    loadRelationships();
                } })), showEditDialog && editingRelationship && (_jsx(EditRelationshipDialog, { relationship: editingRelationship, onClose: () => {
                    setShowEditDialog(false);
                    setEditingRelationship(null);
                }, onSuccess: () => {
                    setShowEditDialog(false);
                    setEditingRelationship(null);
                    loadRelationships();
                } }))] }));
}
