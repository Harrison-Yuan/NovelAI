import React from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircleIcon, ArrowRightIcon } from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';

interface Feature {
  label: string;
}

interface ConfigCardProps {
  title: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  color: 'blue' | 'green' | 'purple' | 'orange' | 'indigo';
  completed: boolean;
  features?: string[];
  onConfigure: () => void;
  onSkip?: () => void;
  configPath?: string;
}

const ConfigCard: React.FC<ConfigCardProps> = ({
  title,
  description,
  icon: Icon,
  color,
  completed,
  features = [],
  onConfigure,
  onSkip,
  configPath
}) => {
  const navigate = useNavigate();
  
  const getColorClasses = (colorName: string, isCompleted: boolean) => {
    if (isCompleted) return 'bg-green-100 text-green-600 border-green-200';
    
    switch (colorName) {
      case 'blue':
        return 'bg-blue-100 text-blue-600 border-blue-200';
      case 'green':
        return 'bg-green-100 text-green-600 border-green-200';
      case 'purple':
        return 'bg-purple-100 text-purple-600 border-purple-200';
      case 'orange':
        return 'bg-orange-100 text-orange-600 border-orange-200';
      case 'indigo':
        return 'bg-indigo-100 text-indigo-600 border-indigo-200';
      default:
        return 'bg-gray-100 text-gray-600 border-gray-200';
    }
  };

  const handleConfigure = () => {
    if (configPath) {
      // 直接导航到配置路径，不传递URL参数
      navigate(configPath);
    } else {
      onConfigure();
    }
  };

  return (
    <div 
      className={`relative bg-white border rounded-lg overflow-hidden transition-all duration-200 hover:shadow-md ${
        completed 
          ? 'border-green-200 bg-green-50/30' 
          : 'border-gray-200 hover:border-blue-200'
      }`}
    >
      <div className="p-6">
        <div className="flex items-start space-x-4">
          {/* 图标和状态 */}
          <div className="flex-shrink-0">
            <div className={`relative w-12 h-12 rounded-lg flex items-center justify-center border ${
              getColorClasses(color, completed)
            }`}>
              <Icon className="w-6 h-6" />
              
              {/* 完成状态标识 */}
              {completed && (
                <div className="absolute -top-1 -right-1 w-5 h-5 bg-green-500 rounded-full flex items-center justify-center">
                  <CheckCircleIconSolid className="w-3 h-3 text-white" />
                </div>
              )}
            </div>
          </div>
          
          {/* 内容区域 */}
          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between mb-2">
              <h3 className={`text-lg font-semibold ${
                completed ? 'text-green-900' : 'text-gray-900'
              }`}>
                {title}
              </h3>
              
              {/* 状态标签 */}
              {completed ? (
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                  <CheckCircleIcon className="w-3 h-3 mr-1" />
                  已完成
                </span>
              ) : (
                <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-yellow-100 text-yellow-800">
                  待配置
                </span>
              )}
            </div>
            
            <p className="text-sm text-gray-500 mb-3 leading-relaxed">
              {description}
            </p>
            
            {/* 功能特性 */}
            {features.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-4">
                {features.map((feature, idx) => (
                  <span 
                    key={idx}
                    className="inline-flex items-center px-2 py-1 rounded-md text-xs font-medium bg-gray-100 text-gray-600"
                  >
                    {feature}
                  </span>
                ))}
              </div>
            )}
            
            {/* 操作按钮 */}
            <div className="flex items-center space-x-3">
              <button
                className={`inline-flex items-center px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                  completed
                    ? 'bg-green-100 text-green-700 hover:bg-green-200'
                    : `bg-${color}-600 text-white hover:bg-${color}-700`
                }`}
                onClick={handleConfigure}
              >
                {completed ? '重新配置' : '开始配置'}
                <ArrowRightIcon className="w-4 h-4 ml-2" />
              </button>
              
              {!completed && onSkip && (
                <button
                  className="text-sm text-gray-500 hover:text-gray-700 underline"
                  onClick={onSkip}
                >
                  跳过此步骤
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
      
      {/* 进度指示器 */}
      <div className="h-1 bg-gray-100">
        {completed && (
          <div className="h-full bg-green-500 transition-all duration-300" />
        )}
      </div>
    </div>
  );
};

export default ConfigCard;