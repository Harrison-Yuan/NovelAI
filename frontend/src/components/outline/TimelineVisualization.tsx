import React, { useState, useEffect, useRef } from 'react';
import { cn } from '@/lib/utils';
import OutlineLayerPanel from './OutlineLayerPanel';
import OutlineNodePanel from './OutlineNodePanel';
import OutlineInspector from './OutlineInspector';
import OutlineConnectionLines from './OutlineConnectionLines';

interface Character {
  id: string;
  name: string;
  description: string;
  color: string;
  chapters: string[];
}

interface Subplot {
  id: string;
  name: string;
  color: string;
}

interface Foreshadow {
  id: string;
  name: string;
  color: string;
}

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

interface Act {
  id: string;
  title: string;
  chapters: Chapter[];
}

interface StoryData {
  storyId: string;
  title: string;
  logline: string;
  theme: string;
  coreConflict: string;
  characters: Character[];
  subplots: Subplot[];
  foreshadows: Foreshadow[];
  chapters: Chapter[];
  acts: Act[];
}

interface TimelineVisualizationProps {
  storyData: StoryData;
  className?: string;
}

interface LayerConfig {
  id: string;
  name: string;
  color: string;
  visible: boolean;
  type: 'character' | 'subplot' | 'foreshadow' | 'conflict';
}

const TimelineVisualization: React.FC<TimelineVisualizationProps> = ({ storyData, className }) => {
  const [layers, setLayers] = useState<LayerConfig[]>([]);
  const [selectedElement, setSelectedElement] = useState<Chapter | Character | null>(null);
  const [selectedType, setSelectedType] = useState<'chapter' | 'character' | null>(null);
  const [highlightedLayers, setHighlightedLayers] = useState<string[]>([]);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // 初始化图层配置
  useEffect(() => {
    const characterLayers: LayerConfig[] = storyData.characters.map((character, index) => ({
      id: `character-${character.id}`,
      name: character.name,
      color: character.color,
      visible: true,
      type: 'character'
    }));

    const subplotLayers: LayerConfig[] = storyData.subplots.map((subplot, index) => ({
      id: `subplot-${subplot.id}`,
      name: subplot.name,
      color: subplot.color,
      visible: true,
      type: 'subplot'
    }));

    const foreshadowLayers: LayerConfig[] = storyData.foreshadows.map((foreshadow, index) => ({
      id: `foreshadow-${foreshadow.id}`,
      name: foreshadow.name,
      color: foreshadow.color,
      visible: true,
      type: 'foreshadow'
    }));

    // 添加冲突图层（从章节中提取）
    const conflictSet = new Set<string>();
    storyData.acts.forEach(act => {
      act.chapters.forEach(chapter => {
        chapter.conflicts?.forEach(conflict => conflictSet.add(conflict));
      });
    });
    
    const conflictLayers: LayerConfig[] = Array.from(conflictSet).map((conflict, index) => ({
      id: `conflict-${index}`,
      name: conflict,
      color: `hsl(${(index * 60) % 360}, 70%, 50%)`,
      visible: true,
      type: 'conflict'
    }));

    setLayers([...characterLayers, ...subplotLayers, ...foreshadowLayers, ...conflictLayers]);
  }, [storyData]);

  // 移除图层可见性切换功能，所有图层默认可见

  const handleLayerHighlight = (layerId: string) => {
    setHighlightedLayers(prev => {
      if (prev.includes(layerId)) {
        // 如果已经高亮，则取消高亮
        return prev.filter(id => id !== layerId);
      } else {
        // 如果未高亮，则添加到高亮列表
        return [...prev, layerId];
      }
    });
  };

  const handleNodeClick = (node: Chapter | Character, type: 'chapter' | 'character') => {
    if (selectedElement?.id === node.id && selectedType === type) {
      // 点击同一节点，切换检视器状态
      setInspectorOpen(!inspectorOpen);
    } else {
      // 点击不同节点，更新选中内容并打开检视器
      setSelectedElement(node);
      setSelectedType(type);
      setInspectorOpen(true);
    }
  };

  const handleInspectorClose = () => {
    setInspectorOpen(false);
  };



  return (
    <div className={cn("h-screen flex bg-gray-100 relative", className)}>
      {/* 左侧图层控制面板 */}
      <OutlineLayerPanel
        layers={layers}
        onLayerHighlight={handleLayerHighlight}
        highlightedLayers={highlightedLayers}
      />

      {/* 中间节点展示区域 */}
      <div className="flex-1 relative overflow-auto" ref={containerRef}>
        <OutlineNodePanel
          acts={storyData.acts}
          characters={storyData.characters}
          layers={layers}
          highlightedLayers={highlightedLayers}
          selectedNodeId={selectedElement?.id}
          onNodeClick={handleNodeClick}
        />
        
        {/* SVG连线层 */}
        <OutlineConnectionLines
          chapters={storyData.chapters}
          layers={layers}
          highlightedLayers={highlightedLayers}
          containerRef={containerRef}
        />
      </div>

      {/* 右侧抽屉式检视器 */}
      <OutlineInspector
        isOpen={inspectorOpen}
        selectedNode={selectedElement}
        nodeType={selectedType}
        onClose={handleInspectorClose}
      />
    </div>
  );
};

export default TimelineVisualization;