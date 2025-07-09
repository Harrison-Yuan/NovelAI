import React from 'react';

interface ProgressBarProps {
  current: number;
  total: number;
  className?: string;
  size?: 'sm' | 'md' | 'lg';
  color?: 'blue' | 'green' | 'purple' | 'indigo';
  showPercentage?: boolean;
  showFraction?: boolean;
}

const ProgressBar: React.FC<ProgressBarProps> = ({
  current,
  total,
  className = '',
  size = 'md',
  color = 'blue',
  showPercentage = false,
  showFraction = false
}) => {
  const percentage = Math.round((current / total) * 100);
  
  const getSizeClasses = () => {
    switch (size) {
      case 'sm':
        return 'h-1';
      case 'lg':
        return 'h-3';
      default:
        return 'h-2';
    }
  };

  const getColorClass = () => {
    switch (color) {
      case 'green':
        return 'bg-green-500';
      case 'purple':
        return 'bg-purple-500';
      case 'indigo':
        return 'bg-indigo-500';
      default:
        return 'bg-blue-500';
    }
  };

  const getWidthClass = () => {
    switch (size) {
      case 'sm':
        return 'w-16';
      case 'lg':
        return 'w-48';
      default:
        return 'w-24';
    }
  };

  return (
    <div className={`flex items-center space-x-2 ${className}`}>
      <div className={`${getWidthClass()} bg-gray-200 rounded-full ${getSizeClasses()}`}>
        <div 
          className={`${getSizeClasses()} rounded-full transition-all duration-300 ${getColorClass()}`}
          style={{ width: `${percentage}%` }}
        />
      </div>
      
      {showFraction && (
        <span className="text-sm font-medium text-gray-700">
          {current} / {total}
        </span>
      )}
      
      {showPercentage && (
        <span className="text-sm text-gray-500 font-medium">
          {percentage}%
        </span>
      )}
    </div>
  );
};

export default ProgressBar; 