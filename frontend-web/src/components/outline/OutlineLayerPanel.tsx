import React from 'react';
import { cn } from '@/lib/utils';

interface LayerConfig {
  id: string;
  name: string;
  color: string;
  visible: boolean;
  type: 'character' | 'subplot' | 'foreshadow' | 'conflict';
}

interface OutlineLayerPanelProps {
  layers: LayerConfig[];
  onLayerHighlight: (layerId: string) => void;
  highlightedLayers: string[];
  className?: string;
}

const OutlineLayerPanel: React.FC<OutlineLayerPanelProps> = ({
  layers,
  onLayerHighlight,
  highlightedLayers,
  className
}) => {
  const layerGroups = {
    character: layers.filter(layer => layer.type === 'character'),
    subplot: layers.filter(layer => layer.type === 'subplot'),
    foreshadow: layers.filter(layer => layer.type === 'foreshadow'),
    conflict: layers.filter(layer => layer.type === 'conflict')
  };

  const groupTitles = {
    character: '角色线',
    subplot: '支线情节',
    foreshadow: '伏笔照应',
    conflict: '冲突线'
  };

  return (
    <aside className={cn("w-64 bg-white shadow-lg flex flex-col h-full", className)}>
      <div className="p-6 border-b border-gray-200">
        <h1 className="text-2xl font-bold text-gray-900">大纲图层</h1>
      </div>
      
      {/* 可滚动的图层列表 */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="space-y-6">
          {Object.entries(layerGroups).map(([groupType, groupLayers]) => (
            groupLayers.length > 0 && (
              <div key={groupType} className="space-y-2">
                <h3 className="text-sm font-semibold text-gray-700 uppercase tracking-wide sticky top-0 bg-white py-1">
                  {groupTitles[groupType as keyof typeof groupTitles]}
                </h3>
                <div className="space-y-2">
                  {groupLayers.map((layer) => (
                    <div key={layer.id} className="space-y-1">
                      {/* 图层项目 - 点击切换关联性展示 */}
                      <button
                        onClick={() => onLayerHighlight(layer.id)}
                        className={cn(
                          "w-full text-left p-3 rounded-lg border-2 transition-all duration-200",
                          highlightedLayers.includes(layer.id)
                            ? "border-blue-400 bg-blue-50 shadow-md"
                            : "border-gray-300 bg-white shadow-sm hover:border-gray-400 hover:shadow-md"
                        )}
                      >
                        <div className="flex items-center space-x-3">
                          <div
                            className="w-4 h-4 rounded-full"
                            style={{ backgroundColor: layer.color }}
                          />
                          <span className="font-medium text-sm text-gray-900">
                            {layer.name}
                          </span>
                        </div>
                        
                        {highlightedLayers.includes(layer.id) && (
                          <div className="mt-2 text-xs text-blue-600">
                            ✓ 已显示关联节点
                          </div>
                        )}
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )
          ))}
        </div>
      </div>
      
      <div className="p-6 border-t border-gray-200 text-xs text-gray-400 space-y-1">
        <p>• 点击图层项切换关联性展示</p>
        <p>• 支持多图层同时显示</p>
        <p>• 再次点击取消关联性展示</p>
      </div>
    </aside>
  );
};

export default OutlineLayerPanel;