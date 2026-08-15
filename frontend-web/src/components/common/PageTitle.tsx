import React from 'react';
import { cn } from '@/lib/utils';

interface PageTitleProps {
  title: string;
  description?: string;
  icon?: React.ComponentType<{ className?: string }>;
  className?: string;
  variant?: 'default' | 'compact';
}

export const PageTitle: React.FC<PageTitleProps> = ({
  title,
  description,
  icon: Icon,
  className = '',
  variant = 'default'
}) => {
  const isCompact = variant === 'compact';
  
  return (
    <div className={cn(
      'border-b border-gray-200 bg-white',
      isCompact ? 'px-6 py-4' : 'px-8 py-6',
      className
    )}>
      <div className="flex items-center space-x-3">
        {Icon && (
          <div className={cn(
            'rounded-lg bg-gradient-to-br from-indigo-500 to-blue-600 flex items-center justify-center text-white',
            isCompact ? 'w-8 h-8' : 'w-10 h-10'
          )}>
            <Icon className={isCompact ? 'w-4 h-4' : 'w-5 h-5'} />
          </div>
        )}
        <div className="flex-1 min-w-0">
          <h1 className={cn(
            'font-semibold text-gray-900 truncate',
            isCompact ? 'text-lg' : 'text-xl'
          )}>
            {title}
          </h1>
          {description && (
            <p className={cn(
              'text-gray-600 mt-1',
              isCompact ? 'text-sm' : 'text-base'
            )}>
              {description}
            </p>
          )}
        </div>
      </div>
    </div>
  );
};

export default PageTitle;