import React from 'react';
import { cn } from '@/lib/utils';
import { PageTitle } from './PageTitle';

interface ConfigPageLayoutProps {
  // PageTitle 相关属性
  title: string;
  description?: string;
  icon?: React.ComponentType<{ className?: string }>;
  titleVariant?: 'default' | 'compact';
  
  // Apple HIG 布局相关属性
  contentWidth?: 'narrow' | 'reading' | 'standard' | 'wide' | 'full';
  spacing?: 'compact' | 'standard' | 'comfortable';
  background?: 'primary' | 'secondary' | 'tertiary' | 'grouped';
  
  // 内容
  children: React.ReactNode;
  
  // 自定义样式
  className?: string;
  contentClassName?: string;
  
  // 是否使用Apple HIG CSS变量样式
  useHIGStyles?: boolean;
  
  // 视觉层次
  enableVisualHierarchy?: boolean;
  
  // 对齐方式
  alignment?: 'leading' | 'center' | 'trailing';
}

// Apple HIG 内容宽度映射
const contentWidthClasses = {
  narrow: 'max-w-[20rem]',     // 320px
  reading: 'max-w-[40rem]',    // 640px - 最佳阅读宽度
  standard: 'max-w-[56rem]',   // 896px
  wide: 'max-w-[72rem]',       // 1152px
  full: 'max-w-full'
};

// Apple HIG 间距映射
const spacingClasses = {
  compact: 'space-y-4',        // 16px
  standard: 'space-y-6',       // 24px
  comfortable: 'space-y-8'     // 32px
};

// Apple HIG 背景颜色映射
const backgroundClasses = {
  primary: 'bg-white',         // --hig-bg-primary
  secondary: 'bg-[#f2f2f7]',   // --hig-bg-secondary (iOS系统灰)
  tertiary: 'bg-white',        // --hig-bg-tertiary
  grouped: 'bg-[#f2f2f7]'      // --hig-bg-grouped
};

// Apple HIG 对齐方式映射
const alignmentClasses = {
  leading: 'text-left',
  center: 'text-center mx-auto',
  trailing: 'text-right ml-auto'
};

export const ConfigPageLayout: React.FC<ConfigPageLayoutProps> = ({
  title,
  description,
  icon,
  titleVariant = 'default',
  contentWidth = 'standard',
  spacing = 'standard',
  background = 'secondary',
  children,
  className = '',
  contentClassName = '',
  useHIGStyles = false,
  enableVisualHierarchy = true,
  alignment = 'leading'
}) => {
  // 如果使用Apple HIG CSS变量，则使用预定义的CSS类
  if (useHIGStyles) {
    return (
      <div className={cn('hig-page-container', className)}>
        <div className="hig-page-content">
          <div className={cn(
            'hig-content-wrapper',
            alignmentClasses[alignment]
          )}>
            <PageTitle
              title={title}
              description={description}
              icon={icon}
              variant={titleVariant}
            />
            <div className={cn(
              enableVisualHierarchy ? 'hig-visual-hierarchy' : spacingClasses[spacing],
              contentClassName
            )}>
              {children}
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 使用Tailwind类的Apple HIG兼容方式
  return (
    <div className={cn(
      'min-h-screen',
      backgroundClasses[background],
      'px-4 py-4 md:px-6 md:py-6 lg:px-8 lg:py-8', // 响应式边距
      className
    )}>
      <div className={cn(
        contentWidthClasses[contentWidth],
        'mx-auto',
        alignmentClasses[alignment]
      )}>
        <PageTitle
          title={title}
          description={description}
          icon={icon}
          variant={titleVariant}
        />
        <div className={cn(
          enableVisualHierarchy ? 'flex flex-col gap-6' : spacingClasses[spacing],
          contentClassName
        )}>
          {children}
        </div>
      </div>
    </div>
  );
};

export default ConfigPageLayout;