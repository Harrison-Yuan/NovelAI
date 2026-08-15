import React from 'react';
import { useNavigate } from 'react-router-dom';
import { HomeIcon, ChevronRightIcon } from '@heroicons/react/24/outline';

export interface BreadcrumbItem {
  label: string;
  path?: string;
  icon?: React.ComponentType<{ className?: string }>;
  isActive?: boolean;
  onClick?: () => void;
}

interface BreadcrumbProps {
  items: BreadcrumbItem[];
  className?: string;
}

const Breadcrumb: React.FC<BreadcrumbProps> = ({ items, className = '' }) => {
  const navigate = useNavigate();

  const handleItemClick = (item: BreadcrumbItem) => {
    if (item.onClick) {
      item.onClick();
    } else if (item.path) {
      navigate(item.path);
    }
  };

  return (
    <div className={`flex items-center space-x-2 text-sm ${className}`}>
      {items.map((item, index) => (
        <React.Fragment key={index}>
          {/* 面包屑项 */}
          {item.isActive ? (
            // 当前页面 - 不可点击
            <span className="text-gray-900 font-medium flex items-center">
              {item.icon && <item.icon className="w-4 h-4 mr-1" />}
              {item.label}
            </span>
          ) : (
            // 可点击的导航项
            <button
              onClick={() => handleItemClick(item)}
              className="flex items-center text-gray-600 hover:text-gray-800 transition-colors"
              title={item.path ? `前往${item.label}` : undefined}
              disabled={!item.path && !item.onClick}
            >
              {item.icon && <item.icon className="w-4 h-4 mr-1" />}
              {item.label}
            </button>
          )}
          
          {/* 分隔符 - 不是最后一项时显示 */}
          {index < items.length - 1 && (
            <ChevronRightIcon className="w-4 h-4 text-gray-400" />
          )}
        </React.Fragment>
      ))}
    </div>
  );
};

export default Breadcrumb; 