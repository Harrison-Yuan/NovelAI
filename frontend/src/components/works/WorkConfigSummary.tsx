import React from 'react';
import { useAtom } from 'jotai';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  ClockIcon,
  BookOpenIcon,
  PencilSquareIcon,
  GlobeAltIcon,
  RectangleStackIcon,
  UserGroupIcon,
  ChevronRightIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';

import { 
  workConfigAtom, 
  workCompletionAtom,
  type WorkConfiguration 
} from '@/store/workConfigStore';
import { getGenreById } from '@/pages/workCreation/genre/novelGenres';
import { getStyleById } from '@/pages/workCreation/genre/writingStyles';
import { getStructureById } from '@/pages/workCreation/outline/narrativeStructures';

interface ConfigStepProps {
  title: string;
  description: string;
  icon: React.ComponentType<any>;
  status: 'completed' | 'pending' | 'in-progress';
  progress?: string;
  details?: React.ReactNode;
  configPath?: string;
  color: string;
}

const ConfigStep: React.FC<ConfigStepProps> = ({
  title,
  description,
  icon: Icon,
  status,
  progress,
  details,
  configPath,
  color
}) => {
  const navigate = useNavigate();

  const getStatusIcon = () => {
    switch (status) {
      case 'completed':
        return <CheckCircleIconSolid className="w-5 h-5 text-green-500" />;
      case 'in-progress':
        return <ClockIcon className="w-5 h-5 text-yellow-500" />;
      case 'pending':
        return <ExclamationTriangleIcon className="w-5 h-5 text-gray-400" />;
    }
  };

  const getStatusColor = () => {
    switch (status) {
      case 'completed':
        return 'border-green-200 bg-green-50';
      case 'in-progress':
        return 'border-yellow-200 bg-yellow-50';
      case 'pending':
        return 'border-gray-200 bg-gray-50';
    }
  };

  const handleClick = () => {
    if (configPath) {
      navigate(configPath);
    }
  };

  return (
    <div 
      className={`relative p-4 border rounded-lg transition-all duration-200 ${getStatusColor()} ${
        configPath ? 'cursor-pointer hover:shadow-md hover:border-gray-300' : ''
      }`}
      onClick={handleClick}
    >
      <div className="flex items-start space-x-4">
        {/* 图标 */}
        <div className={`w-10 h-10 bg-${color}-100 rounded-lg flex items-center justify-center flex-shrink-0`}>
          <Icon className={`w-5 h-5 text-${color}-600`} />
        </div>
        
        {/* 内容 */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between mb-1">
            <h3 className="font-medium text-gray-900">{title}</h3>
            <div className="flex items-center space-x-2">
              {progress && (
                <span className="text-xs text-gray-500">{progress}</span>
              )}
              {getStatusIcon()}
              {configPath && (
                <ChevronRightIcon className="w-4 h-4 text-gray-400" />
              )}
            </div>
          </div>
          
          <p className="text-sm text-gray-600 mb-2">{description}</p>
          
          {details && (
            <div className="text-xs text-gray-700">
              {details}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

interface WorkConfigSummaryProps {
  className?: string;
  showTitle?: boolean;
  compact?: boolean;
}

const WorkConfigSummary: React.FC<WorkConfigSummaryProps> = ({ 
  className = '', 
  showTitle = true,
  compact = false 
}) => {
  const [workConfig] = useAtom(workConfigAtom);
  const [completion] = useAtom(workCompletionAtom);

  // 获取详细信息
  const genreInfo = getGenreById(workConfig.basicInfo.selectedGenre);
  const styleInfo = getStyleById(workConfig.basicInfo.selectedStyle);
  const structureInfo = getStructureById(workConfig.outline.selectedStructure);

  // 配置步骤数据
  const configSteps: ConfigStepProps[] = [
    {
      title: '作品基本信息',
      description: '作品名称、类型和写作风格',
      icon: BookOpenIcon,
      status: workConfig.basicInfo.workTitle && workConfig.basicInfo.selectedGenre && workConfig.basicInfo.selectedStyle 
        ? 'completed' : 'pending',
      progress: workConfig.basicInfo.workTitle ? '已配置' : '待配置',
      details: workConfig.basicInfo.workTitle ? (
        <div className="space-y-1">
          <div>作品名称: <span className="font-medium">{workConfig.basicInfo.workTitle}</span></div>
          {genreInfo && (
            <div>小说类型: <span className="font-medium">{genreInfo.name}</span></div>
          )}
          {styleInfo && (
            <div>写作风格: <span className="font-medium">{styleInfo.name}</span></div>
          )}
        </div>
      ) : undefined,
      configPath: '/workspace/works/create/genre',
      color: 'blue'
    },
    {
      title: '世界观构建',
      description: '世界设定、环境要素和背景架构',
      icon: GlobeAltIcon,
      status: workConfig.worldbuilding.completed ? 'completed' : 'pending',
      progress: workConfig.worldbuilding.completed ? '已完成' : '待配置',
      details: workConfig.worldbuilding.worldType ? (
        <div className="space-y-1">
          <div>世界类型: <span className="font-medium">{workConfig.worldbuilding.worldType}</span></div>
          {workConfig.worldbuilding.worldElements.length > 0 && (
            <div>世界元素: <span className="font-medium">{workConfig.worldbuilding.worldElements.length} 项</span></div>
          )}
        </div>
      ) : undefined,
      configPath: '/workspace/works/create/worldbuilding',
      color: 'purple'
    },
    {
      title: '大纲架构',
      description: '叙事结构、章节规划和故事脉络',
      icon: RectangleStackIcon,
      status: workConfig.outline.selectedStructure ? 'completed' : 'pending',
      progress: workConfig.outline.outlineGenerated ? '已生成' : 
                workConfig.outline.selectedStructure ? '已配置' : '待配置',
      details: workConfig.outline.selectedStructure ? (
        <div className="space-y-1">
          {structureInfo && (
            <div>叙事结构: <span className="font-medium">{structureInfo.name}</span></div>
          )}
          <div>章节数: <span className="font-medium">{workConfig.outline.chapterCount} 章</span></div>
          <div>目标字数: <span className="font-medium">{workConfig.outline.targetWordCount.toLocaleString()} 字</span></div>
          {workConfig.outline.outlineGenerated && (
            <div className="text-green-600">✓ 大纲已生成</div>
          )}
        </div>
      ) : undefined,
      configPath: '/workspace/works/create/outline',
      color: 'indigo'
    },
    {
      title: '角色设定',
      description: '主角配置、角色关系和人物塑造',
      icon: UserGroupIcon,
      status: workConfig.characters.completed ? 'completed' : 'pending',
      progress: workConfig.characters.completed ? '已完成' : '待配置',
      details: workConfig.characters.mainCharacters.length > 0 ? (
        <div className="space-y-1">
          <div>主要角色: <span className="font-medium">{workConfig.characters.mainCharacters.length} 位</span></div>
        </div>
      ) : undefined,
      configPath: '/workspace/works/create/characters',
      color: 'green'
    }
  ];

  return (
    <div className={`bg-white rounded-lg shadow-sm border border-gray-200 ${className}`}>
      {showTitle && (
        <div className="p-6 border-b border-gray-100">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">作品配置总览</h2>
              <p className="text-sm text-gray-500 mt-1">
                {workConfig.basicInfo.workTitle || '未命名作品'} • 
                最后更新: {new Date(workConfig.updatedAt).toLocaleString()}
              </p>
            </div>
            
            {/* 整体进度 */}
            <div className="flex items-center space-x-3">
              <div className="text-right">
                <div className="text-sm font-medium text-gray-900">
                  完成度 {completion.completed}/{completion.total}
                </div>
                <div className="text-xs text-gray-500">
                  {completion.percentage.toFixed(0)}%
                </div>
              </div>
              <div className="w-16 bg-gray-200 rounded-full h-2">
                <div 
                  className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${completion.percentage}%` }}
                />
              </div>
              {completion.isComplete && (
                <CheckCircleIconSolid className="w-6 h-6 text-green-500" />
              )}
            </div>
          </div>
        </div>
      )}
      
      <div className={compact ? 'p-4' : 'p-6'}>
        <div className={`grid gap-${compact ? '3' : '4'} ${compact ? 'grid-cols-2' : 'grid-cols-1'}`}>
          {configSteps.map((step, index) => (
            <ConfigStep key={index} {...step} />
          ))}
        </div>
        
        {!compact && completion.isComplete && (
          <div className="mt-6 p-4 bg-green-50 border border-green-200 rounded-lg">
            <div className="flex items-center space-x-3">
              <CheckCircleIconSolid className="w-6 h-6 text-green-500 flex-shrink-0" />
              <div>
                <h3 className="font-medium text-green-800">配置完成！</h3>
                <p className="text-sm text-green-700 mt-1">
                  所有配置模块已完成，可以开始创作您的作品了。
                </p>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default WorkConfigSummary; 