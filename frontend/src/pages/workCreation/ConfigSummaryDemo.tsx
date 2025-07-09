import React from 'react';
import { useAtom } from 'jotai';
import {
  resetWorkConfigAtom,
  workBasicInfoAtom,
  outlineConfigAtom,
  worldbuildingConfigAtom,
  characterConfigAtom
} from '@/store/workConfigStore';
import { WorkConfigSummary } from '@/components/works';
import { Button } from '@/components/ui/button';

const ConfigSummaryDemo: React.FC = () => {
  const [, resetConfig] = useAtom(resetWorkConfigAtom);
  const [, setBasicInfo] = useAtom(workBasicInfoAtom);
  const [, setOutlineConfig] = useAtom(outlineConfigAtom);
  const [, setWorldbuildingConfig] = useAtom(worldbuildingConfigAtom);
  const [, setCharacterConfig] = useAtom(characterConfigAtom);

  // 模拟数据填充
  const fillSampleData = () => {
    setBasicInfo({
      workTitle: '星际觉醒',
      selectedGenre: 'science-fiction',
      selectedStyle: 'hard-science-fiction'
    });

    setWorldbuildingConfig({
      worldType: '星际文明',
      worldElements: ['超光速技术', '人工智能文明', '星际联邦'],
      completed: true
    });

    setOutlineConfig({
      selectedStructure: 'three-act',
      chapterCount: 80,
      targetWordCount: 160000,
      outlineGenerated: true
    });

    setCharacterConfig({
      mainCharacters: ['林浩', '艾莉娅', '扎克博士'],
      completed: true
    });
  };

  // 部分填充数据
  const fillPartialData = () => {
    setBasicInfo({
      workTitle: '修仙传说',
      selectedGenre: 'xianxia',
      selectedStyle: 'traditional-narrative'
    });

    setWorldbuildingConfig({
      worldType: '修真世界',
      worldElements: ['灵气体系'],
      completed: false
    });

    setOutlineConfig({
      selectedStructure: '',
      chapterCount: 120,
      targetWordCount: 300000,
      outlineGenerated: false
    });
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* 顶部标题 */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="py-6">
            <h1 className="text-2xl font-bold text-gray-900">作品配置总览演示</h1>
            <p className="mt-2 text-gray-600">
              展示作品配置状态管理和总览组件的功能
            </p>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-12 gap-8">
          {/* 左侧控制面板 */}
          <div className="col-span-4 space-y-6">
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">
                测试控制面板
              </h3>
              
              <div className="space-y-4">
                <Button 
                  onClick={fillSampleData}
                  className="w-full"
                  variant="default"
                >
                  填充完整示例数据
                </Button>
                
                <Button 
                  onClick={fillPartialData}
                  className="w-full"
                  variant="outline"
                >
                  填充部分数据
                </Button>
                
                <Button 
                  onClick={resetConfig}
                  className="w-full"
                  variant="destructive"
                >
                  重置所有配置
                </Button>
              </div>
            </div>

            <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
              <h4 className="font-medium text-blue-800 mb-2">功能说明</h4>
              <ul className="text-sm text-blue-700 space-y-1">
                <li>• 实时显示所有配置模块状态</li>
                <li>• 点击配置卡片可跳转到相应页面</li>
                <li>• 自动计算整体完成度进度</li>
                <li>• 支持紧凑模式和完整模式</li>
                <li>• 配置数据全局同步</li>
              </ul>
            </div>
          </div>

          {/* 右侧配置总览 */}
          <div className="col-span-8 space-y-6">
            {/* 完整模式 */}
            <div>
              <h3 className="text-lg font-semibold text-gray-900 mb-4">
                完整模式
              </h3>
              <WorkConfigSummary />
            </div>

            {/* 紧凑模式 */}
            <div>
              <h3 className="text-lg font-semibold text-gray-900 mb-4">
                紧凑模式
              </h3>
              <WorkConfigSummary 
                compact={true}
                showTitle={false}
                className="bg-gray-100"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ConfigSummaryDemo; 