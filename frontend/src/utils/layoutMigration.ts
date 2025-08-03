/**
 * 配置页面布局迁移工具
 * 提供一些实用函数来帮助迁移现有页面到新的布局系统
 */

// 布局配置类型
export interface LayoutConfig {
  maxWidth?: 'sm' | 'md' | 'lg' | 'xl' | '2xl' | '4xl' | '6xl' | 'full';
  padding?: 'sm' | 'md' | 'lg';
  background?: 'gray' | 'white' | 'transparent';
  useCSSVariables?: boolean;
}

// 页面类型到布局配置的映射
export const pageTypeLayouts: Record<string, LayoutConfig> = {
  // 基础配置页面
  'genre': {
    maxWidth: '4xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  },
  
  // 冲突系统页面
  'conflict': {
    maxWidth: '6xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  },
  
  // 角色构建页面
  'character': {
    maxWidth: '6xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  },
  
  // 世界观构建页面
  'worldbuilding': {
    maxWidth: '6xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  },
  
  // 大纲配置页面
  'outline': {
    maxWidth: '6xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  },
  
  // 默认配置
  'default': {
    maxWidth: '6xl',
    padding: 'md',
    background: 'gray',
    useCSSVariables: true
  }
};

/**
 * 根据页面类型获取推荐的布局配置
 */
export function getLayoutConfig(pageType: string): LayoutConfig {
  return pageTypeLayouts[pageType] || pageTypeLayouts.default;
}

/**
 * 生成ConfigPageLayout的props
 */
export function generateLayoutProps(
  pageType: string,
  title: string,
  description?: string,
  icon?: React.ComponentType<{ className?: string }>,
  customConfig?: Partial<LayoutConfig>
) {
  const baseConfig = getLayoutConfig(pageType);
  const finalConfig = { ...baseConfig, ...customConfig };
  
  return {
    title,
    description,
    icon,
    ...finalConfig
  };
}

/**
 * 检查是否需要迁移的页面模式
 */
export function shouldMigratePage(pageContent: string): boolean {
  // 检查是否包含旧的布局模式
  const oldPatterns = [
    /min-h-screen bg-gray-50/,
    /<PageTitle[^>]*\/>/,
    /p-6.*max-w-\w+.*mx-auto/
  ];
  
  return oldPatterns.some(pattern => pattern.test(pageContent));
}

/**
 * 生成迁移建议
 */
export function generateMigrationSuggestion(pageType: string) {
  const config = getLayoutConfig(pageType);
  
  return {
    component: 'ConfigPageLayout',
    props: config,
    cssClasses: {
      section: 'config-section',
      card: 'config-card',
      element: 'config-element'
    },
    example: `
<ConfigPageLayout
  title="页面标题"
  description="页面描述"
  icon={YourIcon}
  maxWidth="${config.maxWidth}"
  useCSSVariables={${config.useCSSVariables}}
>
  <div className="config-section">
    <div className="config-card">
      {/* 页面内容 */}
    </div>
  </div>
</ConfigPageLayout>
    `.trim()
  };
}

/**
 * CSS变量覆盖工具
 */
export function generateCSSVariableOverrides(overrides: Record<string, string>): string {
  const cssRules = Object.entries(overrides)
    .map(([variable, value]) => `  --${variable}: ${value};`)
    .join('\n');
    
  return `
:root {
${cssRules}
}
  `.trim();
}

/**
 * 响应式布局配置
 */
export const responsiveConfigs = {
  mobile: {
    maxWidth: 'full' as const,
    padding: 'sm' as const
  },
  tablet: {
    maxWidth: '4xl' as const,
    padding: 'md' as const
  },
  desktop: {
    maxWidth: '6xl' as const,
    padding: 'md' as const
  }
};

/**
 * 获取响应式CSS变量
 */
export function getResponsiveCSSVariables() {
  return {
    '--breakpoint-sm': '640px',
    '--breakpoint-md': '768px', 
    '--breakpoint-lg': '1024px',
    '--breakpoint-xl': '1280px',
    '--breakpoint-2xl': '1536px'
  };
}

/**
 * 布局一致性检查
 */
export function checkLayoutConsistency(pages: Array<{ type: string; config: LayoutConfig }>) {
  const inconsistencies: string[] = [];
  
  // 检查相同类型页面的配置是否一致
  const typeGroups = pages.reduce((groups, page) => {
    if (!groups[page.type]) {
      groups[page.type] = [];
    }
    groups[page.type].push(page.config);
    return groups;
  }, {} as Record<string, LayoutConfig[]>);
  
  Object.entries(typeGroups).forEach(([type, configs]) => {
    if (configs.length > 1) {
      const firstConfig = configs[0];
      const hasInconsistency = configs.some(config => 
        JSON.stringify(config) !== JSON.stringify(firstConfig)
      );
      
      if (hasInconsistency) {
        inconsistencies.push(`页面类型 "${type}" 的布局配置不一致`);
      }
    }
  });
  
  return {
    isConsistent: inconsistencies.length === 0,
    inconsistencies
  };
}