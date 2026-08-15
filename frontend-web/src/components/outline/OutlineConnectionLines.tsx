import React, { useEffect, useRef, useState } from 'react';
import { cn } from '@/lib/utils';

interface Chapter {
  id: string;
  title: string;
  content: string;
  act: number;
  order: number;
  characters?: string[];
  subplots?: string[];
  foreshadows?: string[];
  conflicts?: string[];
}

interface LayerConfig {
  id: string;
  name: string;
  color: string;
  visible: boolean;
  type: 'character' | 'subplot' | 'foreshadow' | 'conflict';
}

interface NodePosition {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

interface OutlineConnectionLinesProps {
  chapters: Chapter[];
  layers: LayerConfig[];
  highlightedLayers: string[];
  containerRef: React.RefObject<HTMLElement>;
  className?: string;
}

const OutlineConnectionLines: React.FC<OutlineConnectionLinesProps> = ({
  chapters,
  layers,
  highlightedLayers,
  containerRef,
  className
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const [nodePositions, setNodePositions] = useState<NodePosition[]>([]);
  const [svgDimensions, setSvgDimensions] = useState({ width: 0, height: 0 });

  // 更新节点位置
  const updateNodePositions = () => {
    if (!containerRef.current) return;

    const container = containerRef.current;
    const containerRect = container.getBoundingClientRect();
    const positions: NodePosition[] = [];

    // 查找所有章节节点
    const chapterNodes = container.querySelectorAll('[data-chapter-id]');
    chapterNodes.forEach((node) => {
      const element = node as HTMLElement;
      const rect = element.getBoundingClientRect();
      const chapterId = element.getAttribute('data-chapter-id');
      
      if (chapterId) {
        positions.push({
          id: chapterId,
          x: rect.left - containerRect.left + rect.width / 2,
          y: rect.top - containerRect.top + rect.height / 2,
          width: rect.width,
          height: rect.height
        });
      }
    });

    setNodePositions(positions);
    setSvgDimensions({
      width: containerRect.width,
      height: containerRect.height
    });
  };

  // 监听容器变化
  useEffect(() => {
    updateNodePositions();
    
    const resizeObserver = new ResizeObserver(updateNodePositions);
    const mutationObserver = new MutationObserver(updateNodePositions);
    
    if (containerRef.current) {
      resizeObserver.observe(containerRef.current);
      mutationObserver.observe(containerRef.current, {
        childList: true,
        subtree: true,
        attributes: true
      });
    }

    // 延迟更新以确保DOM渲染完成
    const timer = setTimeout(updateNodePositions, 100);

    return () => {
      resizeObserver.disconnect();
      mutationObserver.disconnect();
      clearTimeout(timer);
    };
  }, [chapters, highlightedLayers]);

  // 获取需要连线的节点（按图层分组）
  const getConnectedNodesByLayer = (): Array<{ layer: LayerConfig; chapters: Chapter[] }> => {
    if (highlightedLayers.length === 0) return [];
    
    return highlightedLayers.map(layerId => {
      const layer = layers.find(l => l.id === layerId);
      if (!layer || !layer.visible) return null;

      const connectedChapters = chapters.filter(chapter => {
        switch (layer.type) {
          case 'character':
            return chapter.characters?.includes(layer.name);
          case 'subplot':
            return chapter.subplots?.includes(layer.name);
          case 'foreshadow':
            return chapter.foreshadows?.includes(layer.name);
          case 'conflict':
            return chapter.conflicts?.includes(layer.name);
          default:
            return false;
        }
      });

      return {
        layer,
        chapters: connectedChapters.sort((a, b) => a.order - b.order)
      };
    }).filter((item): item is { layer: LayerConfig; chapters: Chapter[] } => item !== null);
  };

  // 生成连线路径
  const generateConnectionPaths = () => {
    const layerConnections = getConnectedNodesByLayer();
    if (layerConnections.length === 0) return [];

    const paths: Array<{
      d: string;
      color: string;
      strokeWidth: number;
      strokeDasharray?: string;
      opacity: number;
      layerId: string;
    }> = [];

    // 根据图层类型决定连线样式
    const getLineStyle = (type: string) => {
      switch (type) {
        case 'character':
          return {
            strokeWidth: 3,
            strokeDasharray: undefined, // 实线
            opacity: 0.8
          };
        case 'subplot':
          return {
            strokeWidth: 2,
            strokeDasharray: '8,4', // 虚线
            opacity: 0.7
          };
        case 'foreshadow':
          return {
            strokeWidth: 2,
            strokeDasharray: '4,2', // 点线
            opacity: 0.9
          };
        case 'conflict':
          return {
            strokeWidth: 4,
            strokeDasharray: '12,6', // 粗虚线
            opacity: 0.8
          };
        default:
          return {
            strokeWidth: 2,
            strokeDasharray: undefined,
            opacity: 0.6
          };
      }
    };

    // 为每个图层生成连线
    layerConnections.forEach(({ layer, chapters: connectedNodes }) => {
      if (connectedNodes.length < 2) return;
      
      const lineStyle = getLineStyle(layer.type);

      // 为伏笔照应类型创建特殊的时间序列连线
      if (layer.type === 'foreshadow') {
        for (let i = 0; i < connectedNodes.length - 1; i++) {
          const currentNode = connectedNodes[i];
          const nextNode = connectedNodes[i + 1];
          
          const currentPos = nodePositions.find(pos => pos.id === currentNode.id);
          const nextPos = nodePositions.find(pos => pos.id === nextNode.id);
          
          if (currentPos && nextPos) {
            // 创建弯曲的连线路径
            const midX = (currentPos.x + nextPos.x) / 2;
            const midY = Math.min(currentPos.y, nextPos.y) - 30;
            
            const path = `M ${currentPos.x} ${currentPos.y} Q ${midX} ${midY} ${nextPos.x} ${nextPos.y}`;
            
            paths.push({
              d: path,
              color: layer.color,
              layerId: layer.id,
              ...lineStyle
            });
          }
        }
      } else {
        // 其他类型创建星形连线（从第一个节点连接到所有其他节点）
        const firstNode = connectedNodes[0];
        const firstPos = nodePositions.find(pos => pos.id === firstNode.id);
        
        if (firstPos) {
           connectedNodes.slice(1).forEach((node: Chapter) => {
             const nodePos = nodePositions.find(pos => pos.id === node.id);
             if (nodePos) {
               // 创建直线连接
               const path = `M ${firstPos.x} ${firstPos.y} L ${nodePos.x} ${nodePos.y}`;
               
               paths.push({
                 d: path,
                 color: layer.color,
                 layerId: layer.id,
                 ...lineStyle
               });
             }
           });
         }
      }
    });

    return paths;
  };

  const connectionPaths = generateConnectionPaths();

  if (highlightedLayers.length === 0 || connectionPaths.length === 0) {
    return null;
  }

  return (
    <svg
      ref={svgRef}
      className={cn("absolute inset-0 pointer-events-none z-10", className)}
      width={svgDimensions.width}
      height={svgDimensions.height}
      style={{ overflow: 'visible' }}
    >
      <defs>
        {/* 为每个高亮图层创建箭头标记 */}
        {highlightedLayers.map(layerId => {
          const layer = layers.find(l => l.id === layerId);
          return layer ? (
            <marker
              key={`arrowhead-${layerId}`}
              id={`arrowhead-${layerId}`}
              markerWidth="10"
              markerHeight="7"
              refX="9"
              refY="3.5"
              orient="auto"
            >
              <polygon
                points="0 0, 10 3.5, 0 7"
                fill={layer.color}
                opacity="0.8"
              />
            </marker>
          ) : null;
        })}
        
        {/* 发光效果 */}
        <filter id="glow">
          <feGaussianBlur stdDeviation="3" result="coloredBlur"/>
          <feMerge> 
            <feMergeNode in="coloredBlur"/>
            <feMergeNode in="SourceGraphic"/> 
          </feMerge>
        </filter>
      </defs>
      
      {connectionPaths.map((path, index) => (
        <g key={index}>
          {/* 发光背景线 */}
          <path
            d={path.d}
            stroke={path.color}
            strokeWidth={path.strokeWidth + 2}
            fill="none"
            opacity={path.opacity * 0.3}
            filter="url(#glow)"
          />
          
          {/* 主连线 */}
          <path
            d={path.d}
            stroke={path.color}
            strokeWidth={path.strokeWidth}
            strokeDasharray={path.strokeDasharray}
            fill="none"
            opacity={path.opacity}
            markerEnd={layers.find(l => l.id === path.layerId)?.type === 'foreshadow' ? `url(#arrowhead-${path.layerId})` : undefined}
          />
        </g>
      ))}
    </svg>
  );
};

export default OutlineConnectionLines;