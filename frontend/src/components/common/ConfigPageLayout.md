# ConfigPageLayout 组件使用指南

## 概述

`ConfigPageLayout` 是一个基于 Apple Human Interface Guidelines (HIG) 设计标准的通用页面布局组件。它提供了符合 Apple 设计规范的页面结构、间距系统和视觉层次，确保在不同设备上都能提供优秀的用户体验。

## 特性

- 🍎 **Apple HIG 标准**: 严格遵循 Apple Human Interface Guidelines 设计原则
- 🎨 **统一设计**: 提供一致的页面布局和视觉风格
- 📐 **精确间距**: 基于 Apple 推荐的 8pt 网格系统
- 📱 **响应式设计**: 自动适配不同屏幕尺寸和安全区域
- 🎯 **双模式支持**: Apple HIG CSS变量模式和Tailwind兼容模式
- 🔒 **类型安全**: 完整的TypeScript类型定义
- ♿ **无障碍友好**: 遵循 Apple 无障碍设计原则

## 使用方式

1. **Apple HIG CSS变量方式**：使用符合 Apple 设计规范的预定义CSS变量，便于全局统一修改
2. **Tailwind兼容方式**：使用传统的Tailwind CSS类，提供更多灵活性

## 基本用法

### 1. Apple HIG CSS变量方式（推荐）

```tsx
import { ConfigPageLayout } from '@/components/common';
import { BookOpenIcon } from '@heroicons/react/24/outline';

const MyConfigPage = () => {
  return (
    <ConfigPageLayout
      title="页面标题"
      description="页面描述信息"
      icon={BookOpenIcon}
      useHIGStyles={true}
      enableVisualHierarchy={true}
      contentWidth="standard"
      spacing="standard"
      background="secondary"
    >
      {/* 页面内容 */}
      <div className="hig-section">
        <div className="hig-card">
          <h2>配置项</h2>
          <p>配置内容...</p>
        </div>
      </div>
    </ConfigPageLayout>
  );
};
```

### 2. Tailwind兼容方式

```tsx
import { ConfigPageLayout } from '@/components/common';
import { BookOpenIcon } from '@heroicons/react/24/outline';

const MyConfigPage = () => {
  return (
    <ConfigPageLayout
      title="页面标题"
      description="页面描述信息"
      icon={BookOpenIcon}
      contentWidth="standard"
      spacing="standard"
      background="secondary"
      enableVisualHierarchy={true}
    >
      {/* 页面内容 */}
      <div className="flex flex-col gap-6">
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
          <h2>配置项</h2>
          <p>配置内容...</p>
        </div>
      </div>
    </ConfigPageLayout>
  );
};
```

## 属性说明

### 基础属性

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `title` | `string` | - | 页面标题 |
| `description` | `string` | - | 页面描述 |
| `icon` | `LucideIcon` | - | 页面图标 |
| `titleVariant` | `'default' \| 'large'` | `'default'` | 标题样式变体 |
| `children` | `ReactNode` | - | 页面内容 |
| `className` | `string` | `''` | 容器自定义类名 |
| `contentClassName` | `string` | `''` | 内容区域自定义类名 |

### Apple HIG 布局属性

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `contentWidth` | `'compact' \| 'standard' \| 'wide' \| 'full'` | `'standard'` | 内容区域宽度（基于Apple HIG标准） |
| `spacing` | `'compact' \| 'standard' \| 'comfortable'` | `'standard'` | 间距大小（8pt网格系统） |
| `background` | `'primary' \| 'secondary' \| 'tertiary'` | `'secondary'` | 背景色层级 |
| `useHIGStyles` | `boolean` | `false` | 是否使用Apple HIG CSS变量模式 |
| `enableVisualHierarchy` | `boolean` | `true` | 是否启用视觉层次结构 |
| `alignment` | `'leading' \| 'center' \| 'trailing'` | `'leading'` | 内容对齐方式 |

## Apple HIG CSS变量

### 间距系统（8pt网格）

```css
/* 基础间距单位 */
--hig-spacing-unit: 8px;
--hig-spacing-xs: calc(var(--hig-spacing-unit) * 0.5); /* 4px */
--hig-spacing-sm: var(--hig-spacing-unit); /* 8px */
--hig-spacing-md: calc(var(--hig-spacing-unit) * 2); /* 16px */
--hig-spacing-lg: calc(var(--hig-spacing-unit) * 3); /* 24px */
--hig-spacing-xl: calc(var(--hig-spacing-unit) * 4); /* 32px */
--hig-spacing-2xl: calc(var(--hig-spacing-unit) * 6); /* 48px */
--hig-spacing-3xl: calc(var(--hig-spacing-unit) * 8); /* 64px */
```

### 容器宽度

```css
/* 内容区域最大宽度 */
--hig-content-width-compact: 480px;
--hig-content-width-standard: 768px;
--hig-content-width-wide: 1024px;
--hig-content-width-full: 100%;
```

### 安全区域和边距

```css
/* 安全区域 */
--hig-safe-area-top: env(safe-area-inset-top, 0px);
--hig-safe-area-bottom: env(safe-area-inset-bottom, 0px);
--hig-safe-area-left: env(safe-area-inset-left, 0px);
--hig-safe-area-right: env(safe-area-inset-right, 0px);

/* 页面边距 */
--hig-page-margin-mobile: var(--hig-spacing-md);
--hig-page-margin-tablet: var(--hig-spacing-lg);
--hig-page-margin-desktop: var(--hig-spacing-xl);
```

### 背景颜色系统

```css
/* 背景色层级 */
--hig-bg-primary: #ffffff;
--hig-bg-secondary: #f2f2f7;
--hig-bg-tertiary: #ffffff;
```

## 设计原则

### 1. 清晰度优先
- 使用清晰的视觉层次
- 确保文本和背景有足够的对比度
- 避免不必要的装饰元素

### 2. 一致性
- 统一的间距系统
- 一致的颜色使用
- 标准化的组件行为

### 3. 适应性
- 响应式设计
- 支持不同设备尺寸
- 考虑安全区域

### 4. 可访问性
- 支持屏幕阅读器
- 键盘导航友好
- 符合WCAG标准

## 最佳实践

### 1. 使用Apple HIG模式
```tsx
// ✅ 推荐：使用Apple HIG CSS变量
<ConfigPageLayout useHIGStyles={true} enableVisualHierarchy={true}>
  <div className="hig-section">
    <div className="hig-card">
      内容
    </div>
  </div>
</ConfigPageLayout>
```

### 2. 合理的内容宽度
```tsx
// ✅ 推荐：根据内容类型选择合适的宽度
<ConfigPageLayout contentWidth="standard"> // 大多数配置页面
<ConfigPageLayout contentWidth="compact">  // 简单表单
<ConfigPageLayout contentWidth="wide">     // 复杂数据展示
```

### 3. 视觉层次
```tsx
// ✅ 推荐：启用视觉层次
<ConfigPageLayout enableVisualHierarchy={true}>
  {/* 自动应用合适的间距和层次 */}
</ConfigPageLayout>
```

## 迁移指南

如果你正在从旧版本的ConfigPageLayout迁移，请参考以下对照表：

| 旧属性 | 新属性 | 说明 |
|--------|--------|------|
| `maxWidth` | `contentWidth` | 使用语义化的宽度选项 |
| `padding` | `spacing` | 基于8pt网格的间距系统 |
| `useCSSVariables` | `useHIGStyles` | 更明确的命名 |
| - | `enableVisualHierarchy` | 新增的视觉层次功能 |
| - | `alignment` | 新增的对齐选项 |

## 故障排除

### 常见问题

1. **样式不生效**
   - 确保导入了 `layout-variables.css`
   - 检查 `useHIGStyles` 属性是否正确设置

2. **间距不正确**
   - 验证是否使用了正确的间距属性值
   - 检查CSS变量是否正确加载

3. **响应式问题**
   - 确保容器有正确的响应式类
   - 检查安全区域设置

### 调试技巧

```tsx
// 开启调试模式查看布局边界
<ConfigPageLayout 
  className="debug-layout" // 添加调试类
  useHIGStyles={true}
>
```

```css
/* 调试样式 */
.debug-layout * {
  outline: 1px solid red;
}
```