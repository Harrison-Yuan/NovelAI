import React, { useState, useEffect, useRef } from 'react';
import { WorkCreationStep } from './WorkCreationMenu';
import { CheckIcon } from '@heroicons/react/24/solid';
import { BookOpenIcon, PlusIcon } from '@heroicons/react/24/outline';
import StepTooltip from './StepTooltip';

interface Work {
  id: string;
  work_name: string;
  novel_genre: string;
  writing_style?: string;
  created_at: string;
  updated_at: string;
}

interface CollapsedMenuProps {
  steps: WorkCreationStep[];
  currentStep?: string;
  onStepClick?: (stepId: string, path: string) => void;
  onToggleCollapse?: () => void;
  onSettingsClick?: () => void;
  currentWork?: Work;
  works?: Work[];
  onWorkChange?: (work: Work) => void;
  onCreateWork?: () => void;
}

export const CollapsedMenu: React.FC<CollapsedMenuProps> = ({
  steps,
  currentStep,
  onStepClick,
  onToggleCollapse,
  onSettingsClick,
  currentWork,
  works = [],
  onWorkChange,
  onCreateWork
}) => {
  const [isWorkDropdownOpen, setIsWorkDropdownOpen] = useState(false);
  const [clickedSteps, setClickedSteps] = useState<Set<string>>(new Set());
  const dropdownRef = useRef<HTMLDivElement>(null);
  
  // 默认当前作品
  const defaultCurrentWork = currentWork || {
    id: 'default',
    work_name: '我的新作品',
    novel_genre: '奇幻小说',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };
  
  // 点击外部关闭下拉菜单
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsWorkDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);
  // 获取当前步骤索引
  const currentStepIndex = steps.findIndex(step => step.id === currentStep);
  
  // 获取步骤状态
  const getStepStatus = (index: number): 'completed' | 'active' | 'pending' => {
    if (index < currentStepIndex) return 'completed';
    if (index === currentStepIndex) return 'active';
    return 'pending';
  };

  // 处理步骤点击
  const handleStepClick = (step: WorkCreationStep, index: number) => {
    // 添加到已点击步骤集合
    setClickedSteps(prev => new Set(prev).add(step.id));
    
    if (onStepClick) {
      onStepClick(step.id, step.path);
    }
  };

  // 获取步骤显示文本（数字或配置名称首字）
  const getStepDisplayText = (step: WorkCreationStep, index: number, status: string) => {
    if (status === 'completed') {
      return null; // 完成状态显示CheckIcon
    }
    
    // 如果步骤被点击过，显示配置名称的第一个字
    if (clickedSteps.has(step.id)) {
      return step.title.charAt(0);
    }
    
    // 否则显示数字
    return index + 1;
  };

  return (
    <div className="h-full w-16 bg-gradient-to-b from-white via-gray-50/30 to-white border-r border-gray-100/80 flex flex-col shadow-2xl shadow-gray-900/5 backdrop-blur-xl">
      {/* 顶部Logo区域 */}
      <div className="relative p-3 border-b border-white/20 backdrop-blur-sm">
        <div className="flex flex-col items-center space-y-2">
          {/* Logo - 点击回到首页 */}
          <button 
            onClick={() => window.location.href = '/'}
            className="w-10 h-10 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-xl flex items-center justify-center shadow-lg transform-gpu transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] hover:scale-110 hover:shadow-xl"
            title="回到首页"
          >
            <span className="text-white font-bold text-sm">AI</span>
          </button>
        </div>
      </div>

      {/* 作品选择器 */}
      <div className="relative p-2" ref={dropdownRef}>
        <div className="relative">
          <button
            onClick={() => setIsWorkDropdownOpen(!isWorkDropdownOpen)}
            className="w-full p-2 bg-gradient-to-br from-white/80 to-gray-50/60 border border-white/30 rounded-xl transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] hover:shadow-lg hover:scale-105 active:scale-95 group backdrop-blur-sm transform-gpu"
            title={`${defaultCurrentWork.work_name} - ${defaultCurrentWork.novel_genre}`}
          >
            <div className="flex flex-col items-center">
              <div className="w-8 h-8 bg-gradient-to-br from-indigo-400 to-purple-500 rounded-lg flex items-center justify-center shadow-md group-hover:shadow-lg group-hover:scale-110 transition-all duration-400 transform-gpu">
                <BookOpenIcon className="w-4 h-4 text-white drop-shadow-sm" />
              </div>
            </div>
          </button>
          
          {/* 作品下拉列表 */}
          {isWorkDropdownOpen && (
            <div className="absolute top-0 left-full ml-2 z-50 w-64 max-h-64 overflow-hidden">
              <div className="bg-white/95 backdrop-blur-xl rounded-xl border border-white/40 shadow-2xl overflow-y-auto max-h-64">
                {/* 创建新作品选项 */}
                <button
                  onClick={() => {
                    if (onCreateWork) onCreateWork();
                    setIsWorkDropdownOpen(false);
                  }}
                  className="w-full p-3 text-left hover:bg-indigo-50/80 transition-all duration-300 flex items-center space-x-2 border-b border-gray-100/60"
                >
                  <div className="w-6 h-6 bg-gradient-to-br from-green-400 to-emerald-500 rounded-lg flex items-center justify-center">
                    <PlusIcon className="w-3 h-3 text-white" />
                  </div>
                  <span className="text-xs font-medium text-gray-700 truncate">创建新作品</span>
                </button>
                
                {/* 现有作品列表 */}
                {Array.isArray(works) && works.map((work) => (
                  <button
                    key={work.id}
                    onClick={() => {
                      if (onWorkChange) onWorkChange(work);
                      setIsWorkDropdownOpen(false);
                    }}
                    className={`w-full p-3 text-left hover:bg-indigo-50/80 transition-all duration-300 ${
                      work.id === defaultCurrentWork.id ? 'bg-indigo-100/60' : ''
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="text-xs font-medium text-gray-800 truncate">{work.work_name}</div>
                      <div className="text-xs text-gray-500 truncate">{work.novel_genre}</div>
                    </div>
                  </button>
                ))}
                
                {/* 当前默认作品 */}
                {(!Array.isArray(works) || works.length === 0) && (
                  <div className="p-3 text-center">
                    <div className="text-xs text-gray-500">暂无其他作品</div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 步骤列表 */}
      <div className="flex-1 p-2 space-y-2 overflow-y-auto scrollbar-thin">
        {steps.map((step, index) => {
          const status = getStepStatus(index);
          const IconComponent = step.icon;
          
          return (
            <div key={step.id} className="relative">
              <StepTooltip title={step.title} description={step.description}>
                <button
                  onClick={() => handleStepClick(step, index)}
                  className={`
                    w-full p-3 rounded-xl transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] 
                    transform-gpu hover:scale-105 active:scale-95 group relative overflow-hidden
                    ${
                      status === 'completed'
                        ? 'bg-gradient-to-br from-green-50 to-emerald-100 border border-green-200/60 shadow-lg hover:shadow-xl'
                        : status === 'active'
                        ? 'bg-gradient-to-br from-blue-50 to-indigo-100 border border-blue-200/60 shadow-lg hover:shadow-xl'
                        : 'bg-gradient-to-br from-gray-50 to-gray-100 border border-gray-200/60 shadow-sm hover:shadow-lg hover:from-gray-100 hover:to-gray-200'
                    }
                  `}
                >
                {/* 背景装饰 */}
                <div className="absolute inset-0 bg-gradient-to-br from-white/40 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300" />
                
                <div className="relative flex flex-col items-center space-y-1">
                  {/* 图标容器 */}
                  <div className={`
                    relative w-8 h-8 rounded-lg flex items-center justify-center transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] transform-gpu
                    ${
                      status === 'completed'
                        ? 'bg-gradient-to-br from-green-400 to-emerald-500 shadow-lg group-hover:shadow-xl group-hover:scale-110'
                        : status === 'active' || clickedSteps.has(step.id)
                        ? 'bg-gradient-to-br from-blue-400 to-indigo-500 shadow-lg group-hover:shadow-xl group-hover:scale-110'
                        : 'bg-gradient-to-br from-gray-300 to-gray-400 shadow-md group-hover:shadow-lg group-hover:scale-110 group-hover:from-gray-400 group-hover:to-gray-500'
                    }
                  `}>
                    {status === 'completed' ? (
                      <CheckIcon className="w-4 h-4 text-white drop-shadow-sm" />
                    ) : (
                      <IconComponent className="w-4 h-4 text-white drop-shadow-sm" />
                    )}
                  </div>
                  
                  {/* 步骤编号角标 */}
                  <div className={`
                    absolute -top-1 -right-1 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] transform-gpu
                    ${
                      status === 'completed'
                        ? 'bg-gradient-to-br from-green-500 to-emerald-600 text-white shadow-lg group-hover:shadow-xl group-hover:scale-110'
                        : status === 'active' || clickedSteps.has(step.id)
                        ? 'bg-gradient-to-br from-blue-500 to-indigo-600 text-white shadow-lg group-hover:shadow-xl group-hover:scale-110'
                        : 'bg-gradient-to-br from-gray-400 to-gray-500 text-white shadow-md group-hover:shadow-lg group-hover:scale-110'
                    }
                  `}>
                    {status === 'completed' ? (
                      <CheckIcon className="w-3 h-3" />
                    ) : (
                      <span>{getStepDisplayText(step, index, status)}</span>
                    )}
                  </div>
                </div>
                </button>
              </StepTooltip>
            </div>
          );
        })}
      </div>

      {/* 底部设置区域 */}
      <div className="border-t border-white/20 p-3 bg-gradient-to-r from-gray-50/80 via-white/40 to-indigo-50/60 backdrop-blur-sm">
        <div className="flex justify-center">
          <button 
            className="p-3 text-gray-500 hover:text-indigo-600 hover:bg-white/70 rounded-xl transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] hover:shadow-xl hover:scale-105 active:scale-95 group backdrop-blur-sm border border-white/30 transform-gpu"
            onClick={onSettingsClick}
          >
            <svg
              className="w-5 h-5 group-hover:rotate-90 transition-all duration-600 ease-[cubic-bezier(0.34,1.56,0.64,1)] drop-shadow-sm transform-gpu"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
              />
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
              />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
};

export default CollapsedMenu;