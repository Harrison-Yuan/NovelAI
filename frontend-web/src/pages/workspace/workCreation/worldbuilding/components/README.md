# 世界观生成组件使用指南

## 📋 组件概述

本目录包含了世界观生成页面的核心组件，主要分为以下几个部分：

### 🔄 生成过程组件 (`GenerationProcessCard`)
- **用途**: 展示AI生成过程，提供实时进度反馈
- **特点**: 
  - 流式文本展示
  - 动态加载动画
  - 进度提示
  - 背景shimmer效果

### 🎨 结果展示组件 (`GenerationResultCard`) 
- **用途**: 以精美卡片形式展示AI生成的结构化内容
- **特点**:
  - 结构化数据展示
  - 卡片式布局
  - 内容展开/收起
  - 复制功能
  - 清除功能

## 🚀 使用示例

### 基本用法

```typescript
import { GenerationProcessCard, GenerationResultCard } from './components';

// 生成过程组件
<GenerationProcessCard
  text={streamingText}
  color="blue"
  isGenerating={true}
  onCancel={() => console.log('取消生成')}
/>

// 结果展示组件
<GenerationResultCard
  data={resultData}
  color="blue"
  title="环境设定结果"
  subtitle="基于关键词生成的环境描述"
  onCopy={(content) => navigator.clipboard.writeText(content)}
  onClear={() => clearResults()}
/>
```

### 在主组件中的集成

```typescript
// WorldSettingsTabs.tsx
{/* 生成过程 - 仅在流式生成时显示 */}
{isStreamingContent[activeTab] && (
  <GenerationProcessCard
    text={generationResults[activeTab]}
    color={currentTab.color}
    isGenerating={generatingStates[activeTab]}
  />
)}

{/* 结果展示 - 仅在生成完成时显示 */}
{!isStreamingContent[activeTab] && (
  <GenerationResultCard 
    data={generationResults[activeTab]}
    color={currentTab.color}
    title={`${currentTab.name} - AI生成结果`}
    subtitle="基于关键词的结构化内容"
    onCopy={handleCopy}
    onClear={handleClear}
  />
)}
```

## 🎯 用户体验流程

1. **用户点击生成** → 显示 `GenerationProcessCard`
2. **AI开始流式生成** → 实时更新文本内容，显示动画效果
3. **流式生成完成** → 隐藏 `GenerationProcessCard`
4. **解析结构化数据** → 显示 `GenerationResultCard`
5. **用户查看结果** → 可展开、复制、清除内容

## 📊 组件属性

### GenerationProcessCard Props

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `text` | `string` | - | 当前生成的文本内容 |
| `color` | `string` | - | 主题颜色（如 'blue', 'green'） |
| `isGenerating` | `boolean` | - | 是否正在生成中 |
| `onCancel` | `() => void` | - | 取消生成的回调函数 |

### GenerationResultCard Props

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `data` | `any` | - | 要展示的数据（支持对象、数组、字符串） |
| `color` | `string` | - | 主题颜色 |
| `title` | `string` | "AI生成结果" | 卡片标题 |
| `subtitle` | `string` | "基于关键词的结构化内容" | 卡片副标题 |
| `onCopy` | `(content: string) => void` | - | 复制内容的回调 |
| `onClear` | `() => void` | - | 清除内容的回调 |

## 🎨 样式定制

### 支持的颜色主题
- `blue` - 蓝色主题
- `green` - 绿色主题  
- `purple` - 紫色主题
- `orange` - 橙色主题
- `red` - 红色主题

### 自定义动画
- `animate-shimmer` - 闪光效果
- `animate-bounce` - 弹跳效果
- `animate-pulse` - 脉冲效果
- `animate-spin` - 旋转效果

## 🔧 开发注意事项

1. **颜色安全性**: 确保传入的 `color` 值在 Tailwind CSS 中有效
2. **数据格式**: `GenerationResultCard` 支持多种数据格式，会自动适配展示方式
3. **性能优化**: 长内容会自动截断并提供展开功能
4. **响应式设计**: 组件在不同屏幕尺寸下都有良好表现

## 🐛 常见问题

### Q: 动画效果不显示？
A: 检查是否正确导入了 CSS 文件，确保 tailwind.config.js 中包含了 shimmer 动画配置。

### Q: 卡片内容显示异常？
A: 确保传入的 `data` 格式正确，组件会尝试解析 JSON 字符串。

### Q: 主题颜色不生效？
A: 检查 Tailwind CSS 的颜色类是否完整，建议使用标准颜色名称。

## 📈 未来改进

- [ ] 添加更多动画效果
- [ ] 支持自定义主题配色
- [ ] 添加内容搜索功能
- [ ] 支持导出多种格式
- [ ] 添加内容标签和分类功能 