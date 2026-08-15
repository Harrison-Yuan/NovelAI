import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { DocumentTextIcon } from '@heroicons/react/24/outline';
import { Globe, Users, Zap, BookOpen, FileText } from 'lucide-react';
import { getWorkStepThemeConfig, getWorkWorldConfig, getWorkStepBasicConfig } from '../../api/works';
import { getGenreDisplayName, getStyleDisplayName, getCoreSellingPointDisplayName, getTargetAudienceDisplayName } from '../../utils/labelMapping';
import { message } from '@/components/ui';

// 作品主题信息接口
interface WorkTheme {
  novel_genre?: string;
  writing_style?: string;
  core_selling_point?: string;
  target_audience?: string;
  [key: string]: any;
}

// 世界观信息接口
interface WorkWorld {
  env?: string[];
  soc?: string[];
  rules?: string[];
  history?: string[];
  [key: string]: any;
}

// 角色信息接口（预留扩展）
interface WorkCharacters {
  mainCharacters?: any[];
  supportingCharacters?: any[];
  [key: string]: any;
}

// 冲突信息接口（预留扩展）
interface WorkConflicts {
  mainConflict?: string;
  conflictType?: string;
  stakeholders?: string[];
  [key: string]: any;
}

// 大纲信息接口（预留扩展）
interface WorkOutline {
  structure?: string;
  chapters?: any[];
  [key: string]: any;
}

// 组件属性接口
interface WorkInfoDisplayProps {
  workId: string;
  showSections?: {
    theme?: boolean;
    world?: boolean;
    characters?: boolean;
    conflicts?: boolean;
    outline?: boolean;
  };
  className?: string;
  title?: string;
  description?: string;
  onDataLoaded?: (data: {
    theme?: WorkTheme;
    world?: WorkWorld;
    characters?: WorkCharacters;
    conflicts?: WorkConflicts;
    outline?: WorkOutline;
  }) => void;
}

// 信息项组件
interface InfoItemProps {
  label: string;
  value: string | string[];
  className?: string;
}

const InfoItem: React.FC<InfoItemProps> = ({ label, value, className = '' }) => {
  const displayValue = Array.isArray(value) 
    ? (value.length > 0 ? value.join('、') : '未设置')
    : (value || '未设置');
  
  const title = Array.isArray(value) 
    ? (value.length > 0 ? value.join('、') : '未设置')
    : (value || '未设置');

  return (
    <div className={`flex items-start ${className}`}>
      <span className="text-gray-600 flex-shrink-0">{label}：</span>
      <span 
        className="font-medium text-gray-900 ml-1 flex-1 truncate" 
        title={title}
      >
        {displayValue}
      </span>
    </div>
  );
};

// 主组件
const WorkInfoDisplay: React.FC<WorkInfoDisplayProps> = ({
  workId,
  showSections = {
    theme: true,
    world: true,
    characters: false,
    conflicts: false,
    outline: false
  },
  className = '',
  title = '作品详情',
  description = '当前作品的配置信息',
  onDataLoaded
}) => {
  const [workTheme, setWorkTheme] = useState<WorkTheme | null>(null);
  const [workWorld, setWorkWorld] = useState<WorkWorld | null>(null);
  const [workCharacters, setWorkCharacters] = useState<WorkCharacters | null>(null);
  const [workConflicts, setWorkConflicts] = useState<WorkConflicts | null>(null);
  const [workOutline, setWorkOutline] = useState<WorkOutline | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const fetchedWorkIdsRef = useRef<Set<string>>(new Set());
  const lastShowSectionsRef = useRef<string>('');

  // 使用useMemo缓存showSections的序列化版本，避免对象引用变化导致的重复渲染
  const showSectionsKey = useMemo(() => {
    return JSON.stringify(showSections);
  }, [showSections]);

  // 获取作品信息
  const fetchWorkInfo = useCallback(async () => {
    if (!workId) {
      setIsLoading(false);
      return;
    }

    // 检查是否已经为这个workId和showSections组合获取过数据
    const cacheKey = `${workId}-${showSectionsKey}`;
    if (fetchedWorkIdsRef.current.has(cacheKey) && lastShowSectionsRef.current === showSectionsKey) {
      return;
    }

    try {
      setIsLoading(true);
      const promises: Promise<any>[] = [];

      // 根据配置决定加载哪些数据
      if (showSections.theme) {
        // 在主题配置页面中，使用基本配置接口获取基础信息进行展示
        promises.push(getWorkStepBasicConfig(workId));
      }
      if (showSections.world) {
        promises.push(getWorkWorldConfig(workId));
      }
      // TODO: 添加其他数据源的API调用
      // if (showSections.characters) {
      //   promises.push(getWorkCharactersConfig(workId));
      // }
      // if (showSections.conflicts) {
      //   promises.push(getWorkConflictsConfig(workId));
      // }
      // if (showSections.outline) {
      //   promises.push(getWorkOutlineConfig(workId));
      // }

      const results = await Promise.allSettled(promises);
      let resultIndex = 0;
      let newTheme = null;
      let newWorld = null;

      if (showSections.theme) {
        const themeResult = results[resultIndex++];
        if (themeResult.status === 'fulfilled') {
          // 将基本配置数据映射为主题展示格式
          const basicData = themeResult.value.data;
          // 基本配置数据映射
          newTheme = {
            novel_genre: basicData.novel_genre || '',
            writing_style: basicData.writing_style || '',
            core_selling_point: basicData.core_selling_point || '',
            target_audience: basicData.target_audience || ''
          };
          setWorkTheme(newTheme);
        }
      }

      if (showSections.world) {
        const worldResult = results[resultIndex++];
        if (worldResult.status === 'fulfilled') {
          newWorld = worldResult.value.data;
          setWorkWorld(newWorld);
        }
      }

      // TODO: 处理其他数据源的结果
      // if (showSections.characters) {
      //   const charactersResult = results[resultIndex++];
      //   if (charactersResult.status === 'fulfilled') {
      //     setWorkCharacters(charactersResult.value.data);
      //   }
      // }

      // 标记已获取数据
      fetchedWorkIdsRef.current.add(cacheKey);
      lastShowSectionsRef.current = showSectionsKey;

      // 通知父组件数据已加载
      const loadedData = {
        theme: newTheme || undefined,
        world: newWorld || undefined,
        characters: workCharacters || undefined,
        conflicts: workConflicts || undefined,
        outline: workOutline || undefined
      };
      
      if (onDataLoaded) {
        onDataLoaded(loadedData);
      }
    } catch (error) {
      console.error('获取作品信息失败:', error);
      message.error('获取作品信息失败');
    } finally {
      setIsLoading(false);
    }
  }, [workId, showSectionsKey, showSections, onDataLoaded]);

  useEffect(() => {
    fetchWorkInfo();
  }, [fetchWorkInfo]);

  // 如果正在加载或没有数据，不显示组件
  if (isLoading) {
    return (
      <div className={`bg-white rounded-lg shadow-sm border border-gray-200 ${className}`}>
        <div className="p-6">
          <div className="animate-pulse">
            <div className="h-4 bg-gray-200 rounded w-1/4 mb-2"></div>
            <div className="h-3 bg-gray-200 rounded w-1/2 mb-4"></div>
            <div className="space-y-3">
              <div className="h-3 bg-gray-200 rounded"></div>
              <div className="h-3 bg-gray-200 rounded w-5/6"></div>
              <div className="h-3 bg-gray-200 rounded w-4/6"></div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 检查是否有任何数据需要显示
  const hasData = (
    (showSections.theme && workTheme) ||
    (showSections.world && workWorld) ||
    (showSections.characters && workCharacters) ||
    (showSections.conflicts && workConflicts) ||
    (showSections.outline && workOutline)
  );

  if (!hasData) {
    return null;
  }

  return (
    <div className={`bg-white rounded-lg shadow-sm border border-gray-200 ${className}`}>
      <div className="p-6 border-b border-gray-200">
        <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
        <p className="text-sm text-gray-600 mt-1">{description}</p>
      </div>
      <div className="p-6">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* 主题信息 */}
          {showSections.theme && workTheme && (
            <div className="space-y-4">
              <h4 className="font-medium text-gray-900 flex items-center">
                <DocumentTextIcon className="w-5 h-5 mr-2 text-blue-600" />
                基本信息
              </h4>
              <div className="space-y-2 text-sm">
                <InfoItem label="类型" value={getGenreDisplayName(workTheme.novel_genre || '') || workTheme.novel_genre || ''} />
                <InfoItem label="风格" value={getStyleDisplayName(workTheme.writing_style || '') || workTheme.writing_style || ''} />
                <InfoItem label="核心卖点" value={getCoreSellingPointDisplayName(workTheme.core_selling_point || '') || workTheme.core_selling_point || ''} />
                <InfoItem label="目标读者" value={getTargetAudienceDisplayName(workTheme.target_audience || '') || workTheme.target_audience || ''} />
              </div>
            </div>
          )}
          
          {/* 世界观信息 */}
          {showSections.world && workWorld && (
            <div className="space-y-4">
              <h4 className="font-medium text-gray-900 flex items-center">
                <Globe className="w-5 h-5 mr-2 text-green-600" />
                世界观设定
              </h4>
              <div className="space-y-2 text-sm">
                <InfoItem label="环境设定" value={workWorld.env || []} />
                <InfoItem label="社会结构" value={workWorld.soc || []} />
                <InfoItem label="规则体系" value={workWorld.rules || []} />
                <InfoItem label="历史背景" value={workWorld.history || []} />
              </div>
            </div>
          )}

          {/* 角色信息（预留扩展） */}
          {showSections.characters && workCharacters && (
            <div className="space-y-4">
              <h4 className="font-medium text-gray-900 flex items-center">
                <Users className="w-5 h-5 mr-2 text-purple-600" />
                角色设定
              </h4>
              <div className="space-y-2 text-sm">
                {/* TODO: 根据实际角色数据结构实现 */}
                <InfoItem label="主要角色" value="待实现" />
                <InfoItem label="配角" value="待实现" />
              </div>
            </div>
          )}

          {/* 冲突信息（预留扩展） */}
          {showSections.conflicts && workConflicts && (
            <div className="space-y-4">
              <h4 className="font-medium text-gray-900 flex items-center">
                <Zap className="w-5 h-5 mr-2 text-orange-600" />
                冲突体系
              </h4>
              <div className="space-y-2 text-sm">
                {/* TODO: 根据实际冲突数据结构实现 */}
                <InfoItem label="核心冲突" value="待实现" />
                <InfoItem label="冲突类型" value="待实现" />
              </div>
            </div>
          )}

          {/* 大纲信息（预留扩展） */}
          {showSections.outline && workOutline && (
            <div className="space-y-4">
              <h4 className="font-medium text-gray-900 flex items-center">
                <BookOpen className="w-5 h-5 mr-2 text-indigo-600" />
                大纲结构
              </h4>
              <div className="space-y-2 text-sm">
                {/* TODO: 根据实际大纲数据结构实现 */}
                <InfoItem label="叙事结构" value="待实现" />
                <InfoItem label="章节数量" value="待实现" />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default WorkInfoDisplay;
export type { WorkInfoDisplayProps, WorkTheme, WorkWorld, WorkCharacters, WorkConflicts, WorkOutline };