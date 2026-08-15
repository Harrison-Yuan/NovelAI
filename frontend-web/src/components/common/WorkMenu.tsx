import React, { useState, useEffect, useRef } from 'react';
import { useAtom } from 'jotai';
import { BookOpenIcon, ChevronDownIcon, PlusIcon } from '@heroicons/react/24/outline';
import { currentWorkAtom, setCurrentWorkAtom, currentWorkNameAtom } from '@/store/currentWorkStore';
import { fetchWorks } from '@/api/works';

interface Work {
  id: string;
  work_name: string;
  novel_genre: string;
  writing_style?: string;
  created_at: string;
  updated_at: string;
}

interface WorkMenuProps {
  onWorkChange?: (work: Work) => void;
  onCreateWork?: () => void;
  className?: string;
}

export const WorkMenu: React.FC<WorkMenuProps> = ({
  onWorkChange,
  onCreateWork,
  className = ''
}) => {
  const [currentWork, setCurrentWork] = useAtom(currentWorkAtom);
  const [, setCurrentWorkAction] = useAtom(setCurrentWorkAtom);
  const [currentWorkName] = useAtom(currentWorkNameAtom);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [works, setWorks] = useState<Work[]>([]);
  const [loading, setLoading] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  
  // 点击外部关闭下拉菜单
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  // 获取作品列表
  const loadWorks = async () => {
    if (loading) return;
    
    setLoading(true);
    try {
      const response = await fetchWorks();
      if (response.success && response.data) {
        const worksData = response.data.items || response.data;
        setWorks(Array.isArray(worksData) ? worksData : []);
        
        // 如果没有当前作品且有作品列表，设置第一个作品为当前作品
        if (!currentWork && worksData.length > 0) {
          const firstWork = worksData[0];
          setCurrentWorkAction(firstWork);
          if (onWorkChange) {
            onWorkChange(firstWork);
          }
        }
      }
    } catch (error) {
      console.error('获取作品列表失败:', error);
    } finally {
      setLoading(false);
    }
  };

  // 处理下拉菜单点击
  const handleDropdownClick = () => {
    if (!isDropdownOpen) {
      loadWorks();
    }
    setIsDropdownOpen(!isDropdownOpen);
  };

  // 处理作品选择
  const handleWorkSelect = (work: Work) => {
    setCurrentWorkAction(work);
    setIsDropdownOpen(false);
    if (onWorkChange) {
      onWorkChange(work);
    }
  };

  // 处理创建新作品
  const handleCreateWork = () => {
    setIsDropdownOpen(false);
    if (onCreateWork) {
      onCreateWork();
    }
  };

  // 获取作品状态文本
  const getWorkStatusText = (work: Work) => {
    return '进行中';
  };

  return (
    <div className={`relative ${className}`} ref={dropdownRef}>
      {/* 主按钮 - 显示当前作品 */}
      <button
        onClick={handleDropdownClick}
        className="w-full bg-white/90 backdrop-blur-sm border border-gray-200/60 rounded-2xl p-4 transition-all duration-300 hover:shadow-lg hover:scale-[1.02] active:scale-[0.98] group"
        title={currentWork ? `${currentWork.work_name} - ${currentWork.novel_genre}` : '选择作品'}
      >
        <div className="flex items-center space-x-3">
          {/* 作品图标 */}
          <div className="w-12 h-12 bg-gradient-to-br from-indigo-500 to-purple-600 rounded-xl flex items-center justify-center shadow-md group-hover:shadow-lg group-hover:scale-110 transition-all duration-300">
            <BookOpenIcon className="w-6 h-6 text-white" />
          </div>
          
          {/* 作品信息 */}
          <div className="flex-1 text-left min-w-0">
            <div className="text-lg font-semibold text-gray-800 truncate">
              {currentWorkName}
            </div>
            <div className="flex items-center space-x-2 mt-1">
              <div className="w-2 h-2 bg-green-400 rounded-full"></div>
              <span className="text-sm text-gray-500">
                {currentWork?.novel_genre || '奇幻小说'}
              </span>
              <span className="text-sm text-gray-400">进行中</span>
            </div>
          </div>
          
          {/* 下拉箭头 */}
          <ChevronDownIcon 
            className={`w-5 h-5 text-gray-400 group-hover:text-indigo-600 transition-all duration-300 ${
              isDropdownOpen ? 'rotate-180' : 'rotate-0'
            }`} 
          />
        </div>
      </button>
      
      {/* 下拉菜单 */}
      {isDropdownOpen && (
        <div className="absolute top-full left-0 right-0 mt-2 z-50 max-h-80 overflow-hidden">
          <div className="bg-white/95 backdrop-blur-xl rounded-2xl border border-gray-200/60 shadow-2xl overflow-hidden">
            {/* 创建新作品选项 */}
            <button
              onClick={handleCreateWork}
              className="w-full p-4 text-left hover:bg-indigo-50/80 transition-all duration-300 flex items-center space-x-3 border-b border-gray-100/60"
            >
              <div className="w-10 h-10 bg-gradient-to-br from-green-400 to-emerald-500 rounded-xl flex items-center justify-center shadow-md">
                <PlusIcon className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="text-sm font-medium text-gray-800">创建新作品</div>
                <div className="text-xs text-gray-500">开始您的创作之旅</div>
              </div>
            </button>
            
            {/* 作品列表 */}
            <div className="max-h-64 overflow-y-auto">
              {loading ? (
                <div className="p-6 text-center">
                  <div className="w-6 h-6 border-2 border-indigo-200 border-t-indigo-500 rounded-full animate-spin mx-auto mb-2"></div>
                  <div className="text-sm text-gray-500">加载中...</div>
                </div>
              ) : works.length > 0 ? (
                works.map((work) => (
                  <button
                    key={work.id}
                    onClick={() => handleWorkSelect(work)}
                    className={`w-full p-4 text-left hover:bg-indigo-50/80 transition-all duration-300 ${
                      work.id === currentWork?.id ? 'bg-indigo-100/60' : ''
                    }`}
                  >
                    <div className="flex items-center space-x-3">
                      <div className="w-8 h-8 bg-gradient-to-br from-blue-400 to-indigo-500 rounded-lg flex items-center justify-center">
                        <BookOpenIcon className="w-4 h-4 text-white" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="text-sm font-medium text-gray-800 truncate">
                          {work.work_name || '未命名作品'}
                        </div>
                        <div className="text-xs text-gray-500 flex items-center space-x-2 mt-1">
                          <span className="inline-block w-1.5 h-1.5 rounded-full bg-green-400"></span>
                          <span>{getWorkStatusText(work)}</span>
                          {work.novel_genre && (
                            <>
                              <span>•</span>
                              <span>{work.novel_genre}</span>
                            </>
                          )}
                        </div>
                      </div>
                    </div>
                  </button>
                ))
              ) : (
                <div className="p-6 text-center">
                  <div className="text-sm text-gray-500">暂无作品</div>
                  <div className="text-xs text-gray-400 mt-1">点击上方创建您的第一部作品</div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default WorkMenu;